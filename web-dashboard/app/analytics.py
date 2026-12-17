"""Attention analytics: where the watch time goes.

Pure functions over plain dicts, so they are easy to test and later reuse for AI-assigned topics.
A post dict needs: created_at (datetime|None), author, watch_seconds, visits, hashtags (list),
categories (list of names), has_description.
"""
from collections import defaultdict
from datetime import datetime, timedelta
from statistics import median

SKIM_SECONDS = 4      # leaving within this many seconds = skimmed past
ENGAGED_SECONDS = 10  # staying at least this long = actually watched
UNASSIGNED = "Neurčeno"


def is_attention_post(post: dict) -> bool:
    return bool(post.get("author")) or (post.get("watch_seconds") or 0) > 0


def _fmt_duration(seconds: float) -> str:
    seconds = int(round(seconds))
    if seconds < 60:
        return f"{seconds} s"
    minutes, sec = divmod(seconds, 60)
    if minutes < 60:
        return f"{minutes} min {sec:02d} s"
    hours, minutes = divmod(minutes, 60)
    return f"{hours} h {minutes:02d} min"


def _week_start(dt):
    return (dt.date() - timedelta(days=dt.weekday())).isoformat()


def _as_datetime(value):
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return None
    return value


def build_attention_analytics(posts: list[dict]) -> dict:
    items = [p for p in posts if is_attention_post(p)]
    if not items:
        return {"available": False, "total_reels": 0}

    seconds = [p.get("watch_seconds") or 0 for p in items]
    total = sum(seconds)
    n = len(items)
    skimmed = sum(1 for s in seconds if s <= SKIM_SECONDS)
    engaged = sum(1 for s in seconds if s >= ENGAGED_SECONDS)
    rewatched = sum(1 for p in items if (p.get("visits") or 1) > 1)
    no_desc = sum(1 for p in items if not p.get("has_description", True))

    totals = {
        "total_reels": n,
        "total_seconds": total,
        "total_label": _fmt_duration(total),
        "avg_seconds": round(total / n, 1),
        "median_seconds": median(seconds),
        "skim_count": skimmed,
        "skim_pct": round(100 * skimmed / n),
        "engaged_count": engaged,
        "engaged_pct": round(100 * engaged / n),
        "rewatched_count": rewatched,
        "no_description_count": no_desc,
    }

    # Topics: a Reel's seconds are split evenly across its topics so nothing is counted twice.
    topic_secs, topic_cnt, topic_engaged = defaultdict(float), defaultdict(int), defaultdict(int)
    for p, s in zip(items, seconds):
        cats = p.get("categories") or [UNASSIGNED]
        for c in cats:
            topic_secs[c] += s / len(cats)
            topic_cnt[c] += 1
            if s >= ENGAGED_SECONDS:
                topic_engaged[c] += 1
    topics = sorted(
        ({"name": c, "seconds": round(topic_secs[c], 1), "count": topic_cnt[c], "engaged": topic_engaged[c],
          "share_pct": round(100 * topic_secs[c] / total) if total else 0} for c in topic_secs),
        key=lambda t: -t["seconds"],
    )

    creators_map = defaultdict(lambda: {"reels": 0, "seconds": 0})
    for p, s in zip(items, seconds):
        if p.get("author"):
            creators_map[p["author"]]["reels"] += 1
            creators_map[p["author"]]["seconds"] += s
    creators = sorted(({"author": a, **v} for a, v in creators_map.items()),
                      key=lambda c: (-c["seconds"], -c["reels"]))[:10]

    tag_cnt, tag_secs = defaultdict(int), defaultdict(int)
    for p, s in zip(items, seconds):
        for t in set(p.get("hashtags") or []):
            tag_cnt[t] += 1
            tag_secs[t] += s
    hashtags = sorted(({"tag": t, "count": c, "seconds": tag_secs[t]} for t, c in tag_cnt.items()),
                      key=lambda t: (-t["count"], -t["seconds"]))[:15]

    hours = [{"hour": h, "reels": 0, "seconds": 0} for h in range(24)]
    weeks = defaultdict(lambda: defaultdict(float))
    for p, s in zip(items, seconds):
        dt = _as_datetime(p.get("created_at"))
        if dt:
            hours[dt.hour]["reels"] += 1
            hours[dt.hour]["seconds"] += s
            cats = p.get("categories") or [UNASSIGNED]
            for c in cats:
                weeks[_week_start(dt)][c] += s / len(cats)
    top_topics = [t["name"] for t in topics[:5]]
    weekly = [{"week": w, "topics": {c: round(weeks[w].get(c, 0), 1) for c in top_topics}} for w in sorted(weeks)]

    # Two honest layers: measured facts, and softer readings of them.
    facts, interpretations = [], []
    facts.append({"title": "Čas strávený Reels", "value": totals["total_label"],
                  "text": f"{n} Reels, průměrně {totals['avg_seconds']} s na jeden."})
    facts.append({"title": "Rychlé přeskočení", "value": f"{totals['skim_pct']} %",
                  "text": f"{skimmed} z {n} Reels jsi opustil do {SKIM_SECONDS} s."})
    facts.append({"title": "Opravdu sledováno", "value": f"{totals['engaged_pct']} %",
                  "text": f"{engaged} Reels jsi sledoval aspoň {ENGAGED_SECONDS} s."})
    if rewatched:
        facts.append({"title": "Vrácení se", "value": str(rewatched), "text": "Reels, ke kterým ses vrátil."})

    known = [t for t in topics if t["name"] != UNASSIGNED]
    if known and total:
        lead = known[0]
        interpretations.append({
            "title": "Téma s nejvíce času", "label": lead["name"],
            "text": f"{lead['name']} tvoří {lead['share_pct']} % času ({lead['count']} Reels).",
            "note": "Odhad podle klíčových slov a hashtagů; automatická kategorizace se může mýlit.",
        })
    unassigned = topic_cnt.get(UNASSIGNED, 0)
    if unassigned and unassigned >= n / 2:
        interpretations.append({
            "title": "Hodně Reels bez tématu", "label": UNASSIGNED,
            "text": f"{unassigned} z {n} Reels zatím nemá téma (často bez popisu).",
            "note": "Tohle vyřeší rozpoznání obrazu a textu ze screenshotů.",
        })
    if hashtags:
        interpretations.append({
            "title": "Nejčastější hashtag", "label": "#" + hashtags[0]["tag"],
            "text": f"Objevil se u {hashtags[0]['count']} Reels.",
            "note": "Hashtagy jsou to, co tvůrci chtěli, ne nutně to, co video je.",
        })

    return {
        "available": True, **totals,
        "topics": topics, "creators": creators, "hashtags": hashtags,
        "hours": hours, "weekly": weekly, "weekly_topics": top_topics,
        "facts": facts, "interpretations": interpretations,
    }
