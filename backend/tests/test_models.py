"""Tests for SQLAlchemy models, constraints, and SQLite persistence (TASK-03)."""

from pathlib import Path

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.database import create_db_engine, init_db, utc_now
from app.models import Activity, Email, Settings, Ticket


def make_session_factory(db_path: Path):
    engine = create_db_engine(f"sqlite:///{db_path.as_posix()}")
    init_db(engine)
    return engine, sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)


def test_init_db_creates_tables_and_default_settings(tmp_path: Path) -> None:
    db_path = tmp_path / "mailpilot_init.db"
    engine, SessionFactory = make_session_factory(db_path)
    try:
        with SessionFactory() as db:
            rows = db.query(Settings).all()
            categories = {row.category for row in rows}
            assert {
                "bug_report_critical",
                "bug_report_high",
                "bug_report",
                "refund_request",
                "general_inquiry",
                "spam",
            }.issubset(categories)

            # Calling init_db again must not duplicate settings rows
            init_db(engine)
            assert db.query(Settings).count() == len(rows)
    finally:
        engine.dispose()


def test_ticket_email_activity_crud_and_restart_persistence(tmp_path: Path) -> None:
    db_path = tmp_path / "mailpilot_persist.db"
    engine_1, Session_1 = make_session_factory(db_path)

    with Session_1() as db:
        ticket = Ticket(
            ticket_number="MP-1001",
            customer_email="customer@example.com",
            customer_name="Asha Rao",
            subject="Refund not received",
            normalized_subject="refund not received",
            category="refund_request",
            urgency="high",
            sentiment="negative",
            summary="Refund pending for order ORD-12345",
            requested_action="Confirm refund status",
            order_id="ORD-12345",
            status="new",
        )
        db.add(ticket)
        db.flush()

        email = Email(
            message_id="<msg-1@example.com>",
            sender_name="Asha Rao",
            sender_email="customer@example.com",
            subject="Refund not received",
            body="I requested a refund for order ORD-12345.",
            body_hash="hash-1",
            dedup_key="dedup-1",
            received_at=utc_now(),
            category="refund_request",
            confidence=92.0,
            urgency="high",
            sentiment="negative",
            extracted_data={"order_id": "ORD-12345"},
            reasoning_tags={"category": ["refund"]},
            ticket_id=ticket.id,
        )
        activity = Activity(
            ticket_id=ticket.id,
            activity_type="ticket_created",
            description="Created ticket MP-1001",
        )
        db.add_all([email, activity])
        db.commit()

    # Dispose first engine to simulate backend shutdown/restart
    engine_1.dispose()

    engine_2, Session_2 = make_session_factory(db_path)
    try:
        with Session_2() as db:
            persisted = db.query(Ticket).filter_by(ticket_number="MP-1001").one()
            assert persisted.customer_email == "customer@example.com"
            assert persisted.order_id == "ORD-12345"
            assert len(persisted.emails) == 1
            assert len(persisted.activities) == 1

            persisted.status = "draft_ready"
            db.commit()
            assert db.query(Ticket).filter_by(ticket_number="MP-1001").one().status == "draft_ready"
    finally:
        engine_2.dispose()


def test_uniqueness_and_foreign_key_constraints(tmp_path: Path) -> None:
    db_path = tmp_path / "mailpilot_constraints.db"
    engine, SessionFactory = make_session_factory(db_path)
    try:
        with SessionFactory() as db:
            ticket = Ticket(
                ticket_number="MP-2001",
                customer_email="user@example.com",
                subject="App crash",
                normalized_subject="app crash",
                category="bug_report",
                urgency="critical",
                sentiment="negative",
            )
            db.add(ticket)
            db.commit()

            e1 = Email(
                message_id="<dup-id@example.com>",
                sender_email="user@example.com",
                subject="App crash",
                body="Crashes on login",
                body_hash="h1",
                dedup_key="dk-1",
                category="bug_report",
                confidence=90.0,
                urgency="critical",
                sentiment="negative",
                ticket_id=ticket.id,
            )
            db.add(e1)
            db.commit()

            # Duplicate dedup_key must raise IntegrityError
            e_dup = Email(
                message_id="<other-id@example.com>",
                sender_email="user@example.com",
                subject="App crash",
                body="Crashes on login",
                body_hash="h1",
                dedup_key="dk-1",
                category="bug_report",
                confidence=90.0,
                urgency="critical",
                sentiment="negative",
                ticket_id=ticket.id,
            )
            db.add(e_dup)
            with pytest.raises(IntegrityError):
                db.commit()
            db.rollback()

            # Invalid ticket_id FK must raise IntegrityError (PRAGMA foreign_keys=ON)
            e_bad_fk = Email(
                message_id=None,
                sender_email="user@example.com",
                subject="Orphan",
                body="Bad FK",
                body_hash="h2",
                dedup_key="dk-2",
                category="bug_report",
                confidence=50.0,
                urgency="low",
                sentiment="neutral",
                ticket_id=999999,
            )
            db.add(e_bad_fk)
            with pytest.raises(IntegrityError):
                db.commit()
            db.rollback()
    finally:
        engine.dispose()
