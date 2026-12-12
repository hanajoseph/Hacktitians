"""Database configuration, session management, and initialization for MailPilot."""

from collections.abc import Generator
from datetime import datetime, timezone
import os
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BACKEND_DIR / "mailpilot.db"


def get_database_url() -> str:
    """Return configured SQLAlchemy database URL or default local SQLite path."""
    return os.getenv("DATABASE_URL", f"sqlite:///{DEFAULT_DB_PATH.as_posix()}")


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


@event.listens_for(Engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
    """Ensure SQLite enforces foreign key constraints on every connection."""
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
    finally:
        cursor.close()


def create_db_engine(database_url: str | None = None) -> Engine:
    """Create a SQLAlchemy engine configured for SQLite when applicable."""
    url = database_url or get_database_url()
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    return create_engine(url, connect_args=connect_args, future=True)


engine = create_db_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)


def utc_now() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


DEFAULT_SLA_SETTINGS = [
    {
        "category": "bug_report_critical",
        "sla_hours": 4,
        "warning_minutes": 60,
        "thread_similarity_threshold": 0.45,
        "auto_escalate": True,
    },
    {
        "category": "bug_report_high",
        "sla_hours": 8,
        "warning_minutes": 90,
        "thread_similarity_threshold": 0.45,
        "auto_escalate": True,
    },
    {
        "category": "bug_report",
        "sla_hours": 24,
        "warning_minutes": 180,
        "thread_similarity_threshold": 0.45,
        "auto_escalate": True,
    },
    {
        "category": "refund_request",
        "sla_hours": 24,
        "warning_minutes": 180,
        "thread_similarity_threshold": 0.45,
        "auto_escalate": True,
    },
    {
        "category": "general_inquiry",
        "sla_hours": 48,
        "warning_minutes": 240,
        "thread_similarity_threshold": 0.45,
        "auto_escalate": True,
    },
    {
        "category": "spam",
        "sla_hours": 0,
        "warning_minutes": 0,
        "thread_similarity_threshold": 0.45,
        "auto_escalate": False,
    },
]


def seed_default_settings(db: Session) -> None:
    """Insert missing default SLA/threading settings rows without overwriting edits."""
    from app.models import Settings

    existing_categories = {
        row[0] for row in db.query(Settings.category).all()
    }
    added = False
    for item in DEFAULT_SLA_SETTINGS:
        if item["category"] not in existing_categories:
            db.add(Settings(**item))
            added = True
    if added:
        db.commit()


def init_db(target_engine: Engine | None = None) -> None:
    """Create database tables if missing and seed default configuration."""
    import app.models  # noqa: F401 — ensure models are registered on Base.metadata

    bound_engine = target_engine or engine
    Base.metadata.create_all(bind=bound_engine)
    session_factory = sessionmaker(
        autocommit=False, autoflush=False, bind=bound_engine, future=True
    )
    with session_factory() as db:
        seed_default_settings(db)


def get_db() -> Generator[Session, None, None]:
    """Yield a request-scoped SQLAlchemy session and close it afterward."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
