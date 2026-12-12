"""Stage 6 tests: selective ticket creation, quote/signature duplicate cleaning, TF-IDF Rule A/B/C threading, and required 4-email scenario."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import sessionmaker

from app.database import create_db_engine, get_db, init_db
from app.main import app
from app.services.duplicate import clean_email_body, compute_body_hash


@pytest.fixture()
def stage6_client(tmp_path: Path):
    db_path = tmp_path / "test_stage6.db"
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
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
    engine.dispose()


def _register(client: TestClient, email: str) -> dict[str, str]:
    res = client.post(
        "/api/auth/register",
        json={
            "full_name": "Stage Six User",
            "email": email,
            "password": "Password@123",
            "industry": "ecommerce",
        },
    )
    assert res.status_code == 201
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_required_four_email_threading_scenario(stage6_client: TestClient) -> None:
    """Section 21 required scenario: 4 emails from same sender -> exactly 2 tickets with intact SLA clock."""
    headers = _register(stage6_client, "judge@stage6.io")

    # Email 1: "Order #123 arrived damaged."
    e1 = stage6_client.post(
        "/api/emails/ingest",
        headers=headers,
        json={
            "sender_name": "Kiran Rao",
            "sender_email": "kiran@customer.com",
            "subject": "Order #123 arrived damaged.",
            "body": "My package for Order #123 arrived damaged with a cracked screen.",
            "received_at": "2026-12-12T10:00:00+05:30",
        },
    )
    assert e1.status_code == 201
    d1 = e1.json()
    assert d1["outcome"] == "ticket_created"
    ticket1_id = d1["ticket"]["id"]
    original_created_at = d1["ticket"]["created_at"]
    original_deadline = d1["ticket"]["sla_deadline"]

    # Email 2: "Any update??" (follow-up without order ID)
    e2 = stage6_client.post(
        "/api/emails/ingest",
        headers=headers,
        json={
            "sender_name": "Kiran Rao",
            "sender_email": "kiran@customer.com",
            "subject": "Checking in",
            "body": "Any update??",
            "received_at": "2026-12-12T11:00:00+05:30",
        },
    )
    assert e2.status_code == 201
    d2 = e2.json()
    assert d2["outcome"] == "followup_merged"
    assert d2["ticket"]["id"] == ticket1_id
    assert d2["ticket"]["followup_count"] == 1

    # Email 3: "I want my money back." (escalating demand without order ID)
    e3 = stage6_client.post(
        "/api/emails/ingest",
        headers=headers,
        json={
            "sender_name": "Kiran Rao",
            "sender_email": "kiran@customer.com",
            "subject": "Refund demand",
            "body": "I want my money back.",
            "received_at": "2026-12-12T12:00:00+05:30",
        },
    )
    assert e3.status_code == 201
    d3 = e3.json()
    assert d3["outcome"] == "followup_merged"
    assert d3["ticket"]["id"] == ticket1_id
    assert d3["ticket"]["followup_count"] == 2
    assert d3["ticket"]["urgency"] in ("high", "critical")
    # Original SLA clock start timestamp must NEVER be reset by follow-ups
    assert d3["ticket"]["created_at"] == original_created_at
    assert d3["ticket"]["sla_deadline"] <= original_deadline

    # Email 4: New issue from SAME sender about order #456 -> separate ticket (Rule C)
    e4 = stage6_client.post(
        "/api/emails/ingest",
        headers=headers,
        json={
            "sender_name": "Kiran Rao",
            "sender_email": "kiran@customer.com",
            "subject": "Issue with order #456",
            "body": "My second shipment for order #456 also arrived damaged.",
            "received_at": "2026-12-12T13:00:00+05:30",
        },
    )
    assert e4.status_code == 201
    d4 = e4.json()
    assert d4["outcome"] == "ticket_created"
    assert d4["ticket"]["id"] != ticket1_id

    tickets = stage6_client.get("/api/tickets", headers=headers).json()
    assert len(tickets) == 2

    t1_detail = stage6_client.get(f"/api/tickets/{ticket1_id}", headers=headers).json()
    assert len(t1_detail["emails"]) == 3


def test_quote_and_signature_cleaning_dedup_vs_genuine_followup(stage6_client: TestClient) -> None:
    raw_1 = "Please check refund for ORD-777.\n\nBest regards,\nAditi"
    raw_2 = "Please check refund for ORD-777.\n\n--\nSent from my iPhone"
    assert clean_email_body(raw_1) == "Please check refund for ORD-777."
    assert compute_body_hash(raw_1) == compute_body_hash(raw_2)

    headers = _register(stage6_client, "dedup6@stage6.io")
    r1 = stage6_client.post(
        "/api/emails/ingest",
        headers=headers,
        json={
            "sender_email": "aditi@buyer.in",
            "subject": "Refund ORD-777",
            "body": raw_1,
        },
    )
    assert r1.status_code == 201

    # Different signature but identical cleaned message -> suppressed as duplicate
    r2 = stage6_client.post(
        "/api/emails/ingest",
        headers=headers,
        json={
            "sender_email": "aditi@buyer.in",
            "subject": "Re: Refund ORD-777",
            "body": raw_2,
        },
    )
    assert r2.status_code == 200
    assert r2.json()["outcome"] == "duplicate"

    # Quoted reply WITH genuine new message above quote -> kept & merged as follow-up
    r3 = stage6_client.post(
        "/api/emails/ingest",
        headers=headers,
        json={
            "sender_email": "aditi@buyer.in",
            "subject": "Re: Refund ORD-777",
            "body": "Any update on ORD-777?? Still waiting.\n\nOn Fri, Dec 12 Aditi wrote:\n> Please check refund for ORD-777.",
        },
    )
    assert r3.status_code == 201
    assert r3.json()["outcome"] == "followup_merged"
    assert r3.json()["ticket"]["followup_count"] == 1


def test_selective_ticket_creation_skips_promotional_personal_notifications_and_allows_manual_promote(
    stage6_client: TestClient,
) -> None:
    headers = _register(stage6_client, "inbox6@stage6.io")

    non_support = [
        {
            "sender_email": "offers@shopbrand.com",
            "subject": "Flash Sale - 40% off new collection",
            "body": "Use promo code SPRING40 at checkout! Unsubscribe from newsletter anytime.",
        },
        {
            "sender_email": "sister@gmail.com",
            "subject": "Dinner this weekend",
            "body": "Hey! Let's catch up with family and grab coffee tomorrow.",
        },
        {
            "sender_email": "noreply@system-alerts.io",
            "subject": "Automated notification: weekly summary",
            "body": "Automated system notification: your weekly summary backup completed.",
        },
    ]

    stored_ids = []
    for item in non_support:
        res = stage6_client.post("/api/emails/ingest", headers=headers, json=item)
        assert res.status_code == 201
        data = res.json()
        assert data["outcome"] == "email_only"
        assert data["ticket"] is None
        assert data["email"]["ticket_id"] is None
        stored_ids.append(data["email"]["id"])

    # Zero support tickets auto-created, yet all 3 emails exist in Smart Inbox
    assert stage6_client.get("/api/tickets", headers=headers).json() == []
    assert len(stage6_client.get("/api/emails", headers=headers).json()) == 3

    # Manual promotion creates ticket cleanly on demand
    promo_res = stage6_client.post(f"/api/emails/{stored_ids[0]}/create-ticket", headers=headers)
    assert promo_res.status_code == 200
    assert promo_res.json()["outcome"] == "ticket_created"
    assert len(stage6_client.get("/api/tickets", headers=headers).json()) == 1
