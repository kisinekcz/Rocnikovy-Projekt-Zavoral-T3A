import json
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import and_, exists, func
from sqlalchemy.orm import Session

from . import models
from .analytics import UNASSIGNED, build_attention_analytics
from .database import get_db, init_db, now_local
from .importer import (  # noqa: F401  (re-exported: tests and other modules import these from app.main)
    normalize_instagram_records,
    summarize_instagram_payload,
    validate_supported_instagram_payload,
)
from .insights import build_recent_window_summary, build_topic_insights, build_topic_shift_summary  # noqa: F401
from .topics import (  # noqa: F401
    TOPIC_DESCRIPTIONS,
    TOPIC_RULES,
    filter_posts_for_dashboard,
    infer_topic_from_text,
    infer_topics_from_text,
)

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"
IMPORT_CAP = 5000       # per file; the newest records are kept if a file is bigger
IN_CHUNK = 500          # SQLite limits the number of parameters in an IN (...) clause

init_db()

app = FastAPI(title="MindScope API", version="0.2.0")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
def home():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
def health():
    return {"status": "ok", "app": "MindScope", "version": app.version}


def get_or_create_demo_user(db: Session, user_id: int):
    user = db.query(models.User).filter(models.User.id == user_id).first()
    if user is None and user_id == 1:
        user = models.User(id=1, display_name="Demo user")
        db.add(user)
        db.commit()
        db.refresh(user)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return user


def _chunks(values, size=IN_CHUNK):
    values = list(values)
    for i in range(0, len(values), size):
        yield values[i:i + size]


def _category(db: Session, cache: dict, name: str):
    category = cache.get(name)
    if category is None:
        category = db.query(models.Category).filter_by(name=name).first()
        if category is None:
            category = models.Category(name=name, description=TOPIC_DESCRIPTIONS.get(name, f"Auto-detected topic: {name}"))
            db.add(category)
            db.flush()
        cache[name] = category
    return category


async def _read_json_upload(file: UploadFile, consent: bool):
    if not consent:
        raise HTTPException(status_code=403, detail="Souhlas s importem vlastních dat je povinný.")
    if file.filename is None or not file.filename.lower().endswith(".json"):
        raise HTTPException(status_code=400, detail="Soubor musí být ve formátu JSON.")
    try:
        raw = await file.read()
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=400, detail="Soubor není validní JSON export.") from exc
    validation = validate_supported_instagram_payload(payload)
    if not validation["ok"]:
        raise HTTPException(status_code=400, detail=validation["reason"])
    return payload, validation


@app.post("/api/import/instagram/preview")
async def preview_instagram_export(
    file: UploadFile = File(...),
    consent: bool = Form(False),
    user_id: int = Form(1),
    db: Session = Depends(get_db),
):
    get_or_create_demo_user(db, user_id)
    _, validation = await _read_json_upload(file, consent)
    return {
        "ok": True,
        "filename": file.filename,
        "record_count": validation["record_count"],
        "preview": validation["preview"],
        "reason": validation["reason"],
    }


@app.post("/api/import/instagram")
async def upload_instagram_export(
    file: UploadFile = File(...),
    consent: bool = Form(False),
    user_id: int = Form(1),
    db: Session = Depends(get_db),
):
    """Merge an export into the history. Records seen before are updated, new ones are added; nothing is wiped."""
    get_or_create_demo_user(db, user_id)
    payload, validation = await _read_json_upload(file, consent)

    normalized = normalize_instagram_records(payload)
    if not normalized:
        raise HTTPException(status_code=400, detail="V exportu nebyly nalezeny žádné záznamy pro import.")

    # Newest first, so a cap drops the oldest records, not the latest.
    normalized.sort(key=lambda r: r["created_at"] or datetime.min, reverse=True)
    truncated = len(normalized) > IMPORT_CAP
    normalized = normalized[:IMPORT_CAP]

    # Rows from the old wipe-and-replace importer have no key and cannot be matched; replace them once.
    legacy_ids = [r.id for r in db.query(models.Post.id).filter(
        models.Post.user_id == user_id, models.Post.source == "instagram_json", models.Post.key.is_(None))]
    for chunk in _chunks(legacy_ids):
        db.query(models.Interaction).filter(models.Interaction.post_id.in_(chunk)).delete(synchronize_session=False)
        db.query(models.PostCategory).filter(models.PostCategory.post_id.in_(chunk)).delete(synchronize_session=False)
        db.query(models.Post).filter(models.Post.id.in_(chunk)).delete(synchronize_session=False)

    existing = {}
    for chunk in _chunks(r["key"] for r in normalized):
        for post in db.query(models.Post).filter(models.Post.user_id == user_id, models.Post.key.in_(chunk)):
            existing[post.key] = post

    created = updated = 0
    category_cache: dict = {}
    for record in normalized:
        fields = dict(
            external_id=record["external_id"],
            text=record["text"] or None,
            media_type=record["media_type"],
            source=record["source"],
            created_at=record["created_at"],
            author=record["author"],
            watch_seconds=record["watch_seconds"],
            visits=record["visits"],
            audio=record["audio"],
            hashtags=json.dumps(record["hashtags"], ensure_ascii=False),
            has_description=record["has_description"],
            last_seen_at=record["last_seen_at"],
            screenshot=record["screenshot"],
        )
        post = existing.get(record["key"])
        if post is None:
            post = models.Post(user_id=user_id, key=record["key"], **fields)
            db.add(post)
            db.flush()
            existing[record["key"]] = post
            created += 1
            db.add(models.Interaction(post_id=post.id, interaction_type="imported",
                                      occurred_at=record["created_at"] or now_local()))
        else:
            for name, value in fields.items():
                setattr(post, name, value)
            updated += 1

        # Topics from rules. Labels set by a person or by the AI pass are never overwritten.
        protected = db.query(models.PostCategory.id).filter(
            models.PostCategory.post_id == post.id, models.PostCategory.origin != "rules").first()
        if protected is None:
            db.query(models.PostCategory).filter(models.PostCategory.post_id == post.id).delete(synchronize_session=False)
            for name in infer_topics_from_text(record.get("topic_text") or record["text"]):
                db.add(models.PostCategory(post_id=post.id, category_id=_category(db, category_cache, name).id,
                                           confidence=70, origin="rules"))

    db.add(models.DataImport(user_id=user_id, source="instagram_json", filename=file.filename,
                             status="completed", record_count=len(normalized)))
    db.commit()

    return {
        "message": "Soubor byl úspěšně zpracován.",
        "filename": file.filename,
        "record_count": len(normalized),
        "created": created,
        "updated": updated,
        "truncated": truncated,
        "preview": validation["preview"],
        "user_id": user_id,
        "consent": consent,
    }


@app.delete("/api/imports")
def delete_imported_data(user_id: int = 1, db: Session = Depends(get_db)):
    get_or_create_demo_user(db, user_id)

    post_ids = [row.id for row in db.query(models.Post.id).filter(models.Post.user_id == user_id)]
    for chunk in _chunks(post_ids):
        db.query(models.Interaction).filter(models.Interaction.post_id.in_(chunk)).delete(synchronize_session=False)
        db.query(models.PostCategory).filter(models.PostCategory.post_id.in_(chunk)).delete(synchronize_session=False)
        db.query(models.Post).filter(models.Post.id.in_(chunk)).delete(synchronize_session=False)

    deleted_imports = db.query(models.DataImport).filter(models.DataImport.user_id == user_id).delete(synchronize_session=False)
    db.commit()
    return {"message": "Importovaná data byla vymazána.", "deleted_posts": len(post_ids),
            "deleted_imports": deleted_imports, "user_id": user_id}


@app.post("/api/demo-data")
def load_demo_data(user_id: int = 1, db: Session = Depends(get_db)):
    user = get_or_create_demo_user(db, user_id)

    existing = db.query(models.Post).filter(models.Post.user_id == user.id).count()
    if existing:
        return {"message": "Demo data already exists", "posts": existing}

    examples = [
        ("A beginner guide to astronomy and the planets", "video", "Science", 1),
        ("Why communication matters in friendships", "video", "Relationships", 4),
        ("How Python works behind the scenes", "carousel", "Technology", 8),
        ("A funny sketch about school life", "video", "Humor", 12),
        ("Understanding habits and motivation", "carousel", "Psychology", 18),
        ("A short introduction to space exploration", "video", "Science", 25),
        ("Simple ways to organize your study time", "image", "Lifestyle", 31),
    ]

    cache: dict = {}
    now = now_local()
    for index, (text, media_type, category_name, days_ago) in enumerate(examples, start=1):
        post = models.Post(user_id=user.id, external_id=f"demo-{index:03d}", key=f"demo-{index:03d}", text=text,
                           media_type=media_type, source="demo", created_at=now - timedelta(days=days_ago))
        db.add(post)
        db.flush()
        db.add(models.PostCategory(post_id=post.id, category_id=_category(db, cache, category_name).id,
                                   confidence=85, origin="manual"))
        db.add(models.Interaction(post_id=post.id, interaction_type="view", occurred_at=post.created_at))

    db.add(models.DataImport(user_id=user.id, source="demo", filename="built-in-demo-data",
                             status="completed", record_count=len(examples)))
    db.commit()
    return {"message": "Demo data loaded", "posts": len(examples)}


def _import_dict(row: models.DataImport):
    return {
        "id": row.id,
        "source": row.source,
        "filename": row.filename,
        "status": row.status,
        "imported_at": row.imported_at.isoformat() if row.imported_at else None,
        "record_count": row.record_count,
    }


@app.get("/api/summary")
def summary(user_id: int = 1, db: Session = Depends(get_db)):
    get_or_create_demo_user(db, user_id)

    total_posts = db.query(models.Post).filter(models.Post.user_id == user_id).count()
    count = func.count(models.PostCategory.id)

    def topic_counts(*extra):
        return (
            db.query(models.Category.name, count)
            .join(models.PostCategory, models.PostCategory.category_id == models.Category.id)
            .join(models.Post, models.Post.id == models.PostCategory.post_id)
            .filter(models.Post.user_id == user_id, *extra)
            .group_by(models.Category.name)
            .order_by(count.desc(), models.Category.name.asc())
            .all()
        )

    rows = topic_counts()
    recent_rows = topic_counts(models.Post.created_at >= now_local() - timedelta(days=30))
    unassigned = db.query(models.Post).filter(
        models.Post.user_id == user_id,
        ~exists().where(models.PostCategory.post_id == models.Post.id),
    ).count()

    activity = (
        db.query(models.Post.created_at, models.Post.media_type)
        .filter(models.Post.user_id == user_id)
        .order_by(models.Post.created_at.desc())
        .limit(10)
        .all()
    )
    latest_import = (
        db.query(models.DataImport).filter(models.DataImport.user_id == user_id)
        .order_by(models.DataImport.imported_at.desc(), models.DataImport.id.desc()).first()
    )

    shift = build_topic_shift_summary(rows, recent_rows)
    return {
        "total_posts": total_posts,
        "unassigned_posts": unassigned,
        "topics": [{"name": n, "count": c} for n, c in rows],
        "recent_topics": [{"name": n, "count": c} for n, c in recent_rows],
        "recent_window": build_recent_window_summary(recent_rows, rows),
        "topic_shift": [{"name": t, "delta": d, "recent_count": rc, "overall_count": oc} for t, d, rc, oc in shift],
        "recent_activity": [{"date": d.isoformat() if d else None, "media_type": m} for d, m in activity],
        "insights": build_topic_insights(rows, recent_rows),
        "last_import": _import_dict(latest_import) if latest_import else None,
    }


def _post_dicts(db: Session, rows):
    """Posts as dicts with their categories, fetched in one extra query instead of one per post."""
    ids = [r.id for r in rows]
    cats: dict[int, list[str]] = {i: [] for i in ids}
    for chunk in _chunks(ids):
        for post_id, name in (
            db.query(models.PostCategory.post_id, models.Category.name)
            .join(models.Category, models.Category.id == models.PostCategory.category_id)
            .filter(models.PostCategory.post_id.in_(chunk))
            .order_by(models.Category.name.asc())
        ):
            cats[post_id].append(name)
    out = []
    for r in rows:
        try:
            hashtags = json.loads(r.hashtags) if r.hashtags else []
        except ValueError:
            hashtags = []
        out.append({
            "id": r.id,
            "text": r.text,
            "media_type": r.media_type,
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "source": r.source,
            "categories": cats[r.id],
            "author": r.author,
            "watch_seconds": r.watch_seconds,
            "visits": r.visits,
            "audio": r.audio,
            "hashtags": hashtags,
            "has_description": r.has_description,
        })
    return out


@app.get("/api/posts")
def posts(
    user_id: int = 1,
    topic: str | None = None,
    media_type: str | None = None,
    author: str | None = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    get_or_create_demo_user(db, user_id)
    query = db.query(models.Post).filter(models.Post.user_id == user_id)

    if media_type:
        query = query.filter(func.lower(models.Post.media_type) == media_type.strip().lower())
    if author:
        query = query.filter(func.lower(models.Post.author) == author.strip().lower())
    if topic:
        value = topic.strip()
        if value == UNASSIGNED:
            query = query.filter(~exists().where(models.PostCategory.post_id == models.Post.id))
        else:
            query = query.filter(exists().where(and_(
                models.PostCategory.post_id == models.Post.id,
                models.PostCategory.category_id == models.Category.id,
                func.lower(models.Category.name) == value.lower(),
            )))

    rows = query.order_by(models.Post.created_at.desc(), models.Post.id.desc()).offset(offset).limit(limit).all()
    return _post_dicts(db, rows)


@app.get("/api/topics")
def topics(user_id: int = 1, db: Session = Depends(get_db)):
    """Every known topic with its description and how many posts carry it (the filter list in the UI)."""
    get_or_create_demo_user(db, user_id)
    counts = dict(
        db.query(models.Category.name, func.count(models.PostCategory.id))
        .join(models.PostCategory, models.PostCategory.category_id == models.Category.id)
        .join(models.Post, models.Post.id == models.PostCategory.post_id)
        .filter(models.Post.user_id == user_id)
        .group_by(models.Category.name)
        .all()
    )
    names = list(TOPIC_DESCRIPTIONS) + [n for n in counts if n not in TOPIC_DESCRIPTIONS]
    return [{"name": n, "description": TOPIC_DESCRIPTIONS.get(n, ""), "count": counts.get(n, 0)} for n in names]


@app.get("/api/analytics")
def analytics(user_id: int = 1, days: int | None = Query(None, ge=1, le=3650), db: Session = Depends(get_db)):
    get_or_create_demo_user(db, user_id)
    query = db.query(models.Post).filter(models.Post.user_id == user_id)
    if days:
        query = query.filter(models.Post.created_at >= now_local() - timedelta(days=days))
    return build_attention_analytics(_post_dicts(db, query.all()))


@app.get("/api/imports")
def imports(user_id: int = 1, db: Session = Depends(get_db)):
    get_or_create_demo_user(db, user_id)
    rows = (
        db.query(models.DataImport).filter(models.DataImport.user_id == user_id)
        .order_by(models.DataImport.imported_at.desc(), models.DataImport.id.desc()).all()
    )
    return [_import_dict(r) for r in rows]
