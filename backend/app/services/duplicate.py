"""Duplicate detection and stable identity hashing helpers."""

import hashlib
import re

from sqlalchemy.orm import Session

from app.models import Email

PREFIX_RE = re.compile(r"^(?:\s*(?:re|fwd|fw)\s*:\s*)+", re.IGNORECASE)
WHITESPACE_RE = re.compile(r"\s+")


def normalize_subject(subject: str) -> str:
    """Strip common reply/forward prefixes and collapse whitespace."""
    cleaned = PREFIX_RE.sub("", subject.strip())
    return WHITESPACE_RE.sub(" ", cleaned).strip().lower()


def normalize_body(body: str) -> str:
    """Normalize whitespace and casing for deterministic body hashing."""
    return WHITESPACE_RE.sub(" ", body.strip()).lower()


def compute_body_hash(body: str) -> str:
    """Return SHA-256 hex digest of normalized email body."""
    return hashlib.sha256(normalize_body(body).encode("utf-8")).hexdigest()


def compute_dedup_key(
    sender_email: str,
    subject: str,
    body_hash: str,
    *,
    organization_id: int | None = None,
) -> str:
    """Compute a stable fingerprint scoped by organization when provided."""
    org_prefix = f"{organization_id}|" if organization_id is not None else ""
    raw = f"{org_prefix}{sender_email.strip().lower()}|{normalize_subject(subject)}|{body_hash}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def find_duplicate_email(
    db: Session,
    *,
    message_id: str | None,
    dedup_key: str,
    organization_id: int | None = None,
) -> Email | None:
    """Find an existing email matching message_id or dedup_key within the organization."""
    if message_id:
        q = db.query(Email).filter(Email.message_id == message_id)
        if organization_id is not None:
            q = q.filter(Email.organization_id == organization_id)
        by_msg_id = q.first()
        if by_msg_id is not None:
            return by_msg_id
    q2 = db.query(Email).filter(Email.dedup_key == dedup_key)
    if organization_id is not None:
        q2 = q2.filter(Email.organization_id == organization_id)
    return q2.first()
