"""Deterministic information extraction service for MailPilot (TASK-07).

Extracts only information explicitly present in the email. Missing values are
always returned as None (never fabricated).
"""

from dataclasses import asdict, dataclass
import re
from typing import Any

ORDER_ID_RE = re.compile(
    r"\b((?:ORD|ORDER)[-#:\s]*(?:[A-Z]{1,4}[-_]?)?\d{3,10})\b",
    re.IGNORECASE,
)
ACCOUNT_ID_RE = re.compile(
    r"\b((?:ACC|ACCT|ACCOUNT)[-#:\s]*\d{3,10})\b",
    re.IGNORECASE,
)
# Match formatted phone numbers (with separators or leading +), or 10+ digits near phone cue
PHONE_CUED_RE = re.compile(
    r"(?:phone|mobile|call|tel|contact|reach\s+me\s+at)\s*[:#-]?\s*(\+?\d[\d\s().-]{8,16}\d)",
    re.IGNORECASE,
)
PHONE_FORMATTED_RE = re.compile(
    r"(?<!\w)(\+\d{1,3}[\s.-]?\(?\d{2,5}\)?[\s.-]?\d{3,5}[\s.-]?\d{3,5}|\(\d{3}\)\s*\d{3}[\s.-]\d{4}|\b\d{3}[-.]\d{3}[-.]\d{4}\b)"
)
ACTION_CUE_RE = re.compile(
    r"\b(?:please|kindly|could\s+you|can\s+you|need\s+you\s+to|requesting)\s+([^.!?\n]{6,110})",
    re.IGNORECASE,
)
SIGNATURE_NAME_RE = re.compile(
    r"(?:[Tt]hanks|[Tt]hank\s+you|[Rr]egards|[Bb]est|[Ss]incerely|[Cc]heers)[,!]?\s*\n+\s*([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})\b"
)
WHITESPACE_RE = re.compile(r"\s+")
APPOINTMENT_REF_RE = re.compile(r"\b((?:APT|APPT)[-#:\s]*\d{3,10})\b", re.IGNORECASE)
STUDENT_ID_RE = re.compile(r"\b((?:STU|REG)[-#:\s]*(?:\d{2,4}-)?\d{3,10})\b", re.IGNORECASE)
INCIDENT_REF_RE = re.compile(r"\b((?:INC|PRB|JIRA)[-#:\s]*\d{3,10})\b", re.IGNORECASE)
PAYMENT_REF_RE = re.compile(r"\b((?:PAY|TXN|INV)[-#:\s]*\d{3,12})\b", re.IGNORECASE)
DEPARTMENT_RE = re.compile(
    r"\b(Cardiology|Radiology|Orthopedics|Pediatrics|Billing\s+Desk|Pharmacy|Lab(?:oratory)?|Admissions|Examinations)\b",
    re.IGNORECASE,
)
ENVIRONMENT_RE = re.compile(r"\b(production|staging|sandbox|uat)\b", re.IGNORECASE)
COURSE_RE = re.compile(r"(?:course|program|semester)\s*[:#-]\s*([A-Za-z0-9\s\-]{3,40})", re.IGNORECASE)

NON_NAME_SIGNATURES = {
    "support",
    "team",
    "customer",
    "admin",
    "thanks",
    "regards",
    "best",
}


@dataclass(frozen=True)
class ExtractedInfo:
    """Structured information extracted from an inbound email."""

    sender_name: str | None
    sender_email: str
    order_id: str | None
    account_id: str | None
    phone: str | None
    summary: str
    requested_action: str | None
    industry_fields: dict[str, str] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize extracted details for JSON persistence without fabricating missing keys."""
        data = asdict(self)
        if not data.get("industry_fields"):
            data.pop("industry_fields", None)
        return data


def _normalize_identifier(raw: str, canonical_prefix: str) -> str:
    """Normalize IDs like 'Order #12345' -> 'ORDER-12345' or preserve ORD-12345."""
    cleaned = re.sub(r"[\s:#]+", "-", raw.strip().upper())
    cleaned = re.sub(r"-{2,}", "-", cleaned)
    # Prevent prose cue words ("order ORD-80808") from double-prefixing ("ORDER-ORD-80808")
    cleaned = re.sub(r"^(?:ORDER|ORD)-(?=ORD-)", "", cleaned)
    cleaned = re.sub(r"^(?:ACCOUNT|ACCT|ACC)-(?=ACC-|ACCT-|ACCOUNT-)", "", cleaned)
    # Preserve ORD- / ORDER- / ACC- / ACCOUNT- prefix style cleanly
    if cleaned.startswith(("ORD-", "ORDER-", "ACC-", "ACCOUNT-", "ACCT-")):
        return cleaned
    digits = re.sub(r"\D", "", cleaned)
    return f"{canonical_prefix}-{digits}" if digits else cleaned


def _extract_order_id(text: str) -> str | None:
    match = ORDER_ID_RE.search(text)
    if not match:
        return None
    return _normalize_identifier(match.group(1), "ORD")


def _extract_account_id(text: str) -> str | None:
    match = ACCOUNT_ID_RE.search(text)
    if not match:
        return None
    return _normalize_identifier(match.group(1), "ACC")


def _extract_phone(text: str) -> str | None:
    cued = PHONE_CUED_RE.search(text)
    candidate = cued.group(1).strip() if cued else None
    if candidate is None:
        formatted = PHONE_FORMATTED_RE.search(text)
        if formatted:
            candidate = formatted.group(1).strip()
    if not candidate:
        return None

    digits = re.sub(r"\D", "", candidate)
    if len(digits) < 10 or len(digits) > 15:
        return None
    return WHITESPACE_RE.sub(" ", candidate)


def _extract_sender_name(sender_name: str | None, body: str) -> str | None:
    if sender_name and sender_name.strip():
        return sender_name.strip()
    sig = SIGNATURE_NAME_RE.search(body or "")
    if sig:
        candidate = sig.group(1).strip()
        if candidate.lower() not in NON_NAME_SIGNATURES:
            return candidate
    return None


def _build_summary(subject: str, body: str) -> str:
    clean_subject = re.sub(r"^(?:\s*(?:re|fwd|fw)\s*:\s*)+", "", (subject or "").strip(), flags=re.I)
    clean_body = WHITESPACE_RE.sub(" ", (body or "").strip())
    first_sentence = re.split(r"(?<=[.!?])\s+", clean_body, maxsplit=1)[0] if clean_body else ""

    if clean_subject and first_sentence and clean_subject.lower() not in first_sentence.lower():
        combined = f"{clean_subject}: {first_sentence}"
    else:
        combined = first_sentence or clean_subject

    if len(combined) <= 160:
        return combined
    trimmed = combined[:157].rsplit(" ", 1)[0]
    return f"{trimmed}..."


def _infer_requested_action(text: str, category: str, order_id: str | None) -> str | None:
    if category == "spam":
        return "Review and discard unsolicited message (no action required)"

    cue = ACTION_CUE_RE.search(text)
    if cue:
        phrase = WHITESPACE_RE.sub(" ", cue.group(1)).strip(" ,;:-")
        if len(phrase) >= 6:
            return phrase[0].upper() + phrase[1:]

    if category == "refund_request":
        if order_id:
            return f"Verify eligibility and review refund request for {order_id}"
        return "Verify billing details and review refund request"
    if category == "bug_report":
        return "Investigate reported technical issue and share diagnostic update"
    if category == "general_inquiry":
        return "Provide requested information or account assistance"
    return None


def _extract_industry_fields(text: str, industry: str) -> dict[str, str] | None:
    """Extract industry-specific structured fields strictly when explicitly present."""
    fields: dict[str, str] = {}
    ind = (industry or "ecommerce").strip().lower()

    if ind == "healthcare":
        apt = APPOINTMENT_REF_RE.search(text)
        if apt:
            fields["appointment_ref"] = re.sub(r"[\s:#]+", "-", apt.group(1).strip().upper())
        dept = DEPARTMENT_RE.search(text)
        if dept:
            fields["department"] = WHITESPACE_RE.sub(" ", dept.group(1)).strip().title()
    elif ind == "education":
        stu = STUDENT_ID_RE.search(text)
        if stu:
            fields["student_id"] = re.sub(r"[\s:#]+", "-", stu.group(1).strip().upper())
        crs = COURSE_RE.search(text)
        if crs:
            fields["course"] = WHITESPACE_RE.sub(" ", crs.group(1)).strip(" ,;.")
    elif ind == "it":
        inc = INCIDENT_REF_RE.search(text)
        if inc:
            fields["incident_ref"] = re.sub(r"[\s:#]+", "-", inc.group(1).strip().upper())
        env = ENVIRONMENT_RE.search(text)
        if env:
            fields["environment"] = env.group(1).lower()
    else:
        pay = PAYMENT_REF_RE.search(text)
        if pay:
            fields["payment_ref"] = re.sub(r"[\s:#]+", "-", pay.group(1).strip().upper())
        inc = INCIDENT_REF_RE.search(text)
        if inc:
            fields["incident_ref"] = re.sub(r"[\s:#]+", "-", inc.group(1).strip().upper())

    return fields or None


def extract_email_info(
    *,
    sender_name: str | None,
    sender_email: str,
    subject: str,
    body: str,
    category: str = "general_inquiry",
    industry: str = "ecommerce",
) -> ExtractedInfo:
    """Extract customer identifiers, concise summary, and requested action safely."""
    combined_text = f"{subject or ''}\n{body or ''}"
    order_id = _extract_order_id(combined_text)
    account_id = _extract_account_id(combined_text)
    phone = _extract_phone(combined_text)
    resolved_name = _extract_sender_name(sender_name, body or "")
    summary = _build_summary(subject, body)
    requested_action = _infer_requested_action(combined_text, category, order_id)
    industry_fields = _extract_industry_fields(combined_text, industry)

    return ExtractedInfo(
        sender_name=resolved_name,
        sender_email=sender_email.strip(),
        order_id=order_id,
        account_id=account_id,
        phone=phone,
        summary=summary,
        requested_action=requested_action,
        industry_fields=industry_fields,
    )
