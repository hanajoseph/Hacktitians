"""Stage 3 tests: Gmail OAuth 2.0, token encryption, HTML sanitization, incremental sync, refresh, and disconnect."""

import base64
from datetime import timedelta
import json
from pathlib import Path

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy.orm import sessionmaker

from app.database import create_db_engine, get_db, init_db, utc_now
from app.main import app
from app.models import GmailConnection
from app.services.gmail_crypto import (
    decrypt_secret,
    encrypt_secret,
    sign_oauth_state,
    verify_oauth_state,
)
from app.services.gmail_service import (
    GmailAuthRevokedError,
    exchange_code_and_connect,
    sync_gmail_messages,
)
from app.services.html_sanitizer import html_to_text, sanitize_html_email


def _b64url(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode("utf-8")).decode("ascii").rstrip("=")


@pytest.fixture()
def test_env(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("GMAIL_TOKEN_ENCRYPTION_KEY", Fernet.generate_key().decode("utf-8"))
    monkeypatch.setenv("OAUTH_STATE_SECRET", "stage3-unit-test-state-secret")
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-client-id.apps.googleusercontent.com")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-client-secret")
    monkeypatch.setenv("GOOGLE_REDIRECT_URI", "http://127.0.0.1:8000/api/gmail/callback")
    monkeypatch.setenv("FRONTEND_URL", "http://localhost:5173")

    db_path = tmp_path / "test_stage3.db"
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


def _register_user(client: TestClient, email: str, name: str = "Test Operator") -> tuple[str, int, int]:
    res = client.post(
        "/api/auth/register",
        json={
            "full_name": name,
            "email": email,
            "password": "Password@123",
            "industry": "ecommerce",
        },
    )
    assert res.status_code == 201
    data = res.json()
    return data["access_token"], data["user"]["id"], data["organization"]["id"]


def test_fernet_crypto_and_signed_state(monkeypatch) -> None:
    monkeypatch.setenv("GMAIL_TOKEN_ENCRYPTION_KEY", Fernet.generate_key().decode("utf-8"))
    monkeypatch.setenv("OAUTH_STATE_SECRET", "unit-secret")

    cipher = encrypt_secret("refresh-secret-abc")
    assert cipher is not None
    assert "refresh-secret-abc" not in cipher
    assert decrypt_secret(cipher) == "refresh-secret-abc"

    state = sign_oauth_state(user_id=7, organization_id=3, ttl_seconds=120)
    parsed = verify_oauth_state(state)
    assert parsed is not None
    assert parsed["uid"] == 7
    assert parsed["oid"] == 3

    # Tampered signature fails verification
    tampered = state[:-1] + ("a" if state[-1] != "a" else "b")
    assert verify_oauth_state(tampered) is None


def test_html_sanitizer_strips_xss_and_preserves_safe_markup() -> None:
    dirty = (
        '<div><p onclick="alert(1)">Hello <b>Customer</b>,</p>'
        '<script>fetch("https://evil.test")</script>'
        '<a href="javascript:alert(2)">Bad</a>'
        '<a href="https://status.mailpilot.example/issue">Status Page</a>'
        "</div>"
    )
    cleaned = sanitize_html_email(dirty)
    assert cleaned is not None
    assert "<script" not in cleaned.lower()
    assert "onclick" not in cleaned.lower()
    assert "javascript:" not in cleaned.lower()
    assert "<b>Customer</b>" in cleaned
    assert 'href="https://status.mailpilot.example/issue"' in cleaned

    text = html_to_text(dirty)
    assert "Hello Customer," in text
    assert "evil.test" not in text


def test_missing_oauth_credentials_reported_safely(test_env, monkeypatch) -> None:
    client, _ = test_env
    monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
    monkeypatch.delenv("GOOGLE_CLIENT_SECRET", raising=False)

    token, _, _ = _register_user(client, "noenv@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    status_res = client.get("/api/gmail/status", headers=headers)
    assert status_res.status_code == 200
    assert status_res.json()["oauth_configured"] is False
    assert set(status_res.json()["missing_env_vars"]) == {
        "GOOGLE_CLIENT_ID",
        "GOOGLE_CLIENT_SECRET",
    }

    url_res = client.get("/api/gmail/auth-url", headers=headers)
    assert url_res.status_code == 503


def test_gmail_oauth_sync_incremental_refresh_revoke_and_isolation(test_env, monkeypatch) -> None:
    client, SessionLocalFactory = test_env
    token_a, user_a_id, org_a_id = _register_user(client, "alice@gmailtest.io", "Alice")
    token_b, _, _ = _register_user(client, "bob@gmailtest.io", "Bob")
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # 1. Auth URL contains Google OAuth endpoint and signed state
    auth_res = client.get("/api/gmail/auth-url", headers=headers_a)
    assert auth_res.status_code == 200
    auth_data = auth_res.json()
    assert "accounts.google.com/o/oauth2/v2/auth" in auth_data["auth_url"]
    assert "gmail.readonly" in auth_data["auth_url"]
    state_token = auth_data["state"]

    # Prepare mock Gmail API messages
    msg_1 = {
        "id": "gmail-msg-101",
        "threadId": "gmail-thr-101",
        "historyId": "200",
        "internalDate": "1765540000000",
        "payload": {
            "mimeType": "multipart/alternative",
            "headers": [
                {"name": "From", "value": "Rohan Customer <rohan@buyer.example>"},
                {"name": "To", "value": "alice@gmail.com"},
                {"name": "Subject", "value": "Order ORD-44110 refund not received"},
                {"name": "Date", "value": "Fri, 12 Dec 2026 10:00:00 +0530"},
                {"name": "Message-ID", "value": "<rfc-101@buyer.example>"},
            ],
            "parts": [
                {
                    "mimeType": "text/plain",
                    "body": {"data": _b64url("I want a refund for order ORD-44110, charged twice!")},
                },
                {
                    "mimeType": "text/html",
                    "body": {
                        "data": _b64url(
                            '<p>I want a refund for order <b>ORD-44110</b>.</p><script>alert(1)</script>'
                        )
                    },
                },
            ],
        },
    }
    msg_2_followup = {
        "id": "gmail-msg-102",
        "threadId": "gmail-thr-101",
        "historyId": "205",
        "internalDate": "1765543600000",
        "payload": {
            "mimeType": "text/plain",
            "headers": [
                {"name": "From", "value": "Rohan Customer <rohan@buyer.example>"},
                {"name": "To", "value": "alice@gmail.com"},
                {"name": "Subject", "value": "Re: Order ORD-44110 refund not received"},
                {"name": "Date", "value": "Fri, 12 Dec 2026 11:00:00 +0530"},
                {"name": "Message-ID", "value": "<rfc-102@buyer.example>"},
            ],
            "body": {"data": _b64url("Following up on ORD-44110, still waiting for an update.")},
        },
    }

    sync_phase = {"step": 1, "refreshed": False, "revoke_called": False, "revoke_refresh": False}

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == "https://oauth2.googleapis.com/token":
            body_text = request.content.decode("utf-8")
            if "grant_type=authorization_code" in body_text:
                return httpx.Response(
                    200,
                    json={
                        "access_token": "ya29.initial-access",
                        "refresh_token": "1//refresh-secret-token",
                        "expires_in": 3600,
                        "scope": "https://www.googleapis.com/auth/gmail.readonly https://www.googleapis.com/auth/gmail.send",
                    },
                )
            if "grant_type=refresh_token" in body_text:
                if sync_phase["revoke_refresh"]:
                    return httpx.Response(400, json={"error": "invalid_grant"})
                sync_phase["refreshed"] = True
                return httpx.Response(
                    200,
                    json={"access_token": "ya29.refreshed-access", "expires_in": 3600},
                )
        if url.startswith("https://oauth2.googleapis.com/revoke"):
            sync_phase["revoke_called"] = True
            return httpx.Response(200, json={})
        if url == "https://gmail.googleapis.com/gmail/v1/users/me/profile":
            return httpx.Response(
                200, json={"emailAddress": "alice.support@gmail.com", "historyId": "200"}
            )
        if url.startswith("https://gmail.googleapis.com/gmail/v1/users/me/messages?"):
            return httpx.Response(200, json={"messages": [{"id": "gmail-msg-101"}]})
        if url.startswith("https://gmail.googleapis.com/gmail/v1/users/me/messages/gmail-msg-101"):
            return httpx.Response(200, json=msg_1)
        if url.startswith("https://gmail.googleapis.com/gmail/v1/users/me/history?"):
            return httpx.Response(
                200,
                json={
                    "historyId": "205",
                    "history": [{"messagesAdded": [{"message": {"id": "gmail-msg-102"}}]}],
                },
            )
        if url.startswith("https://gmail.googleapis.com/gmail/v1/users/me/messages/gmail-msg-102"):
            return httpx.Response(200, json=msg_2_followup)
        return httpx.Response(404, json={"error": "not mocked"})

    transport = httpx.MockTransport(handler)
    # Route callback through mocked transport by monkeypatching exchange helper transport default
    monkeypatch.setattr(
        "app.routes.gmail.exchange_code_and_connect",
        lambda db, user, organization_id, code: exchange_code_and_connect(
            db, user=user, organization_id=organization_id, code=code, transport=transport
        ),
    )
    monkeypatch.setattr(
        "app.routes.gmail.sync_gmail_messages",
        lambda db, user, organization_id, **kwargs: sync_gmail_messages(
            db, user=user, organization_id=organization_id, transport=transport, **kwargs
        ),
    )
    monkeypatch.setattr(
        "app.routes.gmail.disconnect_gmail_connection",
        lambda db, user, organization_id: __import__(
            "app.services.gmail_service", fromlist=["disconnect_gmail_connection"]
        ).disconnect_gmail_connection(
            db, user=user, organization_id=organization_id, transport=transport
        ),
    )

    # 2. OAuth callback persists encrypted tokens & reports safe status (no token leakage)
    cb_res = client.get(
        "/api/gmail/callback",
        params={"code": "auth-code-123", "state": state_token, "response_mode": "json"},
    )
    assert cb_res.status_code == 200
    cb_data = cb_res.json()
    assert cb_data["status"] == "connected"
    assert cb_data["google_email"] == "alice.support@gmail.com"
    assert "ya29" not in json.dumps(cb_data)
    assert "refresh-secret" not in json.dumps(cb_data)

    # Verify tokens are encrypted in SQLite
    with SessionLocalFactory() as db:
        conn_row = db.query(GmailConnection).filter(GmailConnection.user_id == user_a_id).first()
        assert conn_row is not None
        assert conn_row.access_token_enc != "ya29.initial-access"
        assert decrypt_secret(conn_row.access_token_enc) == "ya29.initial-access"
        assert decrypt_secret(conn_row.refresh_token_enc) == "1//refresh-secret-token"

    # 3. Initial Gmail sync fetches msg_1, creates 1 ticket, sanitizes HTML
    sync1 = client.post("/api/gmail/sync", headers=headers_a, json={"max_messages": 10})
    assert sync1.status_code == 200
    s1 = sync1.json()
    assert s1["sync_mode"] == "initial"
    assert s1["created_count"] == 1
    assert s1["history_id"] == "200"

    emails_a = client.get("/api/emails", headers=headers_a).json()
    assert len(emails_a) == 1
    assert emails_a[0]["gmail_message_id"] == "gmail-msg-101"
    assert emails_a[0]["gmail_thread_id"] == "gmail-thr-101"
    assert emails_a[0]["source"] == "gmail"
    assert "<script" not in (emails_a[0]["html_body_safe"] or "").lower()

    # Bob's account remains completely isolated from Alice's Gmail connection & messages
    assert client.get("/api/gmail/status", headers=headers_b).json()["status"] == "disconnected"
    assert client.get("/api/emails", headers=headers_b).json() == []

    # 4. Incremental history sync fetches msg_2 and merges follow-up into existing ticket
    sync2 = client.post("/api/gmail/sync", headers=headers_a, json={"max_messages": 10})
    assert sync2.status_code == 200
    s2 = sync2.json()
    assert s2["sync_mode"] == "incremental_history"
    assert s2["followup_count"] == 1
    assert s2["duplicate_count"] == 0
    assert s2["history_id"] == "205"

    # Re-running incremental sync with same history result does NOT duplicate msg_2
    sync_dup = client.post("/api/gmail/sync", headers=headers_a, json={"max_messages": 10})
    assert sync_dup.status_code == 200
    assert sync_dup.json()["duplicate_count"] == 1
    assert len(client.get("/api/emails", headers=headers_a).json()) == 2
    assert len(client.get("/api/tickets", headers=headers_a).json()) == 1

    # 5. Expired access token refreshes transparently
    with SessionLocalFactory() as db:
        conn_row = db.query(GmailConnection).filter(GmailConnection.user_id == user_a_id).first()
        conn_row.token_expiry = utc_now() - timedelta(minutes=10)
        db.commit()

    sync3 = client.post("/api/gmail/sync", headers=headers_a, json={"max_messages": 10})
    assert sync3.status_code == 200
    assert sync_phase["refreshed"] is True

    # 6. Revoked refresh token marks connection as revoked cleanly
    with SessionLocalFactory() as db:
        conn_row = db.query(GmailConnection).filter(GmailConnection.user_id == user_a_id).first()
        conn_row.token_expiry = utc_now() - timedelta(minutes=10)
        db.commit()
    sync_phase["revoke_refresh"] = True
    revoked_res = client.post("/api/gmail/sync", headers=headers_a, json={"max_messages": 10})
    assert revoked_res.status_code == 401
    assert client.get("/api/gmail/status", headers=headers_a).json()["status"] == "revoked"

    # 7. Disconnect wipes tokens cleanly while preserving synced emails & tickets
    disc_res = client.post("/api/gmail/disconnect", headers=headers_a)
    assert disc_res.status_code == 200
    assert disc_res.json()["status"] == "disconnected"
    assert client.get("/api/gmail/status", headers=headers_a).json()["status"] == "disconnected"
    assert len(client.get("/api/emails", headers=headers_a).json()) == 2
