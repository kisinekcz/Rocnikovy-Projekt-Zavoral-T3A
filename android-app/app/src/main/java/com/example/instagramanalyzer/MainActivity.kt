package com.example.instagramanalyzer

import android.content.ComponentName
import android.content.Intent
import android.content.res.ColorStateList
import android.os.Bundle
import android.provider.Settings
import android.text.TextUtils
import android.view.View
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.core.content.FileProvider
import org.json.JSONArray
import java.io.File
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

class MainActivity : AppCompatActivity() {

    private lateinit var statusDot: View
    private lateinit var statusTitle: TextView
    private lateinit var statusHint: TextView
    private lateinit var statReels: TextView
    private lateinit var statShots: TextView
    private lateinit var statSize: TextView
    private lateinit var recentList: android.widget.LinearLayout

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        statusDot = findViewById(R.id.statusDot)
        statusTitle = findViewById(R.id.statusTitle)
        statusHint = findViewById(R.id.statusHint)
        statReels = findViewById(R.id.statReels)
        statShots = findViewById(R.id.statShots)
        statSize = findViewById(R.id.statSize)
        recentList = findViewById(R.id.recentList)

        findViewById<View>(R.id.btnSettings).setOnClickListener {
            startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS))
        }
        findViewById<View>(R.id.btnExport).setOnClickListener { exportJsonFile() }
        findViewById<View>(R.id.btnClear).setOnClickListener { confirmClear() }
    }

    override fun onResume() {
        super.onResume()
        updateStatus()
    }

    private fun historyFile() = File(filesDir, "instagram_history.json")

    private fun readHistory(): JSONArray = try {
        val f = historyFile()
        if (f.exists()) JSONArray(f.readText()) else JSONArray()
    } catch (e: Exception) {
        JSONArray()
    }

    private fun updateStatus() {
        val enabled = isAccessibilityServiceEnabled()
        statusDot.backgroundTintList = ColorStateList.valueOf(
            ContextCompat.getColor(this, if (enabled) R.color.positive else R.color.warning)
        )
        statusTitle.setText(if (enabled) R.string.status_on else R.string.status_off)
        statusHint.setText(if (enabled) R.string.status_on_hint else R.string.status_off_hint)

        val history = readHistory()
        val shots = File(filesDir, "screenshots").listFiles()?.size ?: 0
        statReels.text = history.length().toString()
        statShots.text = shots.toString()
        statSize.text = formatSize(dirSize(filesDir))

        recentList.removeAllViews()
        if (history.length() == 0) {
            recentList.addView(row(getString(R.string.recent_empty), "", muted = true))
            return
        }
        for (i in history.length() - 1 downTo maxOf(0, history.length() - 5)) {
            val o = history.optJSONObject(i) ?: continue
            val sec = o.optLong("watch_duration_sec")
            val visits = o.optInt("visits", 1)
            val right = buildString {
                append("$sec s")
                if (visits > 1) append("  ×$visits")
            }
            recentList.addView(row("@" + o.optString("author"), right, muted = false))
        }
    }

    private fun row(left: String, right: String, muted: Boolean): View {
        val l = android.widget.LinearLayout(this).apply {
            orientation = android.widget.LinearLayout.HORIZONTAL
            setPadding(0, dp(8), 0, dp(8))
        }
        val color = ContextCompat.getColor(this, if (muted) R.color.muted else R.color.ink)
        l.addView(TextView(this).apply {
            text = left
            setTextColor(color)
            textSize = 15f
            maxLines = 1
            ellipsize = TextUtils.TruncateAt.END
            layoutParams = android.widget.LinearLayout.LayoutParams(0, -2, 1f)
        })
        if (right.isNotEmpty()) {
            l.addView(TextView(this).apply {
                text = right
                setTextColor(ContextCompat.getColor(this@MainActivity, R.color.muted))
                textSize = 13f
            })
        }
        return l
    }

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    private fun dirSize(f: File): Long =
        if (f.isFile) f.length() else f.listFiles()?.sumOf { dirSize(it) } ?: 0L

    private fun formatSize(bytes: Long): String = when {
        bytes >= 1_048_576 -> String.format(java.util.Locale.US, "%.1f MB", bytes / 1_048_576.0)
        else -> "${maxOf(0L, bytes / 1024)} KB"
    }

    private fun isAccessibilityServiceEnabled(): Boolean {
        val enabled = Settings.Secure.getString(
            contentResolver,
            Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES
        ) ?: return false
        val expected = ComponentName(this, InstaTrackerService::class.java).flattenToString()
        return TextUtils.SimpleStringSplitter(':').apply { setString(enabled) }
            .any { it.equals(expected, ignoreCase = true) }
    }

    private fun confirmClear() {
        AlertDialog.Builder(this)
            .setTitle(R.string.clear_confirm_title)
            .setMessage(R.string.clear_confirm_body)
            .setPositiveButton(R.string.clear_confirm_yes) { _, _ -> clearHistory() }
            .setNegativeButton(R.string.cancel, null)
            .show()
    }

    private fun clearHistory() {
        historyFile().delete()
        File(filesDir, "screenshots").listFiles()?.forEach { it.delete() }
        File(filesDir, "instagram_export.zip").delete()
        File(filesDir, "tracker_debug.log").delete()
        getSharedPreferences("insta_tracker_prefs", MODE_PRIVATE).edit().clear().apply()
        updateStatus()
        Toast.makeText(this, "Historie a screenshoty smazány", Toast.LENGTH_SHORT).show()
    }

    private fun exportJsonFile() {
        val file = historyFile()
        if (!file.exists() || file.length() == 0L) {
            Toast.makeText(this, "Zatím nejsou uložena žádná data", Toast.LENGTH_SHORT).show()
            return
        }

        try {
            val zipFile = File(filesDir, "instagram_export.zip")
            ZipOutputStream(zipFile.outputStream()).use { zipOut ->
                zipOut.putNextEntry(ZipEntry("instagram_history.json"))
                file.inputStream().copyTo(zipOut)
                zipOut.closeEntry()

                val debugLog = File(filesDir, "tracker_debug.log")
                if (debugLog.exists()) {
                    zipOut.putNextEntry(ZipEntry("tracker_debug.log"))
                    debugLog.inputStream().copyTo(zipOut)
                    zipOut.closeEntry()
                }

                File(filesDir, "screenshots").listFiles()?.forEach { screenshotFile ->
                    zipOut.putNextEntry(ZipEntry("screenshots/${screenshotFile.name}"))
                    screenshotFile.inputStream().copyTo(zipOut)
                    zipOut.closeEntry()
                }
            }

            val uri = FileProvider.getUriForFile(this, "${packageName}.fileprovider", zipFile)
            val shareIntent = Intent(Intent.ACTION_SEND).apply {
                type = "application/zip"
                putExtra(Intent.EXTRA_STREAM, uri)
                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            }
            startActivity(Intent.createChooser(shareIntent, "Exportovat ZIP dat a screenshotů"))
        } catch (e: Exception) {
            Toast.makeText(this, "Chyba při exportu: ${e.message}", Toast.LENGTH_SHORT).show()
        }
    }
}
