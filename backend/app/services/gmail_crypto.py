"""Symmetric OAuth token encryption and signed OAuth state helpers (Stage 3)."""

import base64
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import time

from cryptography.fernet import Fernet, InvalidToken

BACKEND_DIR = Path(__file__).resolve().parents[2]
LOCAL_KEY_PATH = BACKEND_DIR / ".mailpilot_fernet.key"


def _load_or_create_local_secret() -> bytes:
    """Resolve an encryption key from env or a gitignored local dev keyfile."""
    env_key = (os.getenv("GMAIL_TOKEN_ENCRYPTION_KEY") or "").strip()
    if env_key:
        raw = env_key.encode("utf-8")
        try:
            Fernet(raw)
            return raw
        except Exception:
            # Derive a valid 32-byte URL-safe base64 Fernet key from arbitrary secret text.
            digest = hashlib.sha256(raw).digest()
            return base64.urlsafe_b64encode(digest)

    if LOCAL_KEY_PATH.exists():
        stored = LOCAL_KEY_PATH.read_text(encoding="utf-8").strip()
        if stored:
            return stored.encode("utf-8")

    generated = Fernet.generate_key()
    try:
        LOCAL_KEY_PATH.write_text(generated.decode("utf-8"), encoding="utf-8")
    except OSError:
        # Read-only environments fall back deterministically to OAUTH_STATE_SECRET.
        fallback = (os.getenv("OAUTH_STATE_SECRET") or "mailpilot-dev-fallback-secret").encode("utf-8")
        return base64.urlsafe_b64encode(hashlib.sha256(fallback).digest())
    return generated


def get_fernet() -> Fernet:
    """Return a configured Fernet encryptor for Gmail OAuth tokens."""
    return Fernet(_load_or_create_local_secret())


def encrypt_secret(plaintext: str | None) -> str | None:
    """Encrypt an OAuth access/refresh token before storing in SQLite."""
    if not plaintext:
        return None
    token_bytes = get_fernet().encrypt(plaintext.encode("utf-8"))
    return token_bytes.decode("utf-8")


def decrypt_secret(ciphertext: str | None) -> str | None:
    """Decrypt a stored OAuth token; return None safely if missing or invalid."""
    if not ciphertext:
        return None
    try:
        plain = get_fernet().decrypt(ciphertext.encode("utf-8"))
        return plain.decode("utf-8")
    except (InvalidToken, ValueError, TypeError):
        return None


def _state_hmac_key() -> bytes:
    configured = (os.getenv("OAUTH_STATE_SECRET") or "").strip()
    if configured:
        return configured.encode("utf-8")
    return _load_or_create_local_secret()


def sign_oauth_state(
    *,
    user_id: int,
    organization_id: int,
    ttl_seconds: int = 600,
) -> str:
    """Create an HMAC-signed, time-bounded OAuth CSRF state token."""
    payload = {
        "uid": int(user_id),
        "oid": int(organization_id),
        "nonce": secrets.token_urlsafe(12),
        "exp": int(time.time()) + max(60, int(ttl_seconds)),
    }
    encoded = base64.urlsafe_b64encode(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    ).decode("ascii")
    sig = hmac.new(_state_hmac_key(), encoded.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{encoded}.{sig}"


def verify_oauth_state(state_token: str) -> dict[str, int | str] | None:
    """Verify signature and expiry on an OAuth callback state parameter."""
    if not state_token or "." not in state_token:
        return None
    encoded, provided_sig = state_token.rsplit(".", 1)
    expected_sig = hmac.new(
        _state_hmac_key(), encoded.encode("ascii"), hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(provided_sig, expected_sig):
        return None
    try:
        padding = "=" * (-len(encoded) % 4)
        raw_json = base64.urlsafe_b64decode(encoded + padding).decode("utf-8")
        data = json.loads(raw_json)
    except (ValueError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict) or int(data.get("exp", 0)) < int(time.time()):
        return None
    if "uid" not in data or "oid" not in data:
        return None
    return data
