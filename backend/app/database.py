"""Database configuration, session management, migration-safe init, and demo seeding."""

from collections.abc import Generator
from datetime import datetime, timezone
import os
from pathlib import Path

from sqlalchemy import create_engine, event, inspect, text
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

DEMO_USERS_SPEC = [
    ("Admin User", "admin@mailpilot.demo", "Admin@123", "administrator"),
    ("Ops Manager", "manager@mailpilot.demo", "Manager@123", "manager"),
    ("Support Agent", "agent@mailpilot.demo", "Agent@123", "support_agent"),
]


def _ensure_sqlite_columns(target_engine: Engine) -> None:
    """Safely add new 2.0 columns to pre-existing SQLite databases without losing data."""
    if not str(target_engine.url).startswith("sqlite"):
        return

    inspector = inspect(target_engine)
    table_columns = {
        "organizations": {
            "owner_user_id": "INTEGER",
            "is_personal": "BOOLEAN NOT NULL DEFAULT 0",
            "custom_config": "JSON",
        },
        "users": {
            "industry": "VARCHAR(64) NOT NULL DEFAULT 'ecommerce'",
            "preferences": "JSON",
        },
        "tickets": {
            "user_id": "INTEGER REFERENCES users(id) ON DELETE CASCADE",
            "organization_id": "INTEGER REFERENCES organizations(id) ON DELETE CASCADE",
            "assigned_to_id": "INTEGER REFERENCES users(id) ON DELETE SET NULL",
            "incident_id": "INTEGER REFERENCES incidents(id) ON DELETE SET NULL",
            "urgency_score": "FLOAT NOT NULL DEFAULT 0.0",
            "urgency_factors": "JSON",
            "manual_priority_override": "BOOLEAN NOT NULL DEFAULT 0",
            "manual_category_override": "BOOLEAN NOT NULL DEFAULT 0",
            "is_escalated": "BOOLEAN NOT NULL DEFAULT 0",
            "escalated_at": "DATETIME",
        },
        "emails": {
            "user_id": "INTEGER REFERENCES users(id) ON DELETE CASCADE",
            "organization_id": "INTEGER REFERENCES organizations(id) ON DELETE CASCADE",
            "gmail_message_id": "VARCHAR(255)",
            "gmail_thread_id": "VARCHAR(255)",
            "recipient_email": "VARCHAR(255)",
            "cleaned_body": "TEXT",
            "html_body_safe": "TEXT",
            "headers_json": "JSON",
            "email_category": "VARCHAR(64)",
            "flags": "JSON",
            "needs_review": "BOOLEAN NOT NULL DEFAULT 0",
            "is_read": "BOOLEAN NOT NULL DEFAULT 0",
            "is_opened": "BOOLEAN NOT NULL DEFAULT 0",
            "opened_at": "DATETIME",
            "manual_category_override": "BOOLEAN NOT NULL DEFAULT 0",
            "manual_priority_override": "BOOLEAN NOT NULL DEFAULT 0",
            "manual_flag_override": "BOOLEAN NOT NULL DEFAULT 0",
            "source": "VARCHAR(32) NOT NULL DEFAULT 'manual'",
        },
        "settings": {
            "user_id": "INTEGER REFERENCES users(id) ON DELETE SET NULL",
            "organization_id": "INTEGER REFERENCES organizations(id) ON DELETE CASCADE",
        },
        "activities": {
            "user_id": "INTEGER REFERENCES users(id) ON DELETE SET NULL",
            "organization_id": "INTEGER REFERENCES organizations(id) ON DELETE CASCADE",
        },
    }

    with target_engine.begin() as conn:
        existing_tables = set(inspector.get_table_names())
        for table, cols in table_columns.items():
            if table not in existing_tables:
                continue
            existing_cols = {c["name"] for c in inspector.get_columns(table)}
            for col_name, col_def in cols.items():
                if col_name not in existing_cols:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_def}"))

        if "settings" in existing_tables:
            # Check if legacy settings table still has a single-column UNIQUE on category
            indexes = inspector.get_unique_constraints("settings")
            has_legacy_single_unique = any(
                uc.get("column_names") == ["category"] for uc in indexes
            )
            if not has_legacy_single_unique:
                # Also inspect SQLite autoindex pragmas for inline unique=True
                idx_rows = conn.execute(text("PRAGMA index_list('settings')")).fetchall()
                for idx_row in idx_rows:
                    idx_name = idx_row[1]
                    is_unique = bool(idx_row[2])
                    if not is_unique:
                        continue
                    cols_in_idx = [
                        r[2]
                        for r in conn.execute(text(f"PRAGMA index_info('{idx_name}')")).fetchall()
                    ]
                    if cols_in_idx == ["category"]:
                        has_legacy_single_unique = True
                        break

            if has_legacy_single_unique:
                conn.execute(text("PRAGMA foreign_keys=OFF"))
                conn.execute(
                    text(
                        """
                        CREATE TABLE settings_new (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                            organization_id INTEGER REFERENCES organizations(id) ON DELETE CASCADE,
                            category VARCHAR(64) NOT NULL,
                            sla_hours INTEGER NOT NULL DEFAULT 24,
                            warning_minutes INTEGER NOT NULL DEFAULT 120,
                            thread_similarity_threshold FLOAT NOT NULL DEFAULT 0.45,
                            auto_escalate BOOLEAN NOT NULL DEFAULT 1,
                            CONSTRAINT uq_settings_org_category UNIQUE (organization_id, category)
                        )
                        """
                    )
                )
                conn.execute(
                    text(
                        """
                        INSERT INTO settings_new (
                            id, user_id, organization_id, category, sla_hours,
                            warning_minutes, thread_similarity_threshold, auto_escalate
                        )
                        SELECT
                            id, user_id, organization_id, category, sla_hours,
                            warning_minutes, thread_similarity_threshold, auto_escalate
                        FROM settings
                        """
                    )
                )
                conn.execute(text("DROP TABLE settings"))
                conn.execute(text("ALTER TABLE settings_new RENAME TO settings"))
                conn.execute(
                    text("CREATE INDEX IF NOT EXISTS ix_settings_organization_id ON settings (organization_id)")
                )
                conn.execute(
                    text("CREATE INDEX IF NOT EXISTS ix_settings_category ON settings (category)")
                )
                conn.execute(text("PRAGMA foreign_keys=ON"))

        if "emails" in existing_tables:
            conn.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS uq_emails_user_gmail_msgid "
                    "ON emails (user_id, gmail_message_id)"
                )
            )


def seed_default_organization_and_users(db: Session) -> int:
    """Ensure a demo organization and documented demo users exist."""
    from app.models import Activity, Email, Organization, Settings, Ticket, User
    from app.services.auth import hash_password

    org = db.query(Organization).order_by(Organization.id.asc()).first()
    if org is None:
        org = Organization(
            name="MailPilot Demo Ops",
            industry="ecommerce",
            org_type="Support Operations",
            timezone="Asia/Kolkata",
            size="10-50",
        )
        db.add(org)
        db.flush()

    existing_emails = {u[0].lower() for u in db.query(User.email).all()}
    for full_name, email, raw_pw, role in DEMO_USERS_SPEC:
        if email.lower() not in existing_emails:
            db.add(
                User(
                    organization_id=org.id,
                    full_name=full_name,
                    email=email,
                    password_hash=hash_password(raw_pw),
                    role=role,
                    is_active=True,
                )
            )

    # Backfill legacy MVP 1.0 records with NULL organization_id
    for model in (Ticket, Email, Settings, Activity):
        db.query(model).filter(model.organization_id.is_(None)).update(
            {"organization_id": org.id}, synchronize_session=False
        )

    db.commit()
    return org.id


def seed_default_settings(
    db: Session,
    organization_id: int | None = None,
    industry: str = "ecommerce",
) -> None:
    """Insert missing SLA/threading settings rows for an org without overwriting edits."""
    from app.models import Settings
    from app.services.industry_profiles import get_sla_defaults_for_industry

    query = db.query(Settings.category)
    if organization_id is not None:
        query = query.filter(Settings.organization_id == organization_id)
    existing_categories = {row[0] for row in query.all()}
    defaults = get_sla_defaults_for_industry(industry)
    added = False
    for item in defaults:
        if item["category"] not in existing_categories:
            db.add(Settings(**item, organization_id=organization_id))
            added = True
    if added:
        db.commit()


def init_db(target_engine: Engine | None = None) -> None:
    """Create database tables, migrate missing SQLite columns, and seed defaults."""
    import app.models  # noqa: F401 — ensure models are registered on Base.metadata

    bound_engine = target_engine or engine
    Base.metadata.create_all(bind=bound_engine)
    _ensure_sqlite_columns(bound_engine)
    session_factory = sessionmaker(
        autocommit=False, autoflush=False, bind=bound_engine, future=True
    )
    with session_factory() as db:
        default_org_id = seed_default_organization_and_users(db)
        seed_default_settings(db, organization_id=default_org_id)


def get_db() -> Generator[Session, None, None]:
    """Yield a request-scoped SQLAlchemy session and close it afterward."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
