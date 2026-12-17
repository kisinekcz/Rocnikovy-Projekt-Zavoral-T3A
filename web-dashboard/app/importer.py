"""Reading Instagram / phone-app JSON exports into normalized records.

Supported shapes:
  * v2 app export  - records with a string `session` and `watch_duration_sec` (InstagramAnalyzer app)
  * legacy app scan - records with `reel_key` but no `session`
  * plain Instagram data exports (caption/text/title ...)
Every record gets a stable `key`, so re-importing the same file never duplicates anything.
"""
import hashlib
import re
from datetime import datetime, timedelta
from typing import Any

from .topics import infer_topics_from_text

def _looks_like_instagram_record(value: Any):
    if not isinstance(value, dict):
        return False

    record_markers = (
        "caption",
        "text",
        "title",
        "description",
        "summary",
        "media_type",
        "timestamp",
        "creation_timestamp",
        "taken_at_timestamp",
        "reel_key",
        "shortcode",
        "edge_media_to_caption",
    )

    if any(marker in value for marker in record_markers):
        return True

    return False


def summarize_instagram_payload(payload: Any):
    candidate_keys = ["posts", "media", "items", "content", "data", "post", "entries", "edges", "node"]

    def collect_array(value: Any, seen=None):
        if seen is None:
            seen = set()

        if isinstance(value, list):
            collected = []
            for item in value:
                collected.extend(collect_array(item, seen))
            return collected

        if isinstance(value, dict):
            if _looks_like_instagram_record(value):
                signature = (
                    value.get("id") or value.get("shortcode") or value.get("pk") or value.get("text") or value.get("caption") or value.get("title") or str(value)[:80]
                )
                if signature not in seen:
                    seen.add(signature)
                    return [value]
                return []

            collected = []
            for key in candidate_keys:
                nested = value.get(key)
                if isinstance(nested, list):
                    for item in nested:
                        collected.extend(collect_array(item, seen))
                    if collected:
                        return collected
                elif isinstance(nested, dict):
                    nested_out = collect_array(nested, seen)
                    if nested_out:
                        return nested_out

            for nested_value in value.values():
                if isinstance(nested_value, list):
                    for item in nested_value:
                        collected.extend(collect_array(item, seen))
                    if collected:
                        return collected
                elif isinstance(nested_value, dict):
                    nested_out = collect_array(nested_value, seen)
                    if nested_out:
                        return nested_out

            return collected

        return []

    records = collect_array(payload)
    if not records:
        return {"is_likely_instagram_export": False, "record_count": 0, "preview": []}

    preview = []
    for item in records[:3]:
        if isinstance(item, dict):
            nested = item.get("node") if isinstance(item.get("node"), dict) else item
            for field in ("caption", "text", "title", "media_type", "creation_timestamp", "timestamp", "shortcode"):
                value = nested.get(field)
                if value:
                    preview.append(str(value)[:140])
                    break
            else:
                preview.append("Položka bez textového popisu")
        elif item is not None:
            preview.append(str(item)[:140])

    return {
        "is_likely_instagram_export": True,
        "record_count": len(records),
        "preview": preview,
    }


def _to_naive_local(value: datetime):
    """The phone writes e.g. 14:50+01:00: keep that wall-clock time, so the result doesn't depend on
    the server's time zone. A UTC stamp (Z / +00:00) is converted to this machine's local time."""
    if value.tzinfo is None:
        return value
    if value.utcoffset() == timedelta(0):
        return value.astimezone().replace(tzinfo=None)
    return value.replace(tzinfo=None)


def parse_instagram_timestamp(value: Any):
    if value is None:
        return None
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(float(value))
        except (OverflowError, OSError, ValueError):
            return None
    if isinstance(value, str):
        cleaned = value.strip()
        if not cleaned:
            return None
        if cleaned.endswith("Z"):
            cleaned = cleaned[:-1] + "+00:00"
        try:
            return _to_naive_local(datetime.fromisoformat(cleaned))
        except ValueError:
            try:
                return datetime.fromtimestamp(float(cleaned))
            except ValueError:
                return None
    return None


def _extract_text_from_item(item: Any):
    if not isinstance(item, dict):
        return None

    for key in ("caption", "text", "title", "description", "summary"):
        value = item.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
        if isinstance(value, dict):
            nested_text = _extract_text_from_item(value)
            if nested_text:
                return nested_text

    for nested_key in ("edge_media_to_caption", "edges", "node"):
        nested = item.get(nested_key)
        if isinstance(nested, list):
            for entry in nested:
                text = _extract_text_from_item(entry)
                if text:
                    return text
        if isinstance(nested, dict):
            text = _extract_text_from_item(nested)
            if text:
                return text

    for nested_value in item.values():
        if isinstance(nested_value, list):
            for entry in nested_value:
                text = _extract_text_from_item(entry)
                if text:
                    return text
        elif isinstance(nested_value, dict):
            text = _extract_text_from_item(nested_value)
            if text:
                return text

    return None


def _extract_media_type(item: Any):
    if not isinstance(item, dict):
        return "unknown"

    raw = item.get("media_type") or item.get("type") or item.get("__typename")
    if isinstance(raw, str):
        value = raw.lower()
        if "video" in value:
            return "video"
        if "image" in value:
            return "image"
        if "carousel" in value:
            return "carousel"

    if item.get("is_video") is True:
        return "video"
    if item.get("is_carousel") is True:
        return "carousel"
    return "unknown"


def _clean_mobile_scan_caption(value: Any):
    if not isinstance(value, str):
        return None

    words = [word for word in value.strip().split() if not word.startswith("#")]
    cleaned = " ".join(words)
    cleaned = cleaned.rstrip("… ").rstrip()
    while cleaned.endswith("..."):
        cleaned = cleaned[:-3].rstrip()
    if not cleaned:
        return None

    if len(words) == 1 and "/" in words[0]:
        parts = words[0].split("/", 1)
        if all(part.isdigit() for part in parts):
            return None

    return cleaned


def _is_mobile_scan_noise(value: str, audio: str):
    lowered = value.strip().casefold()
    if not lowered or lowered == audio:
        return True
    words = lowered.split()
    if len(words) <= 2 and words[0] in {"and", "or", "but", "because"} and not value.rstrip().endswith((".", "?", "!")):
        return True

    noise_prefixes = (
        "profilový obrázek", "profile picture", "sledovat ", "follow ",
        "zobrazit překlad", "view translation", "repostováno", "reposted",
        "počet přesdílení", "number of shares", "počet uložení", "number of saves",
        "přejít na profil", "go to profile", "odpovědět", "reply", "comment",
        "zobrazit příběh", "show story", "to se mi líbí", "zapojte se do konverzace",
        "add a comment", "vypnout zvuk", "přehrát", "hlasovat", "vote", "autor",
    )
    if lowered.startswith(noise_prefixes) or " přidal(a) komentář:" in lowered or " added a comment:" in lowered:
        return True
    if re.match(r"před\s+\d+\s+(?:hodin|dny|minut)", lowered):
        return True
    if re.fullmatch(r"\d{1,2}\.\s+[a-zá-ž]+", lowered):
        return True
    return False


def _extract_mobile_scan_text(item: dict[str, Any]):
    author = str(item.get("author") or "").strip()
    audio = str(item.get("audio") or "").strip().casefold()
    caption = _clean_mobile_scan_caption(item.get("caption"))
    if caption and not _is_mobile_scan_noise(caption, audio):
        display_text = caption
    else:
        display_text = ""
        other_texts = item.get("other_texts")
        if isinstance(other_texts, list):
            owner_profile_seen = False

            for candidate in other_texts:
                if not isinstance(candidate, str):
                    continue
                lowered = candidate.casefold()
                if lowered.startswith(("profilový obrázek ", "profile picture ")):
                    profile_name = candidate.split(" ", 2)[-1].strip()
                    if profile_name.casefold() != author.casefold():
                        break
                    owner_profile_seen = True
                    continue
                if not owner_profile_seen:
                    continue

                marker = " říká:" if " říká:" in lowered else " says:" if " says:" in lowered else None
                if marker is not None:
                    marker_index = lowered.find(marker)
                    speaker = candidate[:marker_index].strip()
                    if speaker.casefold() != author.casefold():
                        continue
                    candidate_text = candidate[marker_index + len(marker):].strip().strip("„“\"' ")
                else:
                    candidate_text = candidate.strip()

                if candidate_text == author or candidate_text == "•" or candidate_text[:1].isdigit():
                    continue
                if candidate_text.startswith("@") or "." in candidate_text and " " not in candidate_text:
                    continue

                cleaned = _clean_mobile_scan_caption(candidate_text)
                if cleaned and not _is_mobile_scan_noise(cleaned, audio):
                    display_text = cleaned
                    if marker is not None or not _is_mobile_scan_noise(candidate_text, audio):
                        break

    display_text = display_text[:500]
    raw_hashtags = item.get("hashtags")
    hashtags = [str(tag).strip().lstrip("#") for tag in raw_hashtags[:30] if str(tag).strip()] if isinstance(raw_hashtags, list) else []
    topic_text = " ".join(part for part in (display_text, " ".join(hashtags)) if part)
    return (display_text or None), topic_text


def _is_app_v2_record(item: dict):
    return isinstance(item.get("session"), str) and "watch_duration_sec" in item


def _clean_hashtags(raw: Any):
    if not isinstance(raw, list):
        return []
    tags, seen = [], set()
    for tag in raw:
        value = str(tag).strip().lstrip("#").lower()
        if value and value not in seen:
            seen.add(value)
            tags.append(value)
        if len(tags) >= 30:
            break
    return tags


def _clean_v2_caption(value: Any):
    """Caption text only: no hashtags, no stray punctuation tokens, no trailing ellipsis."""
    if not isinstance(value, str):
        return ""
    words = [w for w in value.split() if not w.startswith("#") and w not in {".", "•", "·", "|", "…"}]
    cleaned = " ".join(words).rstrip("… ").rstrip()
    while cleaned.endswith("..."):
        cleaned = cleaned[:-3].rstrip()
    if cleaned.casefold() in {"zobrazit víc", "more", "see more"}:
        return ""
    return cleaned[:500]


def _stable_key(*parts: Any):
    raw = "|".join(str(p).casefold().strip() for p in parts if p not in (None, ""))
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:20]


def validate_supported_instagram_payload(payload: Any):
    summary = summarize_instagram_payload(payload)
    if not summary["is_likely_instagram_export"]:
        return {
            "ok": False,
            "reason": "Soubor neodpovídá očekávanému formátu Instagram exportu.",
            "record_count": 0,
            "preview": [],
        }

    normalized = normalize_instagram_records(payload)
    if not normalized:
        return {
            "ok": False,
            "reason": "V exportu nebyly nalezeny žádné záznamy pro import.",
            "record_count": 0,
            "preview": summary["preview"],
        }

    allowed_media = {"image", "video", "carousel", "unknown"}
    usable_records = []
    for record in normalized:
        text = (record.get("text") or "").strip()
        media_type = (record.get("media_type") or "unknown").strip().lower()
        if not text and not record.get("is_app_record"):
            continue
        if media_type not in allowed_media:
            continue
        usable_records.append(record)

    if not usable_records:
        return {
            "ok": False,
            "reason": "Nalezené záznamy neobsahují dostatečně čitelný text pro analýzu témat.",
            "record_count": 0,
            "preview": summary["preview"],
        }

    preview_records = usable_records[:20]
    remaining = max(0, len(usable_records) - len(preview_records))

    return {
        "ok": True,
        "reason": "Export odpovídá podpořenému formátu.",
        "record_count": len(usable_records),
        "preview": [
            {
                "caption": (record["text"] or "(bez popisu)")[:140],
                "topics": infer_topics_from_text(record.get("topic_text") or record["text"]),
            }
            for record in preview_records
        ],
        "preview_remaining": remaining,
    }


def normalize_instagram_records(payload: Any):
    candidate_keys = ["posts", "media", "items", "content", "data", "post", "entries", "edges"]

    def collect_records(value: Any, seen=None):
        if seen is None:
            seen = set()

        collected = []

        if isinstance(value, list):
            for item in value:
                collected.extend(collect_records(item, seen))
            return collected

        if isinstance(value, dict):
            if _looks_like_instagram_record(value):
                signature = (
                    value.get("id") or value.get("shortcode") or value.get("pk") or value.get("text") or value.get("caption") or value.get("title") or str(value)[:80]
                )
                if signature not in seen:
                    seen.add(signature)
                    collected.append(value)
                return collected

            for key in candidate_keys:
                nested = value.get(key)
                if isinstance(nested, list):
                    for item in nested:
                        collected.extend(collect_records(item, seen))
                elif isinstance(nested, dict):
                    collected.extend(collect_records(nested, seen))

            for nested_key in ("node", "media", "data"):
                nested = value.get(nested_key)
                if isinstance(nested, dict):
                    collected.extend(collect_records(nested, seen))

            for nested_value in value.values():
                if isinstance(nested_value, list):
                    for item in nested_value:
                        collected.extend(collect_records(item, seen))
                elif isinstance(nested_value, dict):
                    collected.extend(collect_records(nested_value, seen))

            if "edges" in value and isinstance(value["edges"], list):
                for edge in value["edges"]:
                    collected.extend(collect_records(edge, seen))
            if "node" in value and isinstance(value["node"], dict):
                collected.extend(collect_records(value["node"], seen))
            return collected

        return collected

    def unwrap_item(item: Any):
        if not isinstance(item, dict):
            return item
        if isinstance(item.get("node"), dict):
            return item["node"]
        if isinstance(item.get("media"), dict):
            return item["media"]
        if isinstance(item.get("data"), dict):
            return item["data"]
        return item

    records = collect_records(payload)
    if not records:
        records = []

    normalized = []
    seen_mobile_posts = set()
    seen_sessions = set()
    for item in records:
        if not isinstance(item, dict):
            continue

        real_item = unwrap_item(item)
        if not isinstance(real_item, dict):
            continue

        is_v2 = _is_app_v2_record(real_item)
        is_mobile_scan_record = is_v2 or isinstance(real_item.get("reel_key"), str)
        extra = {}
        if is_v2:
            has_description = real_item.get("has_description", True) is not False
            text = _clean_v2_caption(real_item.get("caption")) if has_description else ""
            hashtags = _clean_hashtags(real_item.get("hashtags"))
            topic_text = " ".join(part for part in (text, " ".join(hashtags)) if part)
            session_id = real_item["session"]
            if session_id in seen_sessions:
                continue
            seen_sessions.add(session_id)
            watch = real_item.get("watch_duration_sec")
            visits = real_item.get("visits")
            extra = {
                "author": (str(real_item.get("author") or "").strip() or None),
                "watch_seconds": int(watch) if isinstance(watch, (int, float)) else 0,
                "visits": int(visits) if isinstance(visits, (int, float)) and visits >= 1 else 1,
                "audio": (str(real_item.get("audio") or "").strip()[:200] or None),
                "hashtags": hashtags,
                "has_description": bool(text),
                "last_seen_at": parse_instagram_timestamp(real_item.get("last_seen")),
                "screenshot": real_item.get("screenshot") or None,
                "is_app_record": True,
            }
        elif is_mobile_scan_record:
            text, topic_text = _extract_mobile_scan_text(real_item)
            if not text:
                continue
            mobile_signature = (str(real_item.get("author") or "").casefold(), " ".join(text.casefold().split()))
            if mobile_signature in seen_mobile_posts:
                continue
            seen_mobile_posts.add(mobile_signature)
        else:
            text = _extract_text_from_item(real_item) or _extract_text_from_item(item) or "Bez textového popisu"
            topic_text = text

        created_at = parse_instagram_timestamp(
            real_item.get("creation_timestamp")
            or real_item.get("timestamp")
            or real_item.get("taken_at_timestamp")
            or real_item.get("taken_at")
            or real_item.get("created_at")
            or real_item.get("date")
            or item.get("creation_timestamp")
            or item.get("timestamp")
            or item.get("taken_at_timestamp")
            or item.get("taken_at")
            or item.get("created_at")
            or item.get("date")
        )

        native_id = real_item.get("id") or real_item.get("shortcode") or real_item.get("pk") or item.get("id") or item.get("shortcode")
        author = extra.get("author") or str(real_item.get("author") or "").strip() or None
        if is_v2:
            external_id = real_item["session"]
            key = _stable_key("app", external_id)
        elif is_mobile_scan_record:
            external_id = None
            key = _stable_key("scan", author, text)
        elif native_id is not None:
            external_id = str(native_id)
            key = _stable_key("ig", native_id)
        else:
            external_id = None
            key = _stable_key("post", text, created_at.isoformat() if created_at else "")

        normalized.append({
            "key": key,
            "external_id": external_id,
            "text": text,
            "topic_text": topic_text,
            "media_type": "video" if is_mobile_scan_record else _extract_media_type(real_item),
            "source": "instagram_json",
            "timestamp": created_at.isoformat() if created_at else None,
            "created_at": created_at,
            "author": author,
            "watch_seconds": extra.get("watch_seconds", 0),
            "visits": extra.get("visits", 1),
            "audio": extra.get("audio"),
            "hashtags": extra.get("hashtags", []),
            "has_description": extra.get("has_description", True),
            "last_seen_at": extra.get("last_seen_at"),
            "screenshot": extra.get("screenshot"),
            "is_app_record": bool(extra.get("is_app_record")),
        })

    return normalized
