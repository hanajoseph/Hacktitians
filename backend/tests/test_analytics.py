"""Tests for live backend analytics endpoints (TASK-16)."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import sessionmaker

from app.database import create_db_engine, get_db, init_db
from app.main import app
from tests.auth_helper import authenticate_client


@pytest.fixture()
def client(tmp_path: Path):
    db_path = tmp_path / "test_analytics.db"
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
        yield test_client
    app.dependency_overrides.clear()
    engine.dispose()


def test_empty_analytics_returns_zero_metrics(client: TestClient) -> None:
    ov = client.get("/api/analytics/overview").json()
    assert ov["total_emails"] == 0
    assert ov["open_tickets"] == 0
    assert ov["resolved_tickets"] == 0
    assert ov["avg_resolution_hours"] is None
    assert ov["sla_compliance_percent"] is None
    assert ov["daily_volume"] == []

    cats = client.get("/api/analytics/categories").json()
    assert len(cats) == 4
    assert all(c["email_count"] == 0 for c in cats)


def test_analytics_updates_dynamically_on_ingest_duplicate_followup_and_resolve(
    client: TestClient,
) -> None:
    # 1. Critical bug
    r1 = client.post(
        "/api/emails/ingest",
        json={
            "sender_email": "ops@acme.com",
            "subject": "Production down 500 error",
            "body": "System completely unavailable right now.",
        },
    )
    bug_ticket_id = r1.json()["ticket"]["id"]

    # 2. Refund + duplicate + follow-up
    refund_msg = {
        "sender_email": "buyer@acme.com",
        "subject": "Refund for order ORD-7001",
        "body": "Please process a refund for order ORD-7001.",
    }
    client.post("/api/emails/ingest", json=refund_msg)
    client.post("/api/emails/ingest", json=refund_msg)  # duplicate
    client.post(
        "/api/emails/ingest",
        json={
            "sender_email": "buyer@acme.com",
            "subject": "Re: Refund for order ORD-7001",
            "body": "Following up on my refund for ORD-7001.",
        },
    )

    ov1 = client.get("/api/analytics/overview").json()
    assert ov1["total_emails"] == 3
    assert ov1["unread_emails"] == 3
    assert "important_emails" in ov1
    assert "critical_emails" in ov1
    assert "spam_emails" in ov1
    assert "needs_review_emails" in ov1
    assert ov1["total_tickets"] == 2
    assert ov1["open_tickets"] == 2
    assert ov1["resolved_tickets"] == 0
    assert ov1["critical_tickets"] == 1
    assert "high_priority_tickets" in ov1
    assert "active_incidents" in ov1
    assert ov1["duplicates_prevented"] == 1
    assert ov1["merged_followups"] == 1
    assert sum(item["count"] for item in ov1["sentiment_distribution"]) == 3

    # Resolve bug ticket -> metrics must update immediately
    client.post(f"/api/tickets/{bug_ticket_id}/resolve", json={})
    ov2 = client.get("/api/analytics/overview").json()
    assert ov2["open_tickets"] == 1
    assert ov2["resolved_tickets"] == 1
    assert ov2["critical_tickets"] == 0
    assert ov2["avg_resolution_hours"] is not None

    urg = client.get("/api/analytics/urgency").json()
    assert sum(u["ticket_count"] for u in urg) == 2

    sla = client.get("/api/analytics/sla").json()
    assert sla["total_tickets"] == 2
    resolved_bucket = next(d for d in sla["distribution"] if d["sla_status"] == "resolved")
    assert resolved_bucket["count"] == 1
