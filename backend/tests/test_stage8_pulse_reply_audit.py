"""Stage 8 tests: Outage detection (Pulse), Safe AI reply & Gmail send confirmation, Merge/Split & Audit logs."""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy.orm import sessionmaker

from app.database import create_db_engine, get_db, init_db
from app.main import app
from app.models import GmailConnection
from app.services import gmail_service
from app.services.gmail_crypto import encrypt_secret


@pytest.fixture()
def stage8_client(tmp_path: Path):
    db_path = tmp_path / "test_stage8.db"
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
        yield client, TestingSessionLocal
    app.dependency_overrides.clear()
    engine.dispose()


def _register(client: TestClient, email: str) -> tuple[dict[str, str], int, int]:
    res = client.post(
        "/api/auth/register",
        json={
            "full_name": "Stage Eight Operator",
            "email": email,
            "password": "Password@123",
            "industry": "ecommerce",
        },
    )
    assert res.status_code == 201
    body = res.json()
    return (
        {"Authorization": f"Bearer {body['access_token']}"},
        body["user"]["id"],
        body["organization"]["id"],
    )


def test_pulse_outage_requires_three_distinct_customers_within_one_hour(stage8_client) -> None:
    client, _ = stage8_client
    headers, _, _ = _register(client, "pulse.ops@example.com")
    base = datetime(2026, 12, 12, 10, 0, 0, tzinfo=timezone.utc)

    # 2 distinct customers + 1 repeat follow-up from customer #1 = only 2 distinct customers -> NO incident
    for idx, (sender, subj, body, offset_min) in enumerate(
        [
            (
                "alice@buyer.com",
                "Checkout payment gateway error 502",
                "Payment gateway timeout at checkout when placing order ORD-101.",
                0,
            ),
            (
                "alice@buyer.com",
                "Checkout payment gateway error 502 on order ORD-102",
                "Trying another order ORD-102 and payment gateway still fails with 502.",
                10,
            ),
            (
                "bob@buyer.com",
                "Checkout payment gateway failing with 502",
                "Unable to complete checkout because payment gateway returns 502 error.",
                20,
            ),
        ]
    ):
        res = client.post(
            "/api/emails/ingest",
            headers=headers,
            json={
                "message_id": f"<pulse-{idx}@example.com>",
                "sender_name": sender.split("@")[0].title(),
                "sender_email": sender,
                "subject": subj,
                "body": body,
                "received_at": (base + timedelta(minutes=offset_min)).isoformat(),
            },
        )
        assert res.status_code == 201

    inc_before = client.get("/api/incidents", headers=headers)
    assert inc_before.status_code == 200
    assert inc_before.json() == []

    # 3rd distinct customer within 1 hour triggers a SUSPECTED incident (never auto-confirmed)
    res3 = client.post(
        "/api/emails/ingest",
        headers=headers,
        json={
            "message_id": "<pulse-third@example.com>",
            "sender_name": "Carol",
            "sender_email": "carol@buyer.com",
            "subject": "502 error at checkout payment gateway",
            "body": "Checkout payment gateway failed with 502 timeout during purchase.",
            "received_at": (base + timedelta(minutes=35)).isoformat(),
        },
    )
    assert res3.status_code == 201

    inc_after = client.get("/api/incidents", headers=headers).json()
    assert len(inc_after) == 1
    cluster = inc_after[0]
    assert cluster["status"] == "suspected"
    assert "unconfirmed" in cluster["summary"].lower()
    assert cluster["affected_customer_count"] == 3
    assert set(cluster["affected_customers"]) == {
        "alice@buyer.com",
        "bob@buyer.com",
        "carol@buyer.com",
    }
    # Customer tickets remain separate (no cross-customer ticket merge)
    assert len(cluster["related_ticket_ids"]) >= 3

    # Confirm incident via PATCH and verify AuditLog entry
    confirm_res = client.patch(
        f"/api/incidents/{cluster['id']}/status",
        headers=headers,
        json={"status": "confirmed", "reason": "Verified gateway 502 logs"},
    )
    assert confirm_res.status_code == 200
    assert confirm_res.json()["status"] == "confirmed"

    audit_res = client.get(
        "/api/audit-logs", headers=headers, params={"entity_type": "incident"}
    )
    assert audit_res.status_code == 200
    assert any(a["new_value"] == "confirmed" for a in audit_res.json())


def test_safe_reply_draft_and_confirmed_gmail_send(stage8_client, monkeypatch) -> None:
    client, SessionLocalFactory = stage8_client
    headers, user_id, org_id = _register(client, "reply.ops@example.com")
    base = datetime(2026, 12, 12, 9, 0, 0, tzinfo=timezone.utc)

    # Multi-message refund complaint WITHOUT order_id so draft must highlight missing info safely
    r1 = client.post(
        "/api/emails/ingest",
        headers=headers,
        json={
            "message_id": "<safe-1@example.com>",
            "sender_name": "Neha",
            "sender_email": "neha@customer.com",
            "subject": "Double charge refund needed",
            "body": "I was charged twice on my card yesterday.",
            "received_at": base.isoformat(),
        },
    )
    assert r1.status_code == 201
    ticket_id = r1.json()["ticket"]["id"]

    r2 = client.post(
        "/api/emails/ingest",
        headers=headers,
        json={
            "message_id": "<safe-2@example.com>",
            "sender_name": "Neha",
            "sender_email": "neha@customer.com",
            "subject": "Re: Double charge refund needed",
            "body": "Following up — still waiting for a refund update.",
            "received_at": (base + timedelta(minutes=25)).isoformat(),
        },
    )
    assert r2.status_code == 201

    gen = client.post(
        f"/api/tickets/{ticket_id}/generate-reply",
        headers=headers,
        json={"tone": "friendly"},
    )
    assert gen.status_code == 200
    draft = gen.json()["reply_draft"]
    assert "2 messages" in draft
    assert "verify" in draft.lower()
    assert "information needed before confirming action" in draft.lower()
    assert "refund has been processed" not in draft.lower()

    # Must block sending if confirm_send=False
    unconfirmed = client.post(
        f"/api/tickets/{ticket_id}/send-reply",
        headers=headers,
        json={"reply_text": draft, "confirm_send": False},
    )
    assert unconfirmed.status_code == 400

    # Seed connected Gmail session with gmail.send scope and mock Google send endpoint
    with SessionLocalFactory() as db:
        db.add(
            GmailConnection(
                user_id=user_id,
                organization_id=org_id,
                google_email="support@mailpilot.demo",
                access_token_enc=encrypt_secret("ya29.fake-send-token"),
                refresh_token_enc=encrypt_secret("1//fake-refresh-token"),
                token_expiry=datetime.now(timezone.utc) + timedelta(hours=1),
                scopes=[
                    "https://www.googleapis.com/auth/gmail.readonly",
                    "https://www.googleapis.com/auth/gmail.send",
                ],
                status="connected",
            )
        )
        db.commit()

    sent_payloads = []

    def fake_http_request(method, url, *, headers=None, params=None, data=None, json=None, transport=None):
        sent_payloads.append({"method": method, "url": url, "json": json})
        return httpx.Response(200, json={"id": "gmail-sent-999", "threadId": "thr-123"})

    monkeypatch.setattr(gmail_service, "_http_request_with_retry", fake_http_request)

    confirmed = client.post(
        f"/api/tickets/{ticket_id}/send-reply",
        headers=headers,
        json={"reply_text": draft, "confirm_send": True},
    )
    assert confirmed.status_code == 200
    body = confirmed.json()
    assert body["sent"] is True
    assert body["gmail_message_id"] == "gmail-sent-999"
    assert len(sent_payloads) == 1
    assert "/users/me/messages/send" in sent_payloads[0]["url"]
    assert any(a["action"] == "gmail_reply_sent" for a in body["ticket"]["audit_logs"])


def test_human_overrides_split_merge_and_audit_history(stage8_client) -> None:
    client, _ = stage8_client
    headers, _, _ = _register(client, "audit.ops@example.com")
    base = datetime(2026, 12, 12, 8, 0, 0, tzinfo=timezone.utc)

    # Create a 2-message threaded ticket, then split msg #2 out, then merge back
    t1 = client.post(
        "/api/emails/ingest",
        headers=headers,
        json={
            "message_id": "<ms-1@example.com>",
            "sender_name": "Vikram",
            "sender_email": "vikram@example.com",
            "subject": "Order ORD-555 invoice query",
            "body": "Please send invoice details for ORD-555.",
            "received_at": base.isoformat(),
        },
    ).json()
    ticket_id = t1["ticket"]["id"]
    email1_id = t1["email"]["id"]

    t2 = client.post(
        "/api/emails/ingest",
        headers=headers,
        json={
            "message_id": "<ms-2@example.com>",
            "sender_name": "Vikram",
            "sender_email": "vikram@example.com",
            "subject": "Re: Order ORD-555 invoice query",
            "body": "Also noticed billing typo on ORD-555.",
            "received_at": (base + timedelta(minutes=15)).isoformat(),
        },
    ).json()
    assert t2["outcome"] == "followup_merged"
    email2_id = t2["email"]["id"]

    # Manual priority override with reason -> recorded in audit_logs
    patch_res = client.patch(
        f"/api/tickets/{ticket_id}",
        headers=headers,
        json={"urgency": "high", "reason": "VIP finance escalation"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["manual_priority_override"] is True
    assert any(
        a["action"] == "manual_priority_override" and a["reason"] == "VIP finance escalation"
        for a in patch_res.json()["audit_logs"]
    )

    # Split email2 into a new ticket
    split_res = client.post(
        f"/api/tickets/{ticket_id}/split",
        headers=headers,
        json={
            "email_ids": [email2_id],
            "subject": "Separate billing typo issue",
            "reason": "Separate billing issue",
        },
    )
    assert split_res.status_code == 200
    split_body = split_res.json()
    assert len(split_body["source_ticket"]["emails"]) == 1
    assert split_body["source_ticket"]["emails"][0]["id"] == email1_id
    new_ticket_id = split_body["new_ticket"]["id"]
    assert len(split_body["new_ticket"]["emails"]) == 1
    assert split_body["new_ticket"]["emails"][0]["id"] == email2_id

    # Merge new_ticket back into ticket_id
    merge_res = client.post(
        f"/api/tickets/{ticket_id}/merge",
        headers=headers,
        json={"source_ticket_id": new_ticket_id, "reason": "Confirmed same root issue"},
    )
    assert merge_res.status_code == 200
    merged = merge_res.json()
    assert len(merged["emails"]) == 2
    assert merged["followup_count"] == 1
    actions = {a["action"] for a in merged["audit_logs"]}
    assert {"manual_priority_override", "ticket_split", "ticket_merged"} <= actions
    # Source ticket no longer exists independently
    assert client.get(f"/api/tickets/{new_ticket_id}", headers=headers).status_code == 404
