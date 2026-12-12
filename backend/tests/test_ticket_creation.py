"""Tests for ticket creation and duplicate suppression (TASK-08)."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import sessionmaker

from app.database import create_db_engine, get_db, init_db
from app.main import app
from tests.auth_helper import authenticate_client


@pytest.fixture()
def client(tmp_path: Path):
    db_path = tmp_path / "test_tickets_create.db"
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


def test_valid_email_creates_ticket_and_activity(client: TestClient) -> None:
    res = client.post(
        "/api/emails/ingest",
        json={
            "message_id": "<ticket-1@example.com>",
            "sender_name": "Arjun",
            "sender_email": "arjun@example.com",
            "subject": "App crashing during checkout",
            "body": "Seeing a 500 error on order ORD-88123.",
        },
    )
    assert res.status_code == 201
    data = res.json()
    assert data["outcome"] == "ticket_created"
    assert data["is_duplicate"] is False
    assert data["ticket"]["ticket_number"] == "MP-1001"
    assert data["ticket"]["status"] == "new"
    assert data["ticket"]["followup_count"] == 0
    assert data["email"]["ticket_id"] == data["ticket"]["id"]

    detail = client.get(f"/api/tickets/{data['ticket']['id']}")
    assert detail.status_code == 200
    body = detail.json()
    assert len(body["emails"]) == 1
    assert len(body["activities"]) == 1
    assert body["activities"][0]["activity_type"] == "ticket_created"


def test_duplicate_import_does_not_create_ticket_or_increment_followup(client: TestClient) -> None:
    payload = {
        "message_id": "<dup-100@example.com>",
        "sender_name": "Divya",
        "sender_email": "divya@example.com",
        "subject": "Refund not received for ORD-77001",
        "body": "Please check my refund for ORD-77001.",
    }
    first = client.post("/api/emails/ingest", json=payload)
    assert first.status_code == 201
    ticket_id = first.json()["ticket"]["id"]

    # Exact duplicate import (even without repeating message_id)
    second = client.post(
        "/api/emails/ingest",
        json={
            "sender_name": "Divya",
            "sender_email": "divya@example.com",
            "subject": "Re: Refund not received for ORD-77001",
            "body": "Please check my refund for ORD-77001.",
        },
    )
    assert second.status_code == 200
    sec_data = second.json()
    assert sec_data["outcome"] == "duplicate"
    assert sec_data["is_duplicate"] is True
    assert sec_data["ticket"]["id"] == ticket_id
    assert sec_data["ticket"]["followup_count"] == 0

    assert len(client.get("/api/tickets").json()) == 1
    assert len(client.get("/api/emails").json()) == 1

    detail = client.get(f"/api/tickets/{ticket_id}").json()
    assert len(detail["emails"]) == 1
    assert any(a["activity_type"] == "duplicate_prevented" for a in detail["activities"])


def test_distinct_emails_create_separate_tickets(client: TestClient) -> None:
    r1 = client.post(
        "/api/emails/ingest",
        json={
            "sender_email": "one@example.com",
            "subject": "Login failure",
            "body": "Cannot log in since morning.",
        },
    )
    r2 = client.post(
        "/api/emails/ingest",
        json={
            "sender_email": "two@example.com",
            "subject": "Login failure",
            "body": "Cannot log in from mobile app.",
        },
    )
    assert r1.status_code == 201
    assert r2.status_code == 201
    assert r1.json()["ticket"]["ticket_number"] == "MP-1001"
    assert r2.json()["ticket"]["ticket_number"] == "MP-1002"
    assert len(client.get("/api/tickets").json()) == 2
