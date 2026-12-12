"""Complete end-to-end journey test for MailPilot (TASK-19)."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import sessionmaker

from app.database import create_db_engine, get_db, init_db
from app.main import app
from tests.auth_helper import authenticate_client


@pytest.fixture()
def client(tmp_path: Path):
    db_path = tmp_path / "test_e2e.db"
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


def test_full_mailpilot_end_to_end_journey(client: TestClient) -> None:
    # 1. Health check
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    # 2. Ingest initial refund email
    initial_payload = {
        "message_id": "<e2e-1@example.com>",
        "sender_name": "Tara Singh",
        "sender_email": "tara@example.com",
        "subject": "Refund not received for order ORD-80808",
        "body": "I requested a refund for ORD-80808 on account ACC-90909. Phone: +91 98111 22334.",
        "received_at": "2026-12-12T10:00:00+05:30",
    }
    r1 = client.post("/api/emails/ingest", json=initial_payload)
    assert r1.status_code == 201
    t1 = r1.json()["ticket"]
    assert t1["ticket_number"] == "MP-1001"
    assert t1["category"] == "refund_request"
    assert t1["order_id"] == "ORD-80808"
    assert t1["account_id"] == "ACC-90909"
    assert t1["phone"] == "+91 98111 22334"
    assert t1["sla_deadline_ist"].endswith("+05:30")

    # 3. Exact duplicate import is blocked cleanly
    dup = client.post("/api/emails/ingest", json=initial_payload)
    assert dup.status_code == 200
    assert dup.json()["outcome"] == "duplicate"
    assert dup.json()["ticket"]["followup_count"] == 0

    # 4. Same-customer follow-up merges into MP-1001
    followup = client.post(
        "/api/emails/ingest",
        json={
            "message_id": "<e2e-2@example.com>",
            "sender_name": "Tara Singh",
            "sender_email": "tara@example.com",
            "subject": "Re: Refund not received for order ORD-80808",
            "body": "Following up — still waiting on my refund for ORD-80808.",
            "received_at": "2026-12-12T12:00:00+05:30",
        },
    )
    assert followup.status_code == 201
    assert followup.json()["outcome"] == "followup_merged"
    assert followup.json()["ticket"]["id"] == t1["id"]
    assert followup.json()["ticket"]["followup_count"] == 1

    # 5. Different customer with identical subject stays a separate ticket
    other_customer = client.post(
        "/api/emails/ingest",
        json={
            "sender_name": "Other User",
            "sender_email": "other@example.com",
            "subject": "Refund not received for order ORD-80808",
            "body": "I requested a refund for ORD-80808.",
        },
    )
    assert other_customer.status_code == 201
    assert other_customer.json()["ticket"]["id"] != t1["id"]

    # 6. Generate, edit, move status, resolve, reopen, and re-resolve MP-1001
    gen = client.post(f"/api/tickets/{t1['id']}/generate-reply")
    assert gen.status_code == 200
    assert gen.json()["status"] == "draft_ready"
    assert "ORD-80808" in gen.json()["reply_draft"]

    edited = client.patch(
        f"/api/tickets/{t1['id']}",
        json={
            "reply_draft": "Hi Tara Singh, we are verifying ORD-80808 and will update you.",
            "internal_notes": "Checked payment gateway logs.",
        },
    )
    assert edited.status_code == 200
    assert "verifying ORD-80808" in edited.json()["reply_draft"]

    moved = client.patch(f"/api/tickets/{t1['id']}/status", json={"status": "ticket_created"})
    assert moved.status_code == 200
    assert moved.json()["status"] == "ticket_created"

    resolved = client.post(f"/api/tickets/{t1['id']}/resolve", json={})
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "resolved"
    assert resolved.json()["sla_status"] == "resolved"
    assert resolved.json()["sla_remaining_seconds"] == 0

    reopened = client.post(f"/api/tickets/{t1['id']}/reopen", json={"status": "ticket_created"})
    assert reopened.status_code == 200
    assert reopened.json()["status"] == "ticket_created"
    assert reopened.json()["sla_status"] != "resolved"

    client.post(f"/api/tickets/{t1['id']}/resolve", json={})

    # 7. Analytics reflect exact persisted counts
    ov = client.get("/api/analytics/overview").json()
    assert ov["total_emails"] == 3
    assert ov["total_tickets"] == 2
    assert ov["resolved_tickets"] == 1
    assert ov["open_tickets"] == 1
    assert ov["duplicates_prevented"] == 1
    assert ov["merged_followups"] == 1

    # 8. Settings edit affects newly ingested ticket SLA
    settings = client.get("/api/settings").json()
    updated_items = [
        {
            "category": item["category"],
            "sla_hours": 6 if item["category"] == "general_inquiry" else item["sla_hours"],
            "warning_minutes": item["warning_minutes"],
            "thread_similarity_threshold": 0.45,
            "auto_escalate": item["auto_escalate"],
        }
        for item in settings
    ]
    assert client.put("/api/settings", json={"items": updated_items}).status_code == 200
    inq = client.post(
        "/api/emails/ingest",
        json={
            "sender_email": "q@example.com",
            "subject": "How to add team users?",
            "body": "Please explain how to add team users.",
            "received_at": "2026-12-12T10:00:00+05:30",
        },
    ).json()["ticket"]
    assert inq["sla_deadline_ist"].startswith("2026-12-12T16:00:00+05:30")

    # 9. Reset demo clears operational rows cleanly while keeping settings
    reset_res = client.post("/api/emails/reset-demo", json={"confirm": True})
    assert reset_res.status_code == 200
    assert client.get("/api/analytics/overview").json()["total_emails"] == 0
    assert len(client.get("/api/settings").json()) == 6
