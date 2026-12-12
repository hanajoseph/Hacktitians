"""API tests for pasted email ingestion and validation (TASK-04)."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import sessionmaker

from app.database import create_db_engine, get_db, init_db
from app.main import app
from tests.auth_helper import authenticate_client


@pytest.fixture()
def client(tmp_path: Path):
    db_path = tmp_path / "test_ingest.db"
    engine = create_db_engine(f"sqlite:///{db_path.as_posix()}")
    init_db(engine)
    TestingSessionLocal = sessionmaker(
        autocommit=False, autoflush=False, bind=engine, future=True
    )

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


def test_ingest_valid_email_preserves_content(client: TestClient) -> None:
    payload = {
        "message_id": "<msg-101@example.com>",
        "sender_name": "Priya Nair",
        "sender_email": "priya.nair@example.com",
        "subject": "App crashes after checkout",
        "body": "  Exact original spacing\nLine 2 for ORD-55123.  ",
        "received_at": "2026-12-12T10:15:00+05:30",
    }
    res = client.post("/api/emails/ingest", json=payload)
    assert res.status_code == 201
    data = res.json()
    assert data["outcome"] == "ticket_created"
    assert data["is_duplicate"] is False
    assert data["email"]["sender_email"] == "priya.nair@example.com"
    assert data["email"]["sender_name"] == "Priya Nair"
    assert data["email"]["subject"] == "App crashes after checkout"
    assert data["email"]["body"] == payload["body"]

    list_res = client.get("/api/emails")
    assert list_res.status_code == 200
    assert len(list_res.json()) == 1

    get_res = client.get(f"/api/emails/{data['email']['id']}")
    assert get_res.status_code == 200
    assert get_res.json()["message_id"] == "<msg-101@example.com>"


def test_ingest_rejects_invalid_email_and_blank_fields(client: TestClient) -> None:
    bad_email = client.post(
        "/api/emails/ingest",
        json={
            "sender_email": "not-an-email",
            "subject": "Hello",
            "body": "Need help",
        },
    )
    assert bad_email.status_code == 422

    blank_body = client.post(
        "/api/emails/ingest",
        json={
            "sender_email": "user@example.com",
            "subject": "   ",
            "body": "   ",
        },
    )
    assert blank_body.status_code == 422


def test_ingest_suppresses_duplicate_email(client: TestClient) -> None:
    payload = {
        "sender_name": "Karan",
        "sender_email": "karan@example.com",
        "subject": "Refund not received",
        "body": "Please check refund for ORD-99001.",
    }
    first = client.post("/api/emails/ingest", json=payload)
    assert first.status_code == 201

    second = client.post("/api/emails/ingest", json=payload)
    assert second.status_code == 200
    second_data = second.json()
    assert second_data["outcome"] == "duplicate"
    assert second_data["is_duplicate"] is True
    assert second_data["email"]["id"] == first.json()["email"]["id"]

    # Only one email record exists in the database
    assert len(client.get("/api/emails").json()) == 1


def test_get_missing_email_returns_404(client: TestClient) -> None:
    res = client.get("/api/emails/9999")
    assert res.status_code == 404
