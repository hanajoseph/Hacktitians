"""Google OAuth 2.0 authentication, token lifecycle, MIME parsing, and incremental Gmail sync (Stage 3)."""

import base64
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import parseaddr, parsedate_to_datetime
import logging
import os
import time
from typing import Any
from urllib.parse import urlencode

import httpx
from sqlalchemy.orm import Session

from app.database import SessionLocal, utc_now
from app.models import Activity, GmailConnection, Organization, User
from app.routes.emails import process_single_email
from app.schemas import EmailIngestRequest
from app.services.gmail_crypto import (
    decrypt_secret,
    encrypt_secret,
    sign_oauth_state,
)
from app.services.html_sanitizer import html_to_text, sanitize_html_email

logger = logging.getLogger("mailpilot.gmail")

GOOGLE_AUTH_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
GOOGLE_REVOKE_ENDPOINT = "https://oauth2.googleapis.com/revoke"
GMAIL_API_BASE = "https://gmail.googleapis.com/gmail/v1"

GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
]

PLACEHOLDER_PREFIX = "your-google-"


class GmailNotConfiguredError(Exception):
    """Raised when Google OAuth environment credentials are missing."""


class GmailOAuthError(Exception):
    """Raised when OAuth code exchange or profile verification fails."""


class GmailAuthRevokedError(Exception):
    """Raised when Gmail refresh token is missing, expired, or revoked."""


@dataclass(frozen=True)
class ParsedGmailMessage:
    """Structured normalized representation of a single Gmail API message."""

    gmail_message_id: str
    gmail_thread_id: str | None
    message_id: str | None
    sender_name: str | None
    sender_email: str
    recipient_email: str | None
    subject: str
    body: str
    html_body_safe: str | None
    headers_json: dict[str, str]
    received_at: datetime | None
    history_id: str | None


def get_google_oauth_config() -> dict[str, Any]:
    """Read Google OAuth settings from environment variables."""
    client_id = (os.getenv("GOOGLE_CLIENT_ID") or "").strip()
    client_secret = (os.getenv("GOOGLE_CLIENT_SECRET") or "").strip()
    redirect_uri = (
        os.getenv("GOOGLE_REDIRECT_URI") or "http://127.0.0.1:8000/api/gmail/callback"
    ).strip()
    frontend_url = (os.getenv("FRONTEND_URL") or "http://localhost:5173").strip().rstrip("/")

    missing: list[str] = []
    if not client_id or client_id.startswith(PLACEHOLDER_PREFIX):
        missing.append("GOOGLE_CLIENT_ID")
    if not client_secret or client_secret.startswith(PLACEHOLDER_PREFIX):
        missing.append("GOOGLE_CLIENT_SECRET")

    return {
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": redirect_uri,
        "frontend_url": frontend_url,
        "configured": len(missing) == 0,
        "missing_env_vars": missing,
    }


def _http_request_with_retry(
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    params: dict[str, Any] | list[tuple[str, str]] | None = None,
    data: dict[str, Any] | None = None,
    json_body: dict[str, Any] | None = None,
    timeout: float = 15.0,
    max_attempts: int = 3,
    transport: httpx.BaseTransport | None = None,
) -> httpx.Response:
    """Execute HTTP calls with exponential backoff on rate-limit and transient 5xx responses."""
    last_exc: Exception | None = None
    for attempt in range(max_attempts):
        try:
            with httpx.Client(timeout=timeout, transport=transport) as client:
                resp = client.request(
                    method,
                    url,
                    headers=headers,
                    params=params,
                    data=data,
                    json=json_body,
                )
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < max_attempts - 1:
                retry_after = float(resp.headers.get("Retry-After", 0) or 0)
                delay = min(4.0, retry_after or (0.4 * (2**attempt)))
                time.sleep(delay)
                continue
            return resp
        except httpx.HTTPError as exc:
            last_exc = exc
            if attempt < max_attempts - 1:
                time.sleep(0.4 * (2**attempt))
                continue
            raise GmailOAuthError(f"Network error contacting Google API: {exc}") from exc
    raise GmailOAuthError(f"Google API request failed after retries: {last_exc}")


def get_or_create_connection(
    db: Session,
    user: User,
    organization_id: int | None = None,
) -> GmailConnection:
    """Return existing GmailConnection row for user or create a disconnected placeholder."""
    conn = db.query(GmailConnection).filter(GmailConnection.user_id == user.id).first()
    if conn is None:
        conn = GmailConnection(
            user_id=user.id,
            organization_id=organization_id or user.organization_id,
            status="disconnected",
            scopes=[],
        )
        db.add(conn)
        db.flush()
    return conn


def build_google_auth_url(user: User, organization_id: int) -> tuple[str, str]:
    """Generate a Google OAuth 2.0 consent URL with minimal Gmail scopes and signed CSRF state."""
    cfg = get_google_oauth_config()
    if not cfg["configured"]:
        raise GmailNotConfiguredError(
            "Google OAuth credentials are not configured. Set "
            + ", ".join(cfg["missing_env_vars"])
            + " in backend/.env."
        )

    state = sign_oauth_state(user_id=user.id, organization_id=organization_id, ttl_seconds=600)
    query = urlencode(
        {
            "client_id": cfg["client_id"],
            "redirect_uri": cfg["redirect_uri"],
            "response_type": "code",
            "scope": " ".join(GMAIL_SCOPES),
            "access_type": "offline",
            "include_granted_scopes": "true",
            "prompt": "consent",
            "state": state,
        }
    )
    return f"{GOOGLE_AUTH_ENDPOINT}?{query}", state


def exchange_code_and_connect(
    db: Session,
    *,
    user: User,
    organization_id: int,
    code: str,
    transport: httpx.BaseTransport | None = None,
) -> GmailConnection:
    """Exchange OAuth authorization code for tokens, fetch Gmail profile, and save encrypted tokens."""
    cfg = get_google_oauth_config()
    if not cfg["configured"]:
        raise GmailNotConfiguredError(
            "Google OAuth credentials missing: " + ", ".join(cfg["missing_env_vars"])
        )

    token_resp = _http_request_with_retry(
        "POST",
        GOOGLE_TOKEN_ENDPOINT,
        data={
            "code": code,
            "client_id": cfg["client_id"],
            "client_secret": cfg["client_secret"],
            "redirect_uri": cfg["redirect_uri"],
            "grant_type": "authorization_code",
        },
        transport=transport,
    )
    if token_resp.status_code != 200:
        detail = token_resp.text[:300]
        raise GmailOAuthError(f"Failed to exchange Google authorization code: {detail}")

    token_data = token_resp.json()
    access_token = (token_data.get("access_token") or "").strip()
    if not access_token:
        raise GmailOAuthError("Google OAuth response did not include an access_token.")

    refresh_token = (token_data.get("refresh_token") or "").strip() or None
    expires_in = int(token_data.get("expires_in") or 3600)
    granted_scopes = (
        str(token_data.get("scope") or "").split() if token_data.get("scope") else list(GMAIL_SCOPES)
    )

    profile_resp = _http_request_with_retry(
        "GET",
        f"{GMAIL_API_BASE}/users/me/profile",
        headers={"Authorization": f"Bearer {access_token}"},
        transport=transport,
    )
    if profile_resp.status_code != 200:
        raise GmailOAuthError(
            f"Unable to read Gmail profile after authorization ({profile_resp.status_code})."
        )
    profile = profile_resp.json()
    google_email = (profile.get("emailAddress") or "").strip().lower() or None
    history_id = str(profile.get("historyId") or "").strip() or None

    conn = get_or_create_connection(db, user, organization_id=organization_id)
    conn.organization_id = organization_id
    conn.google_email = google_email
    conn.access_token_enc = encrypt_secret(access_token)
    if refresh_token:
        conn.refresh_token_enc = encrypt_secret(refresh_token)
    conn.token_expiry = utc_now() + timedelta(seconds=expires_in)
    conn.scopes = granted_scopes
    if history_id and not conn.history_id:
        # Leave history_id unset until first initial message sync pulls existing recent messages.
        conn.sync_cursor = f"profile_history:{history_id}"
    conn.status = "connected"
    conn.last_error = None

    db.add(
        Activity(
            user_id=user.id,
            organization_id=organization_id,
            ticket_id=None,
            activity_type="gmail_connected",
            description=f"Connected Gmail mailbox ({google_email or 'unknown'}).",
        )
    )
    db.commit()
    db.refresh(conn)
    return conn


def ensure_valid_access_token(
    db: Session,
    connection: GmailConnection,
    *,
    transport: httpx.BaseTransport | None = None,
) -> str:
    """Return a usable Gmail access token, refreshing automatically when expired."""
    if connection.status in ("disconnected", "revoked"):
        raise GmailAuthRevokedError(
            "Gmail mailbox is disconnected or access was revoked. Please connect Gmail again."
        )

    access_token = decrypt_secret(connection.access_token_enc)
    now = utc_now()
    expiry = connection.token_expiry
    if expiry is not None and expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)

    if access_token and (expiry is None or expiry > (now + timedelta(seconds=60))):
        return access_token

    refresh_token = decrypt_secret(connection.refresh_token_enc)
    cfg = get_google_oauth_config()
    if not refresh_token or not cfg["configured"]:
        connection.status = "revoked"
        connection.last_error = "Access token expired and no refresh token is available."
        connection.access_token_enc = None
        db.commit()
        raise GmailAuthRevokedError(
            "Gmail session expired and cannot be refreshed. Please reconnect Gmail."
        )

    resp = _http_request_with_retry(
        "POST",
        GOOGLE_TOKEN_ENDPOINT,
        data={
            "client_id": cfg["client_id"],
            "client_secret": cfg["client_secret"],
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        },
        transport=transport,
    )
    if resp.status_code != 200:
        connection.status = "revoked"
        connection.access_token_enc = None
        connection.refresh_token_enc = None
        connection.last_error = f"Google token refresh failed ({resp.status_code})."
        db.commit()
        raise GmailAuthRevokedError(
            "Gmail authorization expired or was revoked. Please reconnect Gmail."
        )

    data = resp.json()
    new_access = (data.get("access_token") or "").strip()
    if not new_access:
        connection.status = "revoked"
        connection.last_error = "Google token refresh returned no access_token."
        db.commit()
        raise GmailAuthRevokedError("Gmail refresh failed. Please reconnect Gmail.")

    expires_in = int(data.get("expires_in") or 3600)
    connection.access_token_enc = encrypt_secret(new_access)
    connection.token_expiry = utc_now() + timedelta(seconds=expires_in)
    connection.status = "connected"
    connection.last_error = None
    db.commit()
    return new_access


def disconnect_gmail_connection(
    db: Session,
    *,
    user: User,
    organization_id: int,
    transport: httpx.BaseTransport | None = None,
) -> tuple[GmailConnection, bool]:
    """Revoke OAuth tokens remotely if possible and wipe encrypted credentials locally."""
    conn = get_or_create_connection(db, user, organization_id=organization_id)
    token_to_revoke = decrypt_secret(conn.refresh_token_enc) or decrypt_secret(conn.access_token_enc)
    revoked_remotely = False

    if token_to_revoke:
        try:
            resp = _http_request_with_retry(
                "POST",
                GOOGLE_REVOKE_ENDPOINT,
                params={"token": token_to_revoke},
                max_attempts=2,
                transport=transport,
            )
            revoked_remotely = resp.status_code in (200, 400)
        except Exception as exc:
            logger.warning("Gmail token revoke call failed safely: %s", exc)

    previous_email = conn.google_email
    conn.access_token_enc = None
    conn.refresh_token_enc = None
    conn.token_expiry = None
    conn.history_id = None
    conn.sync_cursor = None
    conn.scopes = []
    conn.status = "disconnected"
    conn.last_error = None

    db.add(
        Activity(
            user_id=user.id,
            organization_id=organization_id,
            ticket_id=None,
            activity_type="gmail_disconnected",
            description=f"Disconnected Gmail mailbox ({previous_email or 'none'}).",
        )
    )
    db.commit()
    db.refresh(conn)
    return conn, revoked_remotely


def _decode_base64url(data: str | None) -> str:
    if not data:
        return ""
    padded = data + "=" * (-len(data) % 4)
    raw = base64.urlsafe_b64decode(padded.encode("ascii"))
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("latin-1", errors="replace")


def _extract_mime_bodies(payload: dict[str, Any] | None) -> tuple[str, str]:
    """Recursively collect plain-text and HTML bodies from a Gmail MIME payload tree."""
    if not isinstance(payload, dict):
        return "", ""

    plain_parts: list[str] = []
    html_parts: list[str] = []

    def _walk(part: dict[str, Any]) -> None:
        mime_type = str(part.get("mimeType") or "").lower()
        body_obj = part.get("body") or {}
        raw_data = body_obj.get("data")
        if raw_data:
            decoded = _decode_base64url(raw_data)
            if mime_type == "text/plain":
                plain_parts.append(decoded)
            elif mime_type == "text/html":
                html_parts.append(decoded)
        for child in part.get("parts") or []:
            if isinstance(child, dict):
                _walk(child)

    _walk(payload)
    return "\n".join(plain_parts).strip(), "\n".join(html_parts).strip()


def parse_gmail_message(raw_msg: dict[str, Any]) -> ParsedGmailMessage | None:
    """Parse a Gmail API message resource (format='full') into normalized MailPilot fields."""
    gmail_id = str(raw_msg.get("id") or "").strip()
    if not gmail_id:
        return None
    thread_id = str(raw_msg.get("threadId") or "").strip() or None
    history_id = str(raw_msg.get("historyId") or "").strip() or None

    payload = raw_msg.get("payload") or {}
    headers_raw = payload.get("headers") or []
    headers_map: dict[str, str] = {}
    for h in headers_raw:
        if isinstance(h, dict) and h.get("name"):
            name_lower = str(h["name"]).strip().lower()
            if name_lower not in headers_map:
                headers_map[name_lower] = str(h.get("value") or "").strip()

    raw_from = headers_map.get("from", "")
    sender_name, sender_email = parseaddr(raw_from)
    sender_email = (sender_email or "").strip().lower()
    if not sender_email or "@" not in sender_email:
        return None
    clean_sender_name = sender_name.strip() or None

    _, recipient_email = parseaddr(headers_map.get("to", ""))
    recipient_clean = (recipient_email or "").strip().lower() or None

    subject = headers_map.get("subject", "").strip() or "(No Subject)"
    rfc_message_id = headers_map.get("message-id") or None

    received_at: datetime | None = None
    if headers_map.get("date"):
        try:
            dt = parsedate_to_datetime(headers_map["date"])
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            received_at = dt.astimezone(timezone.utc)
        except (TypeError, ValueError):
            received_at = None
    if received_at is None and raw_msg.get("internalDate"):
        try:
            ms = int(raw_msg["internalDate"])
            received_at = datetime.fromtimestamp(ms / 1000.0, tz=timezone.utc)
        except (TypeError, ValueError):
            received_at = None

    plain_body, raw_html = _extract_mime_bodies(payload)
    safe_html = sanitize_html_email(raw_html) if raw_html else None
    text_body = plain_body or html_to_text(raw_html) or str(raw_msg.get("snippet") or "").strip()
    if not text_body:
        text_body = "(Empty email body)"

    preserved_headers = {
        k: headers_map[k]
        for k in ("from", "to", "subject", "date", "message-id", "in-reply-to", "references")
        if k in headers_map
    }

    return ParsedGmailMessage(
        gmail_message_id=gmail_id,
        gmail_thread_id=thread_id,
        message_id=rfc_message_id,
        sender_name=clean_sender_name,
        sender_email=sender_email,
        recipient_email=recipient_clean,
        subject=subject,
        body=text_body,
        html_body_safe=safe_html,
        headers_json=preserved_headers,
        received_at=received_at,
        history_id=history_id,
    )


def _gmail_api_get(
    path: str,
    access_token: str,
    *,
    params: dict[str, Any] | list[tuple[str, str]] | None = None,
    transport: httpx.BaseTransport | None = None,
) -> httpx.Response:
    return _http_request_with_retry(
        "GET",
        f"{GMAIL_API_BASE}{path}",
        headers={"Authorization": f"Bearer {access_token}"},
        params=params,
        transport=transport,
    )


def sync_gmail_messages(
    db: Session,
    *,
    user: User,
    organization_id: int,
    max_messages: int = 20,
    page_token: str | None = None,
    force_full: bool = False,
    query: str | None = None,
    transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    """Synchronize Gmail emails using incremental historyId when available or paginated listing."""
    conn = get_or_create_connection(db, user, organization_id=organization_id)
    access_token = ensure_valid_access_token(db, conn, transport=transport)

    def _get_with_refresh(path: str, params=None) -> httpx.Response:
        nonlocal access_token
        resp = _gmail_api_get(path, access_token, params=params, transport=transport)
        if resp.status_code == 401:
            # Force token refresh once on 401 before failing as revoked
            conn.token_expiry = utc_now() - timedelta(seconds=10)
            access_token = ensure_valid_access_token(db, conn, transport=transport)
            resp = _gmail_api_get(path, access_token, params=params, transport=transport)
        return resp

    message_ids: list[str] = []
    seen_ids: set[str] = set()
    next_page_token: str | None = None
    sync_mode = "initial"
    latest_history_id = conn.history_id

    use_history = bool(conn.history_id and not force_full and not page_token and not query)
    if use_history:
        sync_mode = "incremental_history"
        hist_params: dict[str, Any] = {
            "startHistoryId": conn.history_id,
            "historyTypes": "messageAdded",
            "maxResults": max_messages,
        }
        hist_resp = _get_with_refresh("/users/me/history", params=hist_params)
        if hist_resp.status_code == 404:
            # Expired historyId (> ~7 days old): safely fall back to paginated message list.
            use_history = False
            sync_mode = "full_fallback"
        elif hist_resp.status_code != 200:
            conn.last_error = f"Gmail history sync failed ({hist_resp.status_code})."
            db.commit()
            raise GmailOAuthError(conn.last_error)
        else:
            hist_data = hist_resp.json()
            latest_history_id = str(hist_data.get("historyId") or latest_history_id or "") or None
            next_page_token = hist_data.get("nextPageToken")
            for h_item in hist_data.get("history") or []:
                for added in h_item.get("messagesAdded") or []:
                    msg_obj = added.get("message") or {}
                    mid = str(msg_obj.get("id") or "").strip()
                    if mid and mid not in seen_ids:
                        seen_ids.add(mid)
                        message_ids.append(mid)

    if not use_history:
        list_params: dict[str, Any] = {"maxResults": max_messages}
        if page_token:
            list_params["pageToken"] = page_token
        if query and query.strip():
            list_params["q"] = query.strip()
        list_resp = _get_with_refresh("/users/me/messages", params=list_params)
        if list_resp.status_code != 200:
            conn.last_error = f"Gmail message list failed ({list_resp.status_code})."
            db.commit()
            raise GmailOAuthError(conn.last_error)
        list_data = list_resp.json()
        next_page_token = list_data.get("nextPageToken")
        for m in list_data.get("messages") or []:
            mid = str(m.get("id") or "").strip()
            if mid and mid not in seen_ids:
                seen_ids.add(mid)
                message_ids.append(mid)

        if not latest_history_id:
            prof_resp = _get_with_refresh("/users/me/profile")
            if prof_resp.status_code == 200:
                latest_history_id = str(prof_resp.json().get("historyId") or "") or None

    created_count = 0
    followup_count = 0
    duplicate_count = 0
    skipped_count = 0

    for mid in message_ids[:max_messages]:
        msg_resp = _get_with_refresh(f"/users/me/messages/{mid}", params={"format": "full"})
        if msg_resp.status_code != 200:
            skipped_count += 1
            continue
        parsed = parse_gmail_message(msg_resp.json())
        if parsed is None:
            skipped_count += 1
            continue

        if parsed.history_id and (
            not latest_history_id
            or (parsed.history_id.isdigit() and latest_history_id.isdigit() and int(parsed.history_id) > int(latest_history_id))
        ):
            latest_history_id = parsed.history_id

        try:
            ingest_req = EmailIngestRequest(
                message_id=parsed.message_id,
                sender_name=parsed.sender_name,
                sender_email=parsed.sender_email,
                subject=parsed.subject,
                body=parsed.body,
                received_at=parsed.received_at,
            )
        except Exception:
            skipped_count += 1
            continue

        outcome = process_single_email(
            db,
            ingest_req,
            organization_id=organization_id,
            user_id=user.id,
            source="gmail",
            gmail_message_id=parsed.gmail_message_id,
            gmail_thread_id=parsed.gmail_thread_id,
            recipient_email=parsed.recipient_email,
            html_body_safe=parsed.html_body_safe,
            headers_json=parsed.headers_json,
        )
        if outcome.outcome == "ticket_created":
            created_count += 1
        elif outcome.outcome == "followup_merged":
            followup_count += 1
        elif outcome.outcome == "duplicate":
            duplicate_count += 1

    conn.history_id = latest_history_id
    conn.sync_cursor = next_page_token
    conn.last_synced_at = utc_now()
    conn.last_error = None
    db.add(
        Activity(
            user_id=user.id,
            organization_id=organization_id,
            ticket_id=None,
            activity_type="gmail_synced",
            description=(
                f"Gmail {sync_mode} sync processed {len(message_ids)} message(s): "
                f"{created_count} created, {followup_count} follow-up(s), {duplicate_count} duplicate(s)."
            ),
        )
    )
    db.commit()
    db.refresh(conn)

    return {
        "status": "completed",
        "sync_mode": sync_mode,
        "fetched_count": len(message_ids),
        "created_count": created_count,
        "followup_count": followup_count,
        "duplicate_count": duplicate_count,
        "skipped_count": skipped_count,
        "next_page_token": next_page_token,
        "history_id": conn.history_id,
        "last_synced_at": conn.last_synced_at,
        "message": (
            f"Synced {len(message_ids)} Gmail message(s): {created_count} new, "
            f"{followup_count} merged follow-up(s), {duplicate_count} duplicate(s)."
        ),
    }


def send_gmail_reply(
    db: Session,
    *,
    user: User,
    organization_id: int,
    to_email: str,
    subject: str,
    body_text: str,
    thread_id: str | None = None,
    in_reply_to: str | None = None,
    transport: httpx.BaseTransport | None = None,
) -> dict[str, str | None]:
    """Send an explicitly approved support reply through the user's connected Gmail mailbox."""
    conn = get_or_create_connection(db, user, organization_id=organization_id)
    if conn.status != "connected":
        raise GmailAuthRevokedError(
            "Gmail is not connected. Connect Gmail with send permissions before sending."
        )

    scopes = set(conn.scopes or [])
    if "https://www.googleapis.com/auth/gmail.send" not in scopes:
        raise GmailOAuthError(
            "Connected Gmail session does not grant 'gmail.send' permission. Please reconnect Gmail."
        )

    token = ensure_valid_access_token(db, conn, transport=transport)
    msg = EmailMessage()
    clean_subject = subject.strip()
    if not clean_subject.lower().startswith("re:"):
        clean_subject = f"Re: {clean_subject}"
    msg["To"] = to_email.strip()
    if conn.google_email:
        msg["From"] = conn.google_email
    msg["Subject"] = clean_subject
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
        msg["References"] = in_reply_to
    msg.set_content(body_text)

    raw_b64 = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii").rstrip("=")
    payload_body: dict[str, Any] = {"raw": raw_b64}
    if thread_id:
        payload_body["threadId"] = thread_id

    resp = _http_request_with_retry(
        "POST",
        f"{GMAIL_API_BASE}/users/me/messages/send",
        headers={"Authorization": f"Bearer {token}"},
        json=payload_body,
        transport=transport,
    )
    if resp.status_code == 401:
        conn.token_expiry = utc_now() - timedelta(seconds=60)
        db.commit()
        token = ensure_valid_access_token(db, conn, transport=transport)
        resp = _http_request_with_retry(
            "POST",
            f"{GMAIL_API_BASE}/users/me/messages/send",
            headers={"Authorization": f"Bearer {token}"},
            json=payload_body,
            transport=transport,
        )
    if resp.status_code in (401, 403):
        raise GmailAuthRevokedError(
            "Gmail rejected the send request (authorization revoked or missing gmail.send scope)."
        )
    if resp.status_code != 200:
        raise GmailOAuthError(
            f"Gmail API failed to send reply ({resp.status_code}): {resp.text[:250]}"
        )

    data = resp.json()
    return {
        "gmail_message_id": str(data.get("id") or "") or None,
        "gmail_thread_id": str(data.get("threadId") or thread_id or "") or None,
    }


def run_background_gmail_sync(user_id: int, organization_id: int, max_messages: int = 20) -> None:
    """Execute Gmail sync inside an isolated database session for background tasks."""
    with SessionLocal() as db:
        user = db.query(User).filter(User.id == user_id).first()
        org = db.query(Organization).filter(Organization.id == organization_id).first()
        if user is None or org is None:
            return
        try:
            sync_gmail_messages(
                db,
                user=user,
                organization_id=org.id,
                max_messages=max_messages,
            )
        except Exception as exc:
            logger.warning("Background Gmail sync failed for user=%s: %s", user_id, exc)
            conn = db.query(GmailConnection).filter(GmailConnection.user_id == user_id).first()
            if conn is not None:
                conn.last_error = str(exc)[:500]
                db.commit()
