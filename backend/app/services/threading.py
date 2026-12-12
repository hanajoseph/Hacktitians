"""Context-aware email threading service using strict ID rules and TF-IDF cosine similarity (Stage 6)."""

from collections import Counter
from dataclasses import dataclass
import math
import re

from sqlalchemy.orm import Session, selectinload

from app.models import Settings, Ticket
from app.services.duplicate import PREFIX_RE, clean_email_body, normalize_subject

TOKEN_RE = re.compile(r"[a-z0-9]{2,}")
FOLLOWUP_TEXT_RE = re.compile(
    r"\b(?:follow(?:ing)?\s+up|still\s+waiting|still\s+not|again|update\s+on|any\s+update|any\s+news)\b",
    re.I,
)
REFUND_ESCALATION_RE = re.compile(
    r"\b(?:want\s+my\s+money\s+back|money\s+back|issue\s+a\s+refund|demand(?:ing)?\s+a?\s*refund|need\s+a\s+refund|refund\s+me)\b",
    re.I,
)
DISTINCT_INQUIRY_RE = re.compile(
    r"\b(?:how\s+to|documentation|pricing|plan\s+options|invite\s+seats|feature\s+suggestion|add\s+team\s+members)\b",
    re.I,
)
HASH_ORDER_FALLBACK_RE = re.compile(r"(?:^|\s)#(\d{3,10})\b")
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


def _tokenize_list(text: str) -> list[str]:
    return [t for t in TOKEN_RE.findall((text or "").lower()) if t not in STOPWORDS]


def _tokenize(text: str) -> set[str]:
    return set(_tokenize_list(text))


def _jaccard_similarity(tokens_a: set[str], tokens_b: set[str]) -> float:
    if not tokens_a or not tokens_b:
        return 0.0
    union = tokens_a | tokens_b
    if not union:
        return 0.0
    return len(tokens_a & tokens_b) / len(union)


def _canonical_order_num(raw_order_id: str | None) -> str | None:
    """Normalize ORDER-123 / ORD-123 / #123 to canonical digits/suffix for ID comparison."""
    if not raw_order_id:
        return None
    cleaned = re.sub(r"^(?:ORDER|ORD)[-_:\s#]*", "", raw_order_id.strip().upper())
    cleaned = cleaned.lstrip("#").strip()
    return cleaned or None


def extract_hash_order_fallback(subject: str, body: str) -> str | None:
    """Recognize standalone '#123' order syntax if explicit ORD-/ORDER- was not extracted."""
    m = HASH_ORDER_FALLBACK_RE.search(f"{subject}\n{body}")
    return f"ORDER-{m.group(1)}" if m else None


def tfidf_cosine_similarity(text_a: str, text_b: str, corpus_texts: list[str] | None = None) -> float:
    """Compute TF-IDF cosine similarity between two texts over optional workspace corpus."""
    tokens_a = _tokenize_list(text_a)
    tokens_b = _tokenize_list(text_b)
    if not tokens_a or not tokens_b:
        return 0.0

    docs = [tokens_a, tokens_b]
    for extra in corpus_texts or []:
        toks = _tokenize_list(extra)
        if toks:
            docs.append(toks)

    n_docs = len(docs)
    df: Counter[str] = Counter()
    for d in docs:
        df.update(set(d))

    tf_a = Counter(tokens_a)
    tf_b = Counter(tokens_b)
    vocab = set(tf_a.keys()) | set(tf_b.keys())

    vec_a: dict[str, float] = {}
    vec_b: dict[str, float] = {}
    for term in vocab:
        idf = math.log((1.0 + n_docs) / (1.0 + df[term])) + 1.0
        if term in tf_a:
            vec_a[term] = (1.0 + math.log(tf_a[term])) * idf
        if term in tf_b:
            vec_b[term] = (1.0 + math.log(tf_b[term])) * idf

    dot = sum(vec_a.get(t, 0.0) * vec_b.get(t, 0.0) for t in vocab)
    norm_a = math.sqrt(sum(v * v for v in vec_a.values()))
    norm_b = math.sqrt(sum(v * v for v in vec_b.values()))
    if norm_a <= 0.0 or norm_b <= 0.0:
        return 0.0
    return round(min(1.0, max(0.0, dot / (norm_a * norm_b))), 4)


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
    gmail_thread_id: str | None = None,
    corpus_texts: list[str] | None = None,
    is_latest_candidate: bool = True,
) -> tuple[float, list[str]]:
    """Compute an explainable [0.0, 1.0] issue-match score enforcing Rule A, Rule B, and Rule C."""
    cleaned_body = clean_email_body(body)
    eff_order_id = order_id or extract_hash_order_fallback(subject, cleaned_body)
    canon_incoming_ord = _canonical_order_num(eff_order_id)
    canon_ticket_ord = _canonical_order_num(ticket.order_id)

    # Rule C: Different order IDs must NEVER automatically merge (even same sender & text)
    if canon_incoming_ord and canon_ticket_ord and canon_incoming_ord != canon_ticket_ord:
        return 0.0, ["veto:conflicting_order_id"]

    # Conflicting explicit account IDs without matching order ID also veto merge
    if (
        account_id
        and ticket.account_id
        and account_id.upper() != ticket.account_id.upper()
        and not (canon_incoming_ord and canon_ticket_ord and canon_incoming_ord == canon_ticket_ord)
    ):
        return 0.0, ["veto:conflicting_account_id"]

    # Rule A: Same sender + matching order ID strongly merges into that ticket
    if canon_incoming_ord and canon_ticket_ord and canon_incoming_ord == canon_ticket_ord:
        return 0.92, [f"rule_a:matching_order_id:{ticket.order_id or eff_order_id}"]

    score = 0.0
    reasons: list[str] = []

    if account_id and ticket.account_id and account_id.upper() == ticket.account_id.upper():
        score += 0.25
        reasons.append(f"shared_account_id:{account_id.upper()}")

    # Rule B: Normalized subject similarity + TF-IDF cosine similarity across ticket history
    norm_incoming = normalize_subject(subject)
    norm_ticket = ticket.normalized_subject or normalize_subject(ticket.subject)
    if norm_incoming and norm_ticket and norm_incoming == norm_ticket:
        score += 0.38
        reasons.append("exact_normalized_subject")
    else:
        subj_sim = _jaccard_similarity(_tokenize(norm_incoming), _tokenize(norm_ticket))
        if subj_sim > 0.0:
            score += round(subj_sim * 0.34, 3)
            reasons.append(f"subject_similarity:{subj_sim:.2f}")

    history_parts = [norm_ticket, ticket.summary or ""]
    matching_gmail_thread = False
    for existing_email in ticket.emails:
        history_parts.append(existing_email.cleaned_body or existing_email.body or "")
        if gmail_thread_id and existing_email.gmail_thread_id == gmail_thread_id:
            matching_gmail_thread = True

    cosine_sim = tfidf_cosine_similarity(
        f"{norm_incoming} {cleaned_body}",
        " ".join(history_parts),
        corpus_texts=corpus_texts,
    )
    if cosine_sim > 0.0:
        score += round(cosine_sim * 0.55, 3)
        reasons.append(f"tfidf_cosine:{cosine_sim:.2f}")

    combined_text = f"{subject} {cleaned_body}".strip()
    has_prefix = bool(PREFIX_RE.match((subject or "").strip()))
    has_followup_phrase = bool(FOLLOWUP_TEXT_RE.search(combined_text))
    has_refund_demand = bool(REFUND_ESCALATION_RE.search(combined_text))
    is_distinct_routine = bool(DISTINCT_INQUIRY_RE.search(combined_text))

    if (has_prefix or has_followup_phrase) and score >= 0.12:
        score += 0.12
        reasons.append("followup_cue")

    if matching_gmail_thread and score >= 0.12:
        score += 0.08
        reasons.append("gmail_thread_corroboration")

    if category == ticket.category and score >= 0.12:
        score += 0.08
        reasons.append(f"same_category:{category}")

    if not canon_incoming_ord and is_latest_candidate and not is_distinct_routine:
        word_count = len(_tokenize_list(combined_text))
        if has_followup_phrase and word_count <= 12:
            score = max(score, 0.52)
            reasons.append("rule_b:short_followup_continuation")
        elif (
            has_refund_demand
            and ticket.category in ("refund_request", "bug_report", "general_inquiry")
            and (
                ticket.order_id is not None
                or "damaged" in f"{ticket.subject} {ticket.summary or ''}".lower()
            )
        ):
            score = max(score, 0.50)
            reasons.append("rule_b:unresolved_order_refund_escalation")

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
    gmail_thread_id: str | None = None,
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
    exact_sender_candidates = [
        t for t in candidates if t.customer_email.strip().lower() == normalized_sender
    ]
    if not exact_sender_candidates:
        return None

    corpus_texts = [
        f"{t.normalized_subject} {t.summary or ''} "
        + " ".join((e.cleaned_body or e.body or "") for e in t.emails)
        for t in exact_sender_candidates
    ]

    best_match: ThreadMatchResult | None = None
    for idx, ticket in enumerate(exact_sender_candidates):
        score, reasons = score_ticket_match(
            ticket,
            subject=subject,
            body=body,
            category=category,
            order_id=order_id,
            account_id=account_id,
            gmail_thread_id=gmail_thread_id,
            corpus_texts=corpus_texts,
            is_latest_candidate=(idx == 0),
        )
        if score >= active_threshold:
            if best_match is None or score > best_match.score:
                best_match = ThreadMatchResult(
                    ticket=ticket,
                    score=score,
                    reasons=reasons,
                )

    return best_match
