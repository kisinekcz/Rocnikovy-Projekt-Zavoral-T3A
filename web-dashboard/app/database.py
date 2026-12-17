import os
from datetime import datetime
from pathlib import Path

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker

BASE_DIR = Path(__file__).resolve().parent.parent

# Same file as before when started from the project folder; override with MINDSCOPE_DATABASE_URL (used by tests).
DATABASE_URL = os.environ.get("MINDSCOPE_DATABASE_URL", f"sqlite:///{(BASE_DIR / 'mindscope.db').as_posix()}")

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def now_local() -> datetime:
    """Naive local time. Exports carry the phone's local time, so everything is compared in local time."""
    return datetime.now()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# Columns added after the first release. Existing databases are upgraded in place (no data is lost).
_ADDED_COLUMNS = {
    "imports": {
        "record_count": "INTEGER NOT NULL DEFAULT 0",
    },
    "posts": {
        "author": "VARCHAR(120)",
        "watch_seconds": "INTEGER NOT NULL DEFAULT 0",
        "visits": "INTEGER NOT NULL DEFAULT 1",
        "audio": "VARCHAR(200)",
        "hashtags": "TEXT",
        "has_description": "BOOLEAN NOT NULL DEFAULT 1",
        "last_seen_at": "DATETIME",
        "screenshot": "VARCHAR(120)",
        "key": "VARCHAR(40)",
    },
    "post_categories": {
        "origin": "VARCHAR(20) NOT NULL DEFAULT 'rules'",
    },
}


def init_db() -> None:
    from . import models  # noqa: F401  (register tables)

    Base.metadata.create_all(bind=engine)
    with engine.begin() as connection:
        inspector = inspect(connection)
        for table, columns in _ADDED_COLUMNS.items():
            existing = {column["name"] for column in inspector.get_columns(table)}
            for name, ddl in columns.items():
                if name not in existing:
                    connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))
