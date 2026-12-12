"""Context-aware email threading service for MailPilot (TASK-09)."""

from dataclasses import dataclass
import re

from sqlalchemy.orm import Session, selectinload

from app.models import Settings, Ticket
from app.services.duplicate import PREFIX_RE, normalize_subject

TOKEN_RE = re.compile(r"[a-z0-9]{2,}")
FOLLOWUP_TEXT_RE = re.compile(
    r"\b(?:follow(?:ing)?\s+up|still\s+waiting|still\s+not|again|update\s+on|any\s+news)\b",
    re.I,
)
STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "have", "has", "was", "were",
    "are", "but", "not", "you", "your", "our", "from", "into", "about", "please",
    "hello", "hi", "dear", "thanks", "thank", "regards", "help", "can", "could",
    "would", "will", "just", "still", "been", "they", "them", "when", "what",
    "which", "there", "here", "all", "any", "get", "got", "had", "did", "does",
}


@dataclass(frozen=True)
class ThreadMatchResult:
    """Best candidate ticket and explainable matching score breakdown."""

    ticket: Ticket
    score: float
    reasons: list[str]


def _tokenize(text: str) -> set[str]:
    tokens = set(TOKEN_RE.findall((text or "").lower()))
    return {t for t in tokens if t not in STOPWORDS}


def _jaccard_similarity(tokens_a: set[str], tokens_b: set[str]) -> float:
    if not tokens_a or not tokens_b:
        return 0.0
    union = tokens_a | tokens_b
    if not union:
        return 0.0
    return len(tokens_a & tokens_b) / len(union)


def _overlap_coefficient(tokens_a: set[str], tokens_b: set[str]) -> float:
    if not tokens_a or not tokens_b:
        return 0.0
    return len(tokens_a & tokens_b) / min(len(tokens_a), len(tokens_b))


def get_thread_similarity_threshold(
    db: Session,
    organization_id: int | None = None,
    default: float = 0.45,
) -> float:
    """Read configurable thread similarity threshold from Settings."""
    query = db.query(Settings)
    if organization_id is not None:
        query = query.filter(Settings.organization_id == organization_id)
    row = query.order_by(Settings.id.asc()).first()
    if row is None or row.thread_similarity_threshold is None:
        return default
    return float(row.thread_similarity_threshold)


def score_ticket_match(
    ticket: Ticket,
    *,
    subject: str,
    body: str,
    category: str,
    order_id: str | None,
    account_id: str | None,
) -> tuple[float, list[str]]:
    """Compute a conservative [0.0, 1.0] match score between an email and an existing ticket."""
    # Conflicting explicit order IDs from the same customer must not merge
    if order_id and ticket.order_id and order_id.upper() != ticket.order_id.upper():
        return 0.0, ["veto:conflicting_order_id"]

    # Conflicting account IDs without a matching order_id must not merge
    if (
        account_id
        and ticket.account_id
        and account_id.upper() != ticket.account_id.upper()
        and not (order_id and ticket.order_id and order_id.upper() == ticket.order_id.upper())
    ):
        return 0.0, ["veto:conflicting_account_id"]

    score = 0.0
    reasons: list[str] = []

    # 1. Explicit identifier match
    if order_id and ticket.order_id and order_id.upper() == ticket.order_id.upper():
        score += 0.55
        reasons.append(f"shared_order_id:{order_id.upper()}")

    if account_id and ticket.account_id and account_id.upper() == ticket.account_id.upper():
        score += 0.22
        reasons.append(f"shared_account_id:{account_id.upper()}")

    # 2. Normalized subject similarity
    norm_incoming = normalize_subject(subject)
    norm_ticket = ticket.normalized_subject or normalize_subject(ticket.subject)
    if norm_incoming and norm_ticket and norm_incoming == norm_ticket:
        score += 0.38
        reasons.append("exact_normalized_subject")
    else:
        subj_sim = _jaccard_similarity(_tokenize(norm_incoming), _tokenize(norm_ticket))
        if subj_sim > 0.0:
            subj_points = round(subj_sim * 0.35, 3)
            score += subj_points
            reasons.append(f"subject_similarity:{subj_sim:.2f}")

    # 3. Contextual body + ticket history similarity
    incoming_tokens = _tokenize(f"{norm_incoming} {body}")
    history_parts = [norm_ticket, ticket.summary or ""]
    for existing_email in ticket.emails:
        history_parts.append(existing_email.body or "")
    ticket_tokens = _tokenize(" ".join(history_parts))

    ctx_jaccard = _jaccard_similarity(incoming_tokens, ticket_tokens)
    ctx_overlap = _overlap_coefficient(incoming_tokens, ticket_tokens)
    ctx_blend = (0.5 * ctx_jaccard) + (0.5 * ctx_overlap)
    if ctx_blend > 0.0:
        ctx_points = round(ctx_blend * 0.38, 3)
        score += ctx_points
        reasons.append(f"context_similarity:{ctx_blend:.2f}")

    # 4. Reply/follow-up cue only reinforces when topic or ID overlap already exists
    has_prefix = bool(PREFIX_RE.match((subject or "").strip()))
    has_followup_phrase = bool(FOLLOWUP_TEXT_RE.search(f"{subject} {body}"))
    if (has_prefix or has_followup_phrase) and score >= 0.15:
        score += 0.10
        reasons.append("followup_cue")

    # 5. Same category alignment bonus when evidence already overlaps
    if category == ticket.category and score >= 0.15:
        score += 0.08
        reasons.append(f"same_category:{category}")

    final_score = round(min(1.0, score), 3)
    return final_score, reasons


def find_matching_ticket(
    db: Session,
    *,
    sender_email: str,
    subject: str,
    body: str,
    category: str,
    order_id: str | None,
    account_id: str | None,
    organization_id: int | None = None,
    threshold: float | None = None,
) -> ThreadMatchResult | None:
    """Find the best same-customer open ticket exceeding the similarity threshold."""
    if category == "spam":
        return None

    normalized_sender = sender_email.strip().lower()
    active_threshold = (
        threshold
        if threshold is not None
        else get_thread_similarity_threshold(db, organization_id=organization_id)
    )

    query = db.query(Ticket).options(selectinload(Ticket.emails)).filter(
        Ticket.customer_email.ilike(normalized_sender),
        Ticket.status != "resolved",
        Ticket.category != "spam",
    )
    if organization_id is not None:
        query = query.filter(Ticket.organization_id == organization_id)

    candidates = query.order_by(Ticket.updated_at.desc(), Ticket.id.desc()).all()

    # Filter strictly in Python on exact lowercased email in case DB collation/wildcards differ
    exact_sender_candidates = [
        t for t in candidates if t.customer_email.strip().lower() == normalized_sender
    ]

    best_match: ThreadMatchResult | None = None
    for ticket in exact_sender_candidates:
        score, reasons = score_ticket_match(
            ticket,
            subject=subject,
            body=body,
            category=category,
            order_id=order_id,
            account_id=account_id,
        )
        if score >= active_threshold:
            if best_match is None or score > best_match.score:
                best_match = ThreadMatchResult(
                    ticket=ticket,
                    score=score,
                    reasons=reasons,
                )

    return best_match
