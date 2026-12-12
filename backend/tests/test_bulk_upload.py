"""Tests for CSV/JSON bulk upload, synthetic dataset scenarios, and demo reset (TASK-13 & TASK-18)."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import sessionmaker

from app.database import create_db_engine, get_db, init_db
from app.main import app
from tests.auth_helper import authenticate_client


@pytest.fixture()
def client(tmp_path: Path):
    db_path = tmp_path / "test_bulk.db"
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


def test_csv_upload_with_partial_failures_and_duplicates(client: TestClient) -> None:
    csv_content = (
        "sender_name,sender_email,subject,body\n"
        "Asha,asha@example.com,Refund for ORD-1001,Please check refund for ORD-1001.\n"
        "Bad Row,not-an-email,Broken row,Invalid sender should fail.\n"
        "Asha,asha@example.com,Refund for ORD-1001,Please check refund for ORD-1001.\n"
        "Asha,asha@example.com,Re: Refund for ORD-1001,Following up on ORD-1001 still waiting.\n"
    )
    res = client.post(
        "/api/emails/upload",
        files={"file": ("batch.csv", csv_content.encode("utf-8"), "text/csv")},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["total_rows"] == 4
    assert data["created_count"] == 1
    assert data["failed_count"] == 1
    assert data["duplicate_count"] == 1
    assert data["followup_count"] == 1
    assert data["failures"][0]["row_index"] == 2
    assert len(client.get("/api/tickets").json()) == 1
    assert len(client.get("/api/emails").json()) == 2


def test_json_upload_and_rejects_unsupported_file(client: TestClient) -> None:
    bad = client.post(
        "/api/emails/upload",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert bad.status_code == 400

    json_payload = (
        '[{"sender_email": "dev@acme.com", "subject": "500 error", '
        '"body": "Application crashing on login."}]'
    )
    ok = client.post(
        "/api/emails/upload",
        files={"file": ("emails.json", json_payload.encode("utf-8"), "application/json")},
    )
    assert ok.status_code == 200
    assert ok.json()["created_count"] == 1


def test_load_samples_covers_scenarios_and_is_repeatable(client: TestClient) -> None:
    first = client.post("/api/emails/load-samples")
    assert first.status_code == 200
    d1 = first.json()
    assert d1["total_rows"] >= 20
    assert d1["created_count"] >= 15
    assert d1["followup_count"] >= 3
    assert d1["duplicate_count"] >= 1
    assert d1["failed_count"] == 0

    tickets = client.get("/api/tickets").json()
    sla_states = {t["sla_status"] for t in tickets}
    assert {"overdue", "approaching", "resolved", "no_sla"}.issubset(sla_states)

    # Cross-customer similar subject stays separated (Rohan vs Priya for ORD-45012)
    ord_45012_tickets = [t for t in tickets if t["order_id"] == "ORD-45012"]
    assert len(ord_45012_tickets) == 2

    emails_after_first = len(client.get("/api/emails").json())
    tickets_after_first = len(tickets)

    # Clicking Load Sample Inbox a second time suppresses all records as duplicates
    second = client.post("/api/emails/load-samples")
    assert second.status_code == 200
    d2 = second.json()
    assert d2["created_count"] == 0
    assert d2["followup_count"] == 0
    assert d2["duplicate_count"] == d2["total_rows"]
    assert len(client.get("/api/emails").json()) == emails_after_first
    assert len(client.get("/api/tickets").json()) == tickets_after_first


def test_demo_reset_requires_confirmation_and_preserves_settings(client: TestClient) -> None:
    client.post("/api/emails/load-samples")
    assert len(client.get("/api/tickets").json()) > 0

    unconfirmed = client.post("/api/emails/reset-demo", json={"confirm": False})
    assert unconfirmed.status_code == 400
    assert len(client.get("/api/tickets").json()) > 0

    confirmed = client.post("/api/emails/reset-demo", json={"confirm": True})
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "reset"
    assert len(client.get("/api/tickets").json()) == 0
    assert len(client.get("/api/emails").json()) == 0
    # Settings rows are preserved intact
    assert len(client.get("/api/settings").json()) == 6
