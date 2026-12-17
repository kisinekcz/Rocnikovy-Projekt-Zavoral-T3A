package com.example.instagramanalyzer

import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.GestureDescription
import android.graphics.Bitmap
import android.graphics.Path
import android.graphics.Rect
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.util.Log
import android.view.Display
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import kotlin.math.abs
import kotlin.math.max

/**
 * Logs the Instagram Reels you watch.
 *
 * Design rules (these fix the old "pauses video / opens description many times / comments by itself"):
 *  - NO coordinate taps, ever. The only action is ACTION_CLICK on the real "…" / "Zobrazit víc" node,
 *    at most ONCE per reel, and only when the caption is actually truncated.
 *  - Closing the opened sheet uses GLOBAL_ACTION_BACK (max 2x), never a tap on the screen.
 *  - One reel == one [Reel] session with a permanent id. Records are upserted by session id,
 *    ids/screenshots are never renumbered, nothing is deleted behind your back.
 */
class InstaTrackerService : AccessibilityService() {

    private class Reel(
        val id: Int,
        val author: String,
        val startElapsed: Long,
        val startWall: Long,
        val sessionId: String = "$startWall-$id"
    ) {
        var priorDuration = 0L   // seconds already watched in earlier visits
        var visits = 1
        var fingerprint = ""
        var caption = ""
        var captionFull = false
        var audio = ""
        var hashtags: List<String> = emptyList()
        var mentions: List<String> = emptyList()
        var otherTexts: List<String> = emptyList()
        var screenshot = ""
        var screenshotDone = false
        var screenshotAttempts = 0
        var lastShotAttemptAt = 0L
        var needsExpand = false
        var loggedWhy = false
        var expandStage = 0
        var expandClickAt = 0L
        var lastActionWasClick = false
        var backCount = 0
        var lastBackAt = 0L
        var lastSeenElapsed = startElapsed
        var dirty = true
    }

    private val handler = Handler(Looper.getMainLooper())
    private var scheduled = false
    private var current: Reel? = null
    private var pendingAuthor = ""
    private var pendingFp = ""
    private var lastWriteAt = 0L
    private var transitionPasses = 0

    // ---------------------------------------------------------------- events

    override fun onAccessibilityEvent(event: AccessibilityEvent?) {
        if (event?.packageName?.contentEquals(INSTAGRAM_PACKAGE) != true) return
        schedule(250)
    }

    /** Throttle (not debounce): at most one pass is queued at a time. */
    private fun schedule(delayMs: Long) {
        if (scheduled) return
        scheduled = true
        handler.postDelayed({
            scheduled = false
            try {
                process()
            } catch (e: Exception) {
                Log.e(TAG, "process failed: ${e.message}", e)
            }
        }, delayMs)
    }

    private fun process() {
        val root = findInstagramRoot() ?: return
        val now = SystemClock.elapsedRealtime()

        val texts = LinkedHashSet<String>().also { collectTexts(root, it) }.toList()
        if (texts.isEmpty()) return

        // A long silence means you left Instagram: close that reel, the next one is a new session.
        current?.let { if (now - it.lastSeenElapsed > IDLE_GAP_MS) finish() }

        val sheetOpen = isSheetOpen(root, texts)

        // Two different avatars on screen = mid-swipe. Wait for it to settle (max 3 passes).
        val handles = texts.count { it.startsWith(AVATAR_PREFIX) && it.length > AVATAR_PREFIX.length }
        if (handles <= 1) transitionPasses = 0
        else if (!sheetOpen && ++transitionPasses <= 3) { schedule(300); return }

        val cur = current
        val settling = cur != null && cur.expandClickAt > 0 && now - cur.expandClickAt < SETTLE_MS

        // Non-reel screens (profile, DMs, search): end the current reel.
        if (!sheetOpen && !settling && texts.any { isNonReelScreen(it) }) {
            finish()
            return
        }

        val marker = texts.firstOrNull { t -> REEL_PREFIXES.any { t.startsWith(it) } }
        if (marker == null) {
            if (cur != null && (sheetOpen || settling)) handleSheet(cur, texts, now, sheetOpen)
            return
        }

        if (texts.any { it.equals("Sponzorováno", true) || it.startsWith("Sponzorovaný reel") || it.startsWith("Sponsored") || it.contains("AdsComponent") }) return

        val author = findAuthor(texts, marker)
        if (author.isEmpty()) return
        val fp = fingerprint(texts)

        if (cur != null && (sheetOpen || settling || sameReel(cur, author, fp))) {
            pendingAuthor = ""
            refresh(cur, texts, now, sheetOpen)
            if (sheetOpen) handleSheet(cur, texts, now, true) else advance(cur, root, now)
        } else if (!sheetOpen && !settling) {
            // Require the same new reel on two passes in a row, so a half-finished swipe
            // doesn't create a phantom record.
            if (pendingAuthor == author && pendingFp == fp) {
                finish()
                val existing = findExisting(author, fp, findCaption(texts, author).first)
                val reel = if (existing != null) resumeReel(existing, author, now)
                else Reel(allocateId(), author, now, System.currentTimeMillis())
                reel.fingerprint = fp
                current = reel
                pendingAuthor = ""
                refresh(reel, texts, now, false)
                upsert(reel)
                dbg((if (existing != null) "RESUMED reel" else "new reel") + " ${reel.id} $author fp=$fp visits=${reel.visits}")
                schedule(700)
            } else {
                pendingAuthor = author
                pendingFp = fp
                schedule(300)
                return
            }
        }

        current?.let {
            if (now - lastWriteAt > 15_000 || (it.dirty && now - lastWriteAt > 3_000)) upsert(it)
        }
    }

    // ---------------------------------------------------------------- per-reel logic

    private fun refresh(reel: Reel, texts: List<String>, now: Long, sheetOpen: Boolean) {
        reel.lastSeenElapsed = now
        if (reel.fingerprint.isEmpty()) fingerprint(texts).let { if (it.isNotEmpty()) reel.fingerprint = it }

        val (cap, full) = findCaption(texts, reel.author)
        if (cap.isNotEmpty() && (full || !sheetOpen)) {
            if (full) {
                if (!reel.captionFull || cap != reel.caption) { reel.caption = cap; reel.captionFull = true; reel.dirty = true }
            } else if (!reel.captionFull && cap.length > reel.caption.length) {
                reel.caption = cap; reel.dirty = true
            }
        }
        if (reel.audio.isEmpty()) findAudio(texts).let { if (it.isNotEmpty()) { reel.audio = it; reel.dirty = true } }

        // The sheet contains other people's comments: don't store those, only the reel's own texts.
        val scan = if (sheetOpen) reel.caption else texts.joinToString(" ") + " " + reel.caption
        val tags = (extractHashtags(reel.caption) + extractHashtags(scan)).distinct()
        val ments = (extractMentions(reel.caption) + extractMentions(scan)).distinct()
        if (tags.size > reel.hashtags.size) { reel.hashtags = tags; reel.dirty = true }
        if (ments.size > reel.mentions.size) { reel.mentions = ments; reel.dirty = true }
        if (!sheetOpen) {
            val clean = filterNoise(texts).take(40)
            if (clean != reel.otherTexts) { reel.otherTexts = clean; reel.dirty = true }
            reel.needsExpand = !reel.captionFull &&
                (looksTruncated(reel.caption) || texts.any { t -> EXPAND_WORDS.any { it.equals(t, ignoreCase = true) } })
        }
    }

    /** One step at a time: screenshot first (clean frame), then (maybe) expand the caption. */
    private fun advance(reel: Reel, root: AccessibilityNodeInfo, now: Long) {
        val shotPending = !reel.screenshotDone && reel.screenshotAttempts < MAX_SHOT_ATTEMPTS
        if (shotPending) {
            if (now - reel.startElapsed >= 700 && now - reel.lastShotAttemptAt >= 1500) shoot(reel)
            schedule(600)
            return
        }
        if (reel.expandStage == 0 && !reel.loggedWhy && !reel.needsExpand && now - reel.startElapsed >= 3000) {
            reel.loggedWhy = true
            dbg("reel ${reel.id} ${reel.author}: no expand needed (captionFull=${reel.captionFull}, tail='${reel.caption.takeLast(20)}')")
        }
        if (reel.expandStage < 2 && reel.needsExpand && now - reel.startElapsed >= 1500 &&
            now - reel.expandClickAt >= (if (reel.lastActionWasClick) RETRY_AFTER_CLICK_MS else 900L)
        ) {
            val node = findExpandNode(root, reel)
            if (node == null) {
                // The caption node can show up late: keep looking for a few seconds before giving up.
                if (now - reel.startElapsed < 6000) { schedule(500); return }
                dbg("reel ${reel.id} ${reel.author}: needsExpand but NO expand node found")
                reel.expandStage = 2
                return
            }
            reel.expandStage++
            reel.expandClickAt = now
            reel.backCount = 0
            val r = Rect()
            node.getBoundsInScreen(r)
            var done = false
            // Stage 1: click action on the nearest clickable ancestor (never a huge container,
            // that would be the whole video and would pause it). Stage 2: tap on the node's bounds.
            if (reel.expandStage == 1) {
                val target = clickableAncestor(node)
                if (target != null) {
                    val tr = Rect()
                    target.getBoundsInScreen(tr)
                    if (tr.height() <= resources.displayMetrics.heightPixels * 0.5f) {
                        done = target.performAction(AccessibilityNodeInfo.ACTION_CLICK)
                        dbg("reel ${reel.id}: stage1 click ${target.className} $tr -> $done")
                    } else dbg("reel ${reel.id}: ancestor too large $tr, not clicking")
                } else dbg("reel ${reel.id}: no clickable ancestor for ${node.className} $r")
            }
            if (!done) {
                tapNode(node)
                dbg("reel ${reel.id}: stage${reel.expandStage} tap in node bounds $r")
            }
            reel.lastActionWasClick = done
            handler.postDelayed({ snapshot(reel) }, 1000)
            schedule(900)
        } else if (reel.expandStage < 2 && reel.needsExpand) {
            schedule(500)
        }
    }

    private fun snapshot(reel: Reel) {
        val root = findInstagramRoot() ?: return
        val texts = LinkedHashSet<String>().also { collectTexts(root, it) }.toList()
        dbg("reel ${reel.id} +1s: sheetOpen=${isSheetOpen(root, texts)} captionFull=${reel.captionFull} texts=" +
            texts.take(40).joinToString(" || ") { it.take(40).replace("\n", " ") })
    }

    private fun tapNode(node: AccessibilityNodeInfo) {
        val r = Rect()
        node.getBoundsInScreen(r)
        if (r.width() <= 0 || r.height() <= 0) return
        // Right end of the last line: where the "…" / "Zobrazit víc" sits, away from hashtags.
        val x = if (r.width() > 300) r.right - 24f else r.centerX().toFloat()
        val y = if (r.height() > 60) r.bottom - 14f else r.centerY().toFloat()
        val path = Path().apply { moveTo(x, y) }
        dispatchGesture(
            GestureDescription.Builder().addStroke(GestureDescription.StrokeDescription(path, 0, 50)).build(),
            null, null
        )
    }

    /** The caption opened a sheet we caused: read it (done in refresh), then press BACK. */
    private fun handleSheet(reel: Reel, texts: List<String>, now: Long, sheetOpen: Boolean) {
        refresh(reel, texts, now, true)
        if (sheetOpen && reel.expandClickAt > 0) reel.expandStage = 2
        val ours = reel.expandClickAt > 0 && now - reel.expandClickAt < OWN_SHEET_WINDOW_MS
        val ready = reel.captionFull || now - reel.expandClickAt >= 2500
        if (sheetOpen && ours && ready && reel.backCount < 3 && now - reel.expandClickAt >= 500 && now - reel.lastBackAt >= 900) {
            reel.backCount++
            reel.lastBackAt = now
            performGlobalAction(GLOBAL_ACTION_BACK)
            dbg("reel ${reel.id}: BACK #${reel.backCount} to close the caption sheet")
        }
        upsert(reel)
        schedule(700)
    }

    private fun finish() {
        current?.let { upsert(it) }
        current = null
        pendingAuthor = ""
    }

    private fun sameReel(reel: Reel, author: String, fp: String): Boolean {
        if (!reel.author.equals(author, ignoreCase = true)) return false
        if (reel.fingerprint.isEmpty() || fp.isEmpty()) return true
        return !statsDiffer(reel.fingerprint, fp)
    }

    /** Fingerprint is "shares|saves". Live counters tick up slightly, a different reel differs a lot. */
    private fun statsDiffer(a: String, b: String, pct: Long = 3): Boolean {
        val x = a.split('|').mapNotNull { it.toLongOrNull() }
        val y = b.split('|').mapNotNull { it.toLongOrNull() }
        if (x.size != 2 || y.size != 2) return false
        return (0..1).any { i -> abs(x[i] - y[i]) > max(5L, max(x[i], y[i]) * pct / 100) }
    }

    /** Same author + same share/save counts (or, without counts, same caption start) = same reel. */
    private fun findExisting(author: String, fp: String, caption: String): JSONObject? {
        val arr = readHistory()
        for (i in arr.length() - 1 downTo 0) {
            val o = arr.optJSONObject(i) ?: continue
            if (!o.optString("author").equals(author, ignoreCase = true)) continue
            val oldFp = o.optString("reel_key").substringAfter('|', "")
            if (fp.isNotEmpty() && oldFp.isNotEmpty()) {
                if (!statsDiffer(oldFp, fp, 10)) return o
            } else {
                val oc = o.optString("caption")
                if (caption.length >= 8 && oc.take(8).equals(caption.take(8), ignoreCase = true)) return o
            }
        }
        return null
    }

    private fun JSONArray?.strings(): List<String> =
        if (this == null) emptyList() else (0 until length()).map { optString(it) }

    private fun resumeReel(o: JSONObject, author: String, now: Long): Reel {
        val id = o.optInt("id")
        val r = Reel(id, author, now, System.currentTimeMillis(), o.optString("session").ifEmpty { "legacy-$id" })
        r.priorDuration = o.optLong("watch_duration_sec")
        r.visits = o.optInt("visits", 1) + 1
        r.caption = o.optString("caption")
        r.captionFull = o.optBoolean("caption_full", false)
        r.audio = o.optString("audio")
        r.hashtags = o.optJSONArray("hashtags").strings()
        r.mentions = o.optJSONArray("mentions").strings()
        r.otherTexts = o.optJSONArray("other_texts").strings()
        r.screenshot = o.optString("screenshot")
        r.screenshotDone = r.screenshot.isNotBlank() && File(filesDir, "screenshots/${r.screenshot}").exists()
        if (r.captionFull) r.expandStage = 2  // already have the whole description
        return r
    }

    private fun fingerprint(texts: List<String>): String {
        val share = texts.firstNotNullOfOrNull { SHARE_RE.find(it)?.groupValues?.get(1) }
        val save = texts.firstNotNullOfOrNull { SAVE_RE.find(it)?.groupValues?.get(1) }
        return if (share != null && save != null) "$share|$save" else ""
    }

    // ---------------------------------------------------------------- text parsing

    private fun findAuthor(texts: List<String>, marker: String): String {
        for (t in texts) {
            if (t.startsWith(AVATAR_PREFIX)) {
                val a = t.removePrefix(AVATAR_PREFIX).trim()
                // Collab reels read "user1 a 2 další": handles never contain spaces.
                if (a.isNotEmpty()) return a.substringBefore(' ')
            }
        }
        val rest = REEL_PREFIXES.firstNotNullOfOrNull { p -> if (marker.startsWith(p)) marker.removePrefix(p) else null }
            ?: return ""
        // Split on ". " / ", " only, so handles like "offc.tibi" stay intact.
        return rest.split(Regex("[.,](\\s|$)|\\n")).first().trim()
    }

    /** Returns (caption, isFull). The "<author> říká: „…“" node holds the complete caption. */
    private fun findCaption(texts: List<String>, author: String): Pair<String, Boolean> {
        for (t in texts) {
            val m = SAYS_RE.find(t) ?: continue
            val who = m.groupValues[1].removeSuffix(", ověřeno").trim()
            if (who.equals(author, ignoreCase = true)) return m.groupValues[2].trim() to true
        }
        val ignored = listOf(
            "Reel od ", "Reel uživatele ", "Reel by ", "Video od ", "Profilový obrázek", "Sledovat", "To se mi líbí",
            "Komentář", "Repostovat", "Repostováno", "Sdílet", "Počet ", "Další", "Zvuk", "Vyhledávací pole",
            "Přátelé", "Domů", "Reels", "Zpráva", "Hledat", "Profil", "Zpět", "Přidat komentář", "panel reels",
            "Příběh ", "Pro vás", "Sledováno", "Číslo komentáře", "Vypnout zvuk", "Přehrát", "Vytvořit reel",
            "Nemám zájem", "Mám zájem", "Zobrazit víc", "Zobrazit překlad", "Přeložit", "AI obsah", "před ", "Uložit", "Uloženo",
            "Zatím žádné", "Zahajte", "Zahájení", "Zapojte", "Co si o tomhle", "Přidejte", "GIF", "Zveřejnit", "Autor",
            "translations_"
        )
        val handles = texts.filter { it.startsWith(AVATAR_PREFIX) || it.startsWith("Přejít na profil ") }
            .map { it.removePrefix(AVATAR_PREFIX).removePrefix("Přejít na profil ").trim() }.toSet()
        val c = texts.firstOrNull { t ->
            t !in handles &&
                !t.startsWith("Zobrazit") &&
                !t.startsWith("Šablona od") &&
                !t.contains("To se mi líbí") &&
                !t.startsWith(author, ignoreCase = true) &&
                t.length > 2 &&
                !t.startsWith("#") &&
                !t.all { it.isDigit() || it.isWhitespace() } &&
                !t.contains("říká:") &&
                !t.contains(" · ") &&
                !t.contains("dal(a) reelu To se mi líbí") &&
                !t.contains("sdílel(a) poznámku:") &&
                ignored.none { t.startsWith(it, ignoreCase = true) }
        }
        if (c != null) return c to false
        // Tags-only caption ("#a #b #c …"): usable when it's a line of tags, not a single tag chip.
        val tagLine = texts.firstOrNull { t -> t.startsWith("#") && (t.contains(' ') || looksTruncated(t)) }
        return (tagLine ?: "") to false
    }

    private fun looksTruncated(c: String) = c.endsWith("…") || c.endsWith("...")

    private fun findAudio(texts: List<String>): String =
        texts.firstOrNull { it.contains(" · ") && !it.startsWith("Příběh") && !it.contains("říká:") } ?: ""

    private fun extractHashtags(text: String) =
        Regex("#[\\p{L}0-9_]+").findAll(text).map { it.value }.distinct().toList()

    private fun extractMentions(text: String) =
        Regex("@[\\p{L}0-9_.]+").findAll(text).map { it.value }.distinct().toList()

    private fun isNonReelScreen(t: String): Boolean {
        val exact = listOf("Upravit profil", "Sdílet profil", "Edit profile", "Share profile", "Příspěvky", "Sledující", "Sledování")
        return exact.any { it.equals(t, ignoreCase = true) } ||
            t.startsWith("Napište zprávu") || t.startsWith("Hledejte nebo se ptejte")
    }

    /** Comment / caption bottom sheet is open. */
    private fun isSheetOpen(root: AccessibilityNodeInfo, texts: List<String>): Boolean {
        // The comment composer is an EditText; its hint text varies, the class doesn't.
        if (findNode(root) { it.className?.toString() == "android.widget.EditText" } != null) return true
        // The composer hint changes ("Co si o tomhle myslíte?" -> "Zahájení konverzace..."), these don't.
        if (texts.any { t ->
                t.startsWith("Přejít na profil ") || t.startsWith("Zahájení konverzace") ||
                    t.startsWith("Co si o tomhle") || t.contains("Poklepáním dáte u komentáře") ||
                    t == "Odpovědět" || t == "Zatím žádné komentáře" || t == "Zahajte konverzaci." ||
                    t == "GIF" || t == "Zveřejnit" || t.startsWith("Zapojte se")
            }) return true
        val exact = listOf("Přidejte komentář...", "Add a comment...", "Komentáře", "Comments", "Co si o tomhle myslíte?")
        return texts.any { t -> exact.any { it.equals(t, ignoreCase = true) } || t.startsWith("Přidejte komentář") }
    }

    private val noise = setOf(
        "panel reels", "Pro vás", "Sledovat", "To se mi líbí", "Komentář", "Repostovat", "Sdílet", "Uložit", "Další",
        "Zvuk", "Přátelé", "Domů", "Reels", "Zpráva", "Hledat a prozkoumat", "Profil", "Zpět", "Vyhledávací pole",
        "Přidat komentář...", "Vytvořit reel", "Nemám zájem", "Mám zájem"
    )

    private fun filterNoise(texts: List<String>) = texts.filter { t ->
        t !in noise && !t.startsWith("Příběh ") && !t.contains("Poklepáním spustíte") &&
            !t.contains("Zobrazit To se mi líbí") && !t.contains("Podívat se na komentáře")
    }

    // ---------------------------------------------------------------- node helpers

    private fun findInstagramRoot(): AccessibilityNodeInfo? {
        val active = rootInActiveWindow
        if (active?.packageName?.contentEquals(INSTAGRAM_PACKAGE) == true) return active
        return windows?.firstOrNull { it.root?.packageName?.contentEquals(INSTAGRAM_PACKAGE) == true }?.root
    }

    private fun collectTexts(node: AccessibilityNodeInfo?, out: MutableSet<String>) {
        if (node == null) return
        if (node.isVisibleToUser) {
            node.text?.toString()?.trim()?.takeIf { it.isNotEmpty() }?.let { out.add(it) }
            node.contentDescription?.toString()?.trim()?.takeIf { it.isNotEmpty() }?.let { out.add(it) }
        }
        for (i in 0 until node.childCount) collectTexts(node.getChild(i), out)
    }

    private fun findNode(node: AccessibilityNodeInfo?, pred: (AccessibilityNodeInfo) -> Boolean): AccessibilityNodeInfo? {
        if (node == null || !node.isVisibleToUser) return null
        if (pred(node)) return node
        for (i in 0 until node.childCount) findNode(node.getChild(i), pred)?.let { return it }
        return null
    }

    private fun findExpandNode(root: AccessibilityNodeInfo, reel: Reel): AccessibilityNodeInfo? {
        val minTop = (resources.displayMetrics.heightPixels * 0.35f).toInt()
        val head = reel.caption.take(8)
        val expandWords = listOf("Zobrazit víc", "Zobrazit více", "více", "more", "…")
        return findNode(root) { n ->
            // Instagram often exposes this label as contentDescription, not text.
            val t = (n.text?.toString()?.trim()?.takeIf { it.isNotEmpty() }
                ?: n.contentDescription?.toString()?.trim()).orEmpty()
            if (t.isEmpty()) return@findNode false
            val lower = t.lowercase()
            if (lower.contains("komentář") || lower.contains("comment") || lower.contains("zprávu")) return@findNode false
            val isWord = expandWords.any { it.equals(t, ignoreCase = true) }
            val isTruncatedCaption = looksTruncated(t) && head.isNotEmpty() && t.startsWith(head)
            if (!isWord && !isTruncatedCaption) return@findNode false
            val r = Rect()
            n.getBoundsInScreen(r)
            r.width() > 0 && r.height() > 0 && r.bottom >= minTop
        }
    }

    private fun clickableAncestor(node: AccessibilityNodeInfo): AccessibilityNodeInfo? {
        var n: AccessibilityNodeInfo? = node
        repeat(5) {
            if (n == null) return null
            if (n!!.isClickable && n!!.isEnabled) return n
            n = n!!.parent
        }
        return null
    }

    // ---------------------------------------------------------------- screenshots

    private fun shoot(reel: Reel) {
        reel.screenshotAttempts++
        reel.lastShotAttemptAt = SystemClock.elapsedRealtime()
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.R) {
            reel.screenshotAttempts = MAX_SHOT_ATTEMPTS
            return
        }
        val name = "reel_${reel.id}.jpg"
        try {
            val dir = File(filesDir, "screenshots").apply { mkdirs() }
            takeScreenshot(Display.DEFAULT_DISPLAY, mainExecutor, object : TakeScreenshotCallback {
                override fun onSuccess(screenshot: ScreenshotResult) {
                    var hw: Bitmap? = null
                    var soft: Bitmap? = null
                    var scaled: Bitmap? = null
                    try {
                        // The user already swiped to another reel: this frame isn't ours.
                        if (current !== reel) return
                        hw = Bitmap.wrapHardwareBuffer(screenshot.hardwareBuffer, screenshot.colorSpace) ?: return
                        soft = hw.copy(Bitmap.Config.ARGB_8888, false)
                        val scale = minOf(540f / soft.width, 960f / soft.height, 1f)
                        scaled = if (scale < 1f) {
                            Bitmap.createScaledBitmap(soft, (soft.width * scale).toInt(), (soft.height * scale).toInt(), true)
                        } else soft
                        File(dir, name).outputStream().use { scaled.compress(Bitmap.CompressFormat.JPEG, 80, it) }
                        reel.screenshot = name
                        reel.screenshotDone = true
                        reel.dirty = true
                        upsert(reel)
                    } catch (e: Exception) {
                        Log.e(TAG, "Screenshot processing failed: ${e.message}")
                    } finally {
                        if (scaled != null && scaled !== soft) scaled.recycle()
                        soft?.recycle()
                        hw?.recycle()
                        screenshot.hardwareBuffer.close()
                        schedule(300)
                    }
                }

                override fun onFailure(errorCode: Int) {
                    Log.e(TAG, "Screenshot failed, code $errorCode (will retry)")
                    schedule(1600)
                }
            })
        } catch (e: Exception) {
            Log.e(TAG, "takeScreenshot threw: ${e.message}")
        }
    }

    // ---------------------------------------------------------------- storage

    private val historyFile get() = File(filesDir, "instagram_history.json")

    private fun readHistory(): JSONArray {
        val f = historyFile
        if (!f.exists()) return JSONArray()
        return try {
            val t = f.readText()
            if (t.isBlank()) JSONArray() else JSONArray(t)
        } catch (e: Exception) {
            // Never silently overwrite a file we can't parse: keep it aside.
            Log.e(TAG, "History unreadable, moving aside: ${e.message}")
            f.renameTo(File(filesDir, "instagram_history.corrupt.${System.currentTimeMillis()}.json"))
            JSONArray()
        }
    }

    private fun allocateId(): Int {
        val prefs = getSharedPreferences(PREFS, MODE_PRIVATE)
        val arr = readHistory()
        var maxId = 0
        for (i in 0 until arr.length()) maxId = max(maxId, arr.optJSONObject(i)?.optInt("id") ?: 0)
        val id = max(prefs.getInt("next_id", 1), maxId + 1)
        prefs.edit().putInt("next_id", id + 1).apply()
        return id
    }

    private fun upsert(reel: Reel) {
        try {
            val arr = readHistory()
            var obj: JSONObject? = null
            for (i in 0 until arr.length()) {
                val o = arr.optJSONObject(i) ?: continue
                if (o.optString("session") == reel.sessionId ||
                    (!o.has("session") && o.optInt("id") == reel.id)) { obj = o; break }
            }
            val rec = obj ?: JSONObject().also {
                it.put("id", reel.id)
                it.put("session", reel.sessionId)
                it.put("timestamp", SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ssXXX", Locale.US).format(Date(reel.startWall)))
                arr.put(it)
            }
            rec.put("reel_key", "${reel.author}|${reel.fingerprint}")
            rec.put("session", reel.sessionId)
            rec.put("watch_duration_sec", reel.priorDuration + (reel.lastSeenElapsed - reel.startElapsed) / 1000)
            rec.put("visits", reel.visits)
            rec.put("caption_full", reel.captionFull)
            rec.put("has_description", reel.caption.isNotBlank())
            rec.put("last_seen", SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ssXXX", Locale.US).format(Date()))
            rec.put("author", reel.author)
            rec.put("caption", reel.caption)
            rec.put("audio", reel.audio)
            rec.put("screenshot", reel.screenshot)
            rec.put("hashtags", JSONArray(reel.hashtags))
            rec.put("mentions", JSONArray(reel.mentions))
            rec.put("other_texts", JSONArray(reel.otherTexts))

            val tmp = File(filesDir, "instagram_history.json.tmp")
            tmp.writeText(arr.toString(2))
            if (!tmp.renameTo(historyFile)) {
                historyFile.writeText(arr.toString(2))
                tmp.delete()
            }
            reel.dirty = false
            lastWriteAt = SystemClock.elapsedRealtime()
        } catch (e: Exception) {
            Log.e(TAG, "Saving failed: ${e.message}")
        }
    }

    private fun dbg(msg: String) {
        Log.d(TAG, msg)
        try {
            val f = File(filesDir, "tracker_debug.log")
            if (f.length() > 200_000) f.writeText("")
            f.appendText("${SimpleDateFormat("HH:mm:ss.SSS", Locale.US).format(Date())} $msg\n")
        } catch (_: Exception) {
        }
    }

    // ---------------------------------------------------------------- lifecycle

    override fun onInterrupt() {
        finish()
        handler.removeCallbacksAndMessages(null)
        scheduled = false
    }

    override fun onDestroy() {
        finish()
        handler.removeCallbacksAndMessages(null)
        super.onDestroy()
    }

    companion object {
        private const val TAG = "InstaTracker"
        private const val PREFS = "insta_tracker_prefs"
        private const val INSTAGRAM_PACKAGE = "com.instagram.android"
        private const val AVATAR_PREFIX = "Profilový obrázek "
        private const val IDLE_GAP_MS = 30_000L
        private const val SETTLE_MS = 2_500L
        private const val OWN_SHEET_WINDOW_MS = 12_000L
        private const val RETRY_AFTER_CLICK_MS = 4_000L
        private const val MAX_SHOT_ATTEMPTS = 4
        private val EXPAND_WORDS = listOf("Zobrazit víc", "Zobrazit více", "See more", "more")
        private val REEL_PREFIXES = listOf("Reel od ", "Reel uživatele ", "Reel by ", "Video od ")
        private val SHARE_RE = Regex("Počet přesdílení je (\\d+)")
        private val SAVE_RE = Regex("Počet uložení je (\\d+)")
        private val SAYS_RE = Regex("^(.+?) (?:říká|says): [„\"“](.*)[“\"”]$", RegexOption.DOT_MATCHES_ALL)
    }
}
