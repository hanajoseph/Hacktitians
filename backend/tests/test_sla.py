"""Tests for SLA deadline calculation, boundaries, IST formatting, and settings (TASK-10)."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import sessionmaker

from app.database import create_db_engine, get_db, init_db
from app.main import app
from app.models import Organization, Settings, Ticket
from app.services.sla import (
    apply_sla_escalation,
    calculate_sla_deadline,
    compute_sla_state,
    format_ist,
    load_settings_map,
)
from tests.auth_helper import authenticate_client


@pytest.fixture()
def client_and_session(tmp_path: Path):
    db_path = tmp_path / "test_sla.db"
    engine = create_db_engine(f"sqlite:///{db_path.as_posix()}")
    init_db(engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        authenticate_client(test_client)
        yield test_client, TestingSessionLocal
    app.dependency_overrides.clear()
    engine.dispose()


def test_sla_boundary_before_at_and_after_deadline(client_and_session) -> None:
    _, SessionFactory = client_and_session
    created = datetime(2026, 12, 12, 6, 0, 0, tzinfo=timezone.utc)
    with SessionFactory() as db:
        s_map = load_settings_map(db)
        deadline = calculate_sla_deadline(created, "bug_report", "critical", s_map)
        assert deadline == created + timedelta(hours=4)

        ticket = Ticket(
            ticket_number="MP-9001",
            customer_email="ops@example.com",
            subject="Production outage",
            normalized_subject="production outage",
            category="bug_report",
            urgency="critical",
            sentiment="negative",
            status="new",
            created_at=created,
            updated_at=created,
            sla_deadline=deadline,
        )

        # 90m before deadline (warning_minutes=60) -> on_track
        before_warn = compute_sla_state(ticket, s_map, now=deadline - timedelta(minutes=90))
        assert before_warn.sla_status == "on_track"
        assert before_warn.remaining_seconds == 5400

        # 30m before deadline -> approaching
        inside_warn = compute_sla_state(ticket, s_map, now=deadline - timedelta(minutes=30))
        assert inside_warn.sla_status == "approaching"

        # 1s before deadline -> approaching
        just_before = compute_sla_state(ticket, s_map, now=deadline - timedelta(seconds=1))
        assert just_before.sla_status == "approaching"

        # Exactly at deadline -> overdue
        at_dl = compute_sla_state(ticket, s_map, now=deadline)
        assert at_dl.sla_status == "overdue"
        assert at_dl.remaining_seconds == 0

        # After deadline -> overdue with negative remaining seconds
        after_dl = compute_sla_state(ticket, s_map, now=deadline + timedelta(minutes=15))
        assert after_dl.sla_status == "overdue"
        assert after_dl.remaining_seconds == -900
        assert "Overdue" in after_dl.remaining_text


def test_resolved_ticket_stops_sla_and_ist_display(client_and_session) -> None:
    _, SessionFactory = client_and_session
    created = datetime(2026, 12, 12, 4, 30, 0, tzinfo=timezone.utc)  # 10:00 IST
    with SessionFactory() as db:
        s_map = load_settings_map(db)
        deadline = calculate_sla_deadline(created, "refund_request", "medium", s_map)
        assert format_ist(created).endswith("+05:30")
        assert format_ist(created).startswith("2026-12-12T10:00:00")

        ticket = Ticket(
            ticket_number="MP-9002",
            customer_email="buyer@example.com",
            subject="Refund check",
            normalized_subject="refund check",
            category="refund_request",
            urgency="medium",
            sentiment="neutral",
            status="resolved",
            created_at=created,
            updated_at=created,
            sla_deadline=deadline,
            resolved_at=created + timedelta(hours=2),
        )
        # Even days after the original deadline, resolved tickets stay stopped
        state = compute_sla_state(ticket, s_map, now=deadline + timedelta(hours=48))
        assert state.sla_status == "resolved"
        assert state.remaining_seconds == 0
        assert state.remaining_text == "Resolved"


def test_sla_escalation_upgrades_overdue_ticket(client_and_session) -> None:
    _, SessionFactory = client_and_session
    created = datetime(2026, 12, 10, 0, 0, 0, tzinfo=timezone.utc)
    with SessionFactory() as db:
        s_map = load_settings_map(db)
        deadline = calculate_sla_deadline(created, "general_inquiry", "low", s_map)
        ticket = Ticket(
            ticket_number="MP-9003",
            customer_email="wait@example.com",
            subject="Plan question",
            normalized_subject="plan question",
            category="general_inquiry",
            urgency="low",
            sentiment="neutral",
            status="new",
            created_at=created,
            updated_at=created,
            sla_deadline=deadline,
        )
        db.add(ticket)
        db.commit()
        db.refresh(ticket)

        state = apply_sla_escalation(db, ticket, s_map, now=deadline + timedelta(hours=1))
        assert state.sla_status == "overdue"
        assert ticket.urgency in ("high", "critical")


def test_spam_has_no_active_sla_and_settings_api_persists(client_and_session) -> None:
    client, _ = client_and_session

    spam_res = client.post(
        "/api/emails/ingest",
        json={
            "sender_email": "promo@spammer.xyz",
            "subject": "Congratulations! Claim your prize now",
            "body": "Limited time offer at http://bit.ly/claim-prize",
        },
    )
    assert spam_res.status_code == 201
    spam_ticket = spam_res.json()["ticket"]
    assert spam_ticket["category"] == "spam"
    assert spam_ticket["sla_deadline"] is None
    assert spam_ticket["sla_status"] == "no_sla"

    get_res = client.get("/api/settings")
    assert get_res.status_code == 200
    items = get_res.json()
    assert len(items) == 6

    # Update refund_request SLA to 12 hours and verify it persists & applies
    updated_items = []
    for item in items:
        if item["category"] == "refund_request":
            item["sla_hours"] = 12
            item["warning_minutes"] = 60
        updated_items.append(
            {
                "category": item["category"],
                "sla_hours": item["sla_hours"],
                "warning_minutes": item["warning_minutes"],
                "thread_similarity_threshold": 0.5,
                "auto_escalate": item["auto_escalate"],
            }
        )
    put_res = client.put("/api/settings", json={"items": updated_items})
    assert put_res.status_code == 200
    refund_setting = next(x for x in put_res.json() if x["category"] == "refund_request")
    assert refund_setting["sla_hours"] == 12

    refund_res = client.post(
        "/api/emails/ingest",
        json={
            "sender_email": "dana@example.com",
            "subject": "Refund for order ORD-33221",
            "body": "Please refund order ORD-33221.",
            "received_at": "2026-12-12T10:00:00+05:30",
        },
    )
    assert refund_res.status_code == 201
    t = refund_res.json()["ticket"]
    assert t["sla_deadline_ist"].startswith("2026-12-12T22:00:00+05:30")


def test_list_tickets_get_does_not_mutate_db_rows(client_and_session) -> None:
    client, SessionFactory = client_and_session
    created = datetime(2026, 12, 10, 0, 0, 0, tzinfo=timezone.utc)
    with SessionFactory() as db:
        default_org = db.query(Organization).order_by(Organization.id.asc()).first()
        s_map = load_settings_map(db)
        deadline = calculate_sla_deadline(created, "general_inquiry", "low", s_map)
        db.add(
            Ticket(
                organization_id=default_org.id,
                ticket_number="MP-9010",
                customer_email="readonly@example.com",
                subject="Old inquiry",
                normalized_subject="old inquiry",
                category="general_inquiry",
                urgency="low",
                sentiment="neutral",
                status="new",
                created_at=created,
                updated_at=created,
                sla_deadline=deadline,
            )
        )
        db.commit()

    res = client.get("/api/tickets")
    assert res.status_code == 200
    rows = res.json()
    assert len(rows) == 1
    assert rows[0]["sla_status"] == "overdue"
    # GET must remain read-only: urgency stays 'low' without creating sla_escalated rows
    assert rows[0]["urgency"] == "low"

