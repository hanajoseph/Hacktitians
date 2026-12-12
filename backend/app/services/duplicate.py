"""Duplicate detection, quote/signature cleaning, and stable identity hashing helpers (Stage 6)."""

import hashlib
import re

from sqlalchemy.orm import Session

from app.models import Email

PREFIX_RE = re.compile(r"^(?:\s*(?:re|fwd|fw)\s*:\s*)+", re.IGNORECASE)
WHITESPACE_RE = re.compile(r"\s+")

QUOTED_HEADER_RE = re.compile(
    r"^(?:on\s+.+wrote:\s*|-{3,}\s*original message\s*-{3,}|from:\s+.+|begin forwarded message:)\s*$",
    re.IGNORECASE,
)
SIGNATURE_DELIMITER_RE = re.compile(
    r"^(?:--\s*|___+|sent from my (?:iphone|ipad|android|samsung|galaxy|outlook).*)$",
    re.IGNORECASE,
)
SIGNOFF_RE = re.compile(
    r"^(?:thanks(?: & regards| and regards)?|thank you|regards|best regards|warm regards|best|sincerely|cheers)[,!.]?\s*$",
    re.IGNORECASE,
)


def normalize_subject(subject: str) -> str:
    """Strip common reply/forward prefixes and collapse whitespace."""
    cleaned = PREFIX_RE.sub("", subject.strip())
    return WHITESPACE_RE.sub(" ", cleaned).strip().lower()


def clean_email_body(body: str) -> str:
    """Strip quoted reply chains, mobile footers, and trailing signatures while keeping genuine updates."""
    raw = (body or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not raw:
        return ""

    lines = raw.split("\n")
    kept: list[str] = []
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if QUOTED_HEADER_RE.match(stripped) and idx > 0 and any(k.strip() for k in kept):
            break
        if stripped.startswith(">") and idx > 0 and any(k.strip() for k in kept):
            break
        if SIGNATURE_DELIMITER_RE.match(stripped) and any(k.strip() for k in kept):
            break
        if SIGNOFF_RE.match(stripped) and idx >= max(1, len(lines) - 5) and any(k.strip() for k in kept):
            break
        kept.append(line)

    cleaned = "\n".join(line.strip() for line in kept if not line.strip().startswith(">")).strip()
    if not cleaned:
        return WHITESPACE_RE.sub(" ", raw)
    return WHITESPACE_RE.sub(" ", cleaned)


def normalize_body(body: str) -> str:
    """Clean quoted replies/signatures, collapse whitespace, and lowercase for deterministic hashing."""
    return clean_email_body(body).lower()


def compute_body_hash(body: str) -> str:
    """Return SHA-256 hex digest of cleaned, normalized email body."""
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
    gmail_message_id: str | None = None,
    user_id: int | None = None,
) -> Email | None:
    """Find an existing email matching gmail_message_id, message_id, or dedup_key."""
    if gmail_message_id:
        qg = db.query(Email).filter(Email.gmail_message_id == gmail_message_id)
        if user_id is not None:
            qg = qg.filter(Email.user_id == user_id)
        elif organization_id is not None:
            qg = qg.filter(Email.organization_id == organization_id)
        by_gmail = qg.first()
        if by_gmail is not None:
            return by_gmail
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
