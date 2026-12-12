"""Tests for ticket workflow transitions, editing, resolve, and reopen (TASK-11)."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import sessionmaker

from app.database import create_db_engine, get_db, init_db
from app.main import app
from tests.auth_helper import authenticate_client


@pytest.fixture()
def client(tmp_path: Path):
    db_path = tmp_path / "test_workflow.db"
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


def _create_sample_ticket(client: TestClient) -> int:
    res = client.post(
        "/api/emails/ingest",
        json={
            "sender_name": "Kiran",
            "sender_email": "kiran@example.com",
            "subject": "App login failure",
            "body": "Cannot log in to account ACC-4455.",
        },
    )
    assert res.status_code == 201
    return res.json()["ticket"]["id"]


def test_status_transitions_and_invalid_values_rejected(client: TestClient) -> None:
    ticket_id = _create_sample_ticket(client)

    for next_status in ("draft_ready", "ticket_created"):
        r = client.patch(f"/api/tickets/{ticket_id}/status", json={"status": next_status})
        assert r.status_code == 200
        assert r.json()["status"] == next_status

    bad = client.patch(f"/api/tickets/{ticket_id}/status", json={"status": "archived_invalid"})
    assert bad.status_code == 422

    missing = client.patch("/api/tickets/99999/status", json={"status": "resolved"})
    assert missing.status_code == 404


def test_edit_ticket_fields_persists_and_logs_activity(client: TestClient) -> None:
    ticket_id = _create_sample_ticket(client)

    patch_res = client.patch(
        f"/api/tickets/{ticket_id}",
        json={
            "summary": "Customer unable to sign into ACC-4455",
            "reply_draft": "Thanks for reaching out. Could you share any error code shown?",
            "internal_notes": "Escalated to auth team.",
            "order_id": "ORD-9911",
        },
    )
    assert patch_res.status_code == 200
    body = patch_res.json()
    assert body["summary"] == "Customer unable to sign into ACC-4455"
    assert "error code" in body["reply_draft"]
    assert body["internal_notes"] == "Escalated to auth team."
    assert body["order_id"] == "ORD-9911"
    assert any(a["activity_type"] == "ticket_updated" for a in body["activities"])

    invalid_patch = client.patch(f"/api/tickets/{ticket_id}", json={"urgency": "super_mega"})
    assert invalid_patch.status_code == 422


def test_resolve_stops_sla_and_reopen_restores_active_sla(client: TestClient) -> None:
    ticket_id = _create_sample_ticket(client)

    # Cannot reopen before resolving
    bad_reopen = client.post(f"/api/tickets/{ticket_id}/reopen", json={"status": "new"})
    assert bad_reopen.status_code == 400

    resolve_res = client.post(
        f"/api/tickets/{ticket_id}/resolve",
        json={"internal_notes": "Fixed SSO cache issue."},
    )
    assert resolve_res.status_code == 200
    resolved = resolve_res.json()
    assert resolved["status"] == "resolved"
    assert resolved["resolved_at"] is not None
    assert resolved["sla_status"] == "resolved"
    assert resolved["sla_remaining_seconds"] == 0
    assert resolved["internal_notes"] == "Fixed SSO cache issue."
    assert any(a["activity_type"] == "ticket_resolved" for a in resolved["activities"])

    reopen_res = client.post(
        f"/api/tickets/{ticket_id}/reopen",
        json={"status": "ticket_created"},
    )
    assert reopen_res.status_code == 200
    reopened = reopen_res.json()
    assert reopened["status"] == "ticket_created"
    assert reopened["resolved_at"] is None
    assert reopened["sla_status"] != "resolved"
    assert reopened["sla_remaining_seconds"] > 0
    assert any(a["activity_type"] == "ticket_reopened" for a in reopened["activities"])
