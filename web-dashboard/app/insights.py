"""Plain-language insight cards built from topic counts."""


def build_recent_window_summary(recent_rows, all_rows):
    recent_total = sum(count for _, count in (recent_rows or []))
    dominant_topic = recent_rows[0][0] if recent_rows else None
    dominant_count = recent_rows[0][1] if recent_rows else 0
    overall_top_topic = all_rows[0][0] if all_rows else None
    overall_top_count = all_rows[0][1] if all_rows else 0

    return {
        "window_days": 30,
        "recent_total": recent_total,
        "dominant_topic": dominant_topic,
        "dominant_count": dominant_count,
        "overall_top_topic": overall_top_topic,
        "overall_top_count": overall_top_count,
        "dominant_share": round((dominant_count / recent_total) * 100) if recent_total and dominant_count else 0,
    }


def build_topic_shift_summary(all_rows, recent_rows):
    if not all_rows and not recent_rows:
        return []

    all_map = {name: count for name, count in (all_rows or [])}
    recent_map = {name: count for name, count in (recent_rows or [])}
    all_total = sum(all_map.values())
    recent_total = sum(recent_map.values())

    topics = sorted(set(all_map) | set(recent_map))
    shifts = []
    for topic in topics:
        overall_count = all_map.get(topic, 0)
        recent_count = recent_map.get(topic, 0)
        expected_recent = (overall_count * recent_total / all_total) if all_total and recent_total else 0
        delta = recent_count - expected_recent
        shifts.append((topic, delta, recent_count, overall_count))

    positive = [item for item in shifts if item[1] >= 0]
    negative = [item for item in shifts if item[1] < 0]

    positive.sort(key=lambda item: (-item[2], -item[1]))
    negative.sort(key=lambda item: (item[1], item[2]))

    ordered = positive + negative
    return [(topic, round(delta, 2), recent_count, overall_count) for topic, delta, recent_count, overall_count in ordered]


def build_topic_insights(all_rows, recent_rows):
    insights = []

    if recent_rows:
        recent_name, recent_count = recent_rows[0]
        recent_total = sum(count for _, count in recent_rows)
        recent_share = round((recent_count / recent_total) * 100) if recent_total else 0

        if all_rows:
            overall_name, overall_count = all_rows[0]
            label = overall_name if overall_name == recent_name else recent_name
            insight_text = (
                f"V posledních 30 dnech dominuje {recent_name} ({recent_count} záznamů, {recent_share}% nedávného obsahu). "
                f"Celkově nejvíce vystupuje {overall_name} ({overall_count} záznamů), takže profil vykazuje výrazný, ale stále se rozvíjející vzorec."
            )
        else:
            label = recent_name
            insight_text = (
                f"V posledních 30 dnech se {recent_name} vyskytuje {recent_count}x, což je dominantní vzor v aktuálním období."
            )

        insights.append({
            "title": "Reflexní vývoj",
            "label": label,
            "text": insight_text,
            "note": f"Tento vzorec naznačuje, že v posledních 30 dnech má {recent_name} výraznější místo ve vašem profilu než jindy.",
        })

        insights.append({
            "title": "Nejčastější téma",
            "label": recent_name,
            "text": f"V posledních 30 dnech se {recent_name} vyskytuje {recent_count}x.",
            "note": "To je aktuální hlavní osa vašeho obsahu za poslední měsíc.",
        })

    if all_rows:
        overall_name, overall_count = all_rows[0]
        insights.append({
            "title": "Celkový profil",
            "label": overall_name,
            "text": f"Celkově je nejvíce zastoupené téma {overall_name} ({overall_count} záznamů).",
            "note": "Tento profil ukazuje, jaké téma tvoří vaše dlouhodobější zaměření.",
        })

    if len(recent_rows) > 1:
        second_name, second_count = recent_rows[1]
        insights.append({
            "title": "Druhý nejčastější trend",
            "label": second_name,
            "text": f"Za posledních 30 dní je druhé nejčastější téma {second_name} ({second_count} záznamů).",
            "note": "Druhé téma doplňuje primární vzorec a ukazuje, co je vedle něj ještě relevantní.",
        })

    return insights[:4]
