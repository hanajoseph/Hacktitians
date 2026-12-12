"""Tests for context-aware email threading (TASK-09)."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import sessionmaker

from app.database import create_db_engine, get_db, init_db
from app.main import app
from app.models import Settings
from tests.auth_helper import authenticate_client


@pytest.fixture()
def client_and_session(tmp_path: Path):
    db_path = tmp_path / "test_threading.db"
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


def test_same_customer_reply_merges_and_escalates(client_and_session) -> None:
    client, _ = client_and_session
    r1 = client.post(
        "/api/emails/ingest",
        json={
            "sender_name": "Anita",
            "sender_email": "customer@example.com",
            "subject": "Refund not received",
            "body": "I requested a refund for order ORD-12345.",
            "received_at": "2026-12-12T09:00:00+05:30",
        },
    )
    assert r1.status_code == 201
    ticket_id = r1.json()["ticket"]["id"]

    r2 = client.post(
        "/api/emails/ingest",
        json={
            "sender_name": "Anita",
            "sender_email": "customer@example.com",
            "subject": "Re: Refund not received",
            "body": "I am following up. My refund has still not arrived.",
            "received_at": "2026-12-12T11:30:00+05:30",
        },
    )
    assert r2.status_code == 201
    data2 = r2.json()
    assert data2["outcome"] == "followup_merged"
    assert data2["ticket"]["id"] == ticket_id
    assert data2["ticket"]["followup_count"] == 1
    assert data2["ticket"]["urgency"] in ("high", "critical")
    assert "threading" in data2["email"]["reasoning_tags"]

    assert len(client.get("/api/tickets").json()) == 1
    detail = client.get(f"/api/tickets/{ticket_id}").json()
    assert len(detail["emails"]) == 2
    assert any(a["activity_type"] == "followup_merged" for a in detail["activities"])


def test_unseen_paraphrased_followup_without_re_prefix_merges(client_and_session) -> None:
    client, _ = client_and_session
    r1 = client.post(
        "/api/emails/ingest",
        json={
            "sender_email": "dev@studio.io",
            "subject": "CSV export crashes in dashboard",
            "body": "Exporting CSV on account ACC-7701 throws a 500 error.",
        },
    )
    ticket_id = r1.json()["ticket"]["id"]

    r2 = client.post(
        "/api/emails/ingest",
        json={
            "sender_email": "dev@studio.io",
            "subject": "Update on export problem",
            "body": "Any news on ACC-7701? CSV export still throws an error today.",
        },
    )
    assert r2.json()["outcome"] == "followup_merged"
    assert r2.json()["ticket"]["id"] == ticket_id
    assert r2.json()["ticket"]["followup_count"] == 1


def test_different_customers_similar_subject_never_merge(client_and_session) -> None:
    client, _ = client_and_session
    r1 = client.post(
        "/api/emails/ingest",
        json={
            "sender_email": "alice@example.com",
            "subject": "Refund not received",
            "body": "I requested a refund for order ORD-12345.",
        },
    )
    r2 = client.post(
        "/api/emails/ingest",
        json={
            "sender_email": "bob@example.com",
            "subject": "Re: Refund not received",
            "body": "I am following up. My refund for ORD-12345 has still not arrived.",
        },
    )
    assert r1.json()["ticket"]["id"] != r2.json()["ticket"]["id"]
    assert r2.json()["outcome"] == "ticket_created"
    assert len(client.get("/api/tickets").json()) == 2


def test_conflicting_order_ids_or_unrelated_topic_do_not_merge(client_and_session) -> None:
    client, _ = client_and_session
    r1 = client.post(
        "/api/emails/ingest",
        json={
            "sender_email": "same@example.com",
            "subject": "Refund for order ORD-11111",
            "body": "Please refund order ORD-11111.",
        },
    )
    # Different order ID from same customer -> must stay separate
    r2 = client.post(
        "/api/emails/ingest",
        json={
            "sender_email": "same@example.com",
            "subject": "Refund for order ORD-22222",
            "body": "Please refund order ORD-22222.",
        },
    )
    # Completely different topic from same customer -> must stay separate
    r3 = client.post(
        "/api/emails/ingest",
        json={
            "sender_email": "same@example.com",
            "subject": "How to add team members?",
            "body": "Could you share documentation on inviting seats?",
        },
    )
    ids = {r1.json()["ticket"]["id"], r2.json()["ticket"]["id"], r3.json()["ticket"]["id"]}
    assert len(ids) == 3


def test_exact_duplicate_is_not_treated_as_followup(client_and_session) -> None:
    client, _ = client_and_session
    payload = {
        "sender_email": "repeat@example.com",
        "subject": "Login broken",
        "body": "Unable to sign in since morning.",
    }
    first = client.post("/api/emails/ingest", json=payload)
    second = client.post("/api/emails/ingest", json=payload)
    assert second.json()["outcome"] == "duplicate"
    assert second.json()["ticket"]["id"] == first.json()["ticket"]["id"]
    assert second.json()["ticket"]["followup_count"] == 0


def test_configurable_threshold_controls_uncertain_merges(client_and_session) -> None:
    client, SessionFactory = client_and_session
    with SessionFactory() as db:
        for row in db.query(Settings).all():
            row.thread_similarity_threshold = 0.99
        db.commit()

    r1 = client.post(
        "/api/emails/ingest",
        json={
            "sender_email": "strict@example.com",
            "subject": "Billing question",
            "body": "Could you explain our monthly invoice?",
        },
    )
    r2 = client.post(
        "/api/emails/ingest",
        json={
            "sender_email": "strict@example.com",
            "subject": "Invoice follow up",
            "body": "Checking again about our billing cycle.",
        },
    )
    assert r2.json()["outcome"] == "ticket_created"
    assert r1.json()["ticket"]["id"] != r2.json()["ticket"]["id"]
