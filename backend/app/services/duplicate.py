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


def compute_dedup_key(sender_email: str, subject: str, body_hash: str) -> str:
    """Compute a stable fingerprint from sender, normalized subject, and body hash."""
    raw = f"{sender_email.strip().lower()}|{normalize_subject(subject)}|{body_hash}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def find_duplicate_email(
    db: Session,
    *,
    message_id: str | None,
    dedup_key: str,
) -> Email | None:
    """Find an existing email matching either message_id or deterministic dedup_key."""
    if message_id:
        by_msg_id = db.query(Email).filter(Email.message_id == message_id).first()
        if by_msg_id is not None:
            return by_msg_id
    return db.query(Email).filter(Email.dedup_key == dedup_key).first()
