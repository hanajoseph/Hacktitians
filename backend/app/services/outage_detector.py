"""MailPilot Pulse: Outage & recurring cross-customer incident detection (Stage 8)."""

from collections import Counter
from datetime import datetime
import re

from sqlalchemy.orm import Session

from app.database import utc_now
from app.models import Activity, AuditLog, Incident, Ticket
from app.services.sla import as_utc, format_ist
from app.services.threading import STOPWORDS, tfidf_cosine_similarity

INCIDENT_TOKEN_RE = re.compile(r"[a-z0-9]{3,}")
GENERIC_SUPPORT_WORDS = STOPWORDS | {
    "issue", "problem", "error", "help", "support", "ticket", "please",
    "urgent", "account", "order", "customer", "email", "team", "service",
    "unable", "cannot", "cant", "working", "broken", "failed", "failure",
}


def _extract_tokens(text: str) -> list[str]:
    return [
        t
        for t in INCIDENT_TOKEN_RE.findall((text or "").lower())
        if t not in STOPWORDS
    ]


def _issue_text(ticket: Ticket) -> str:
    return " ".join(
        part for part in (ticket.subject, ticket.summary, ticket.requested_action) if part
    )


def _similar_issue(text_a: str, text_b: str, corpus: list[str]) -> bool:
    """Return True if two ticket summaries describe a genuinely similar operational failure."""
    cos = tfidf_cosine_similarity(text_a, text_b, corpus_texts=corpus)
    if cos >= 0.24:
        return True
    toks_a = set(_extract_tokens(text_a)) - GENERIC_SUPPORT_WORDS
    toks_b = set(_extract_tokens(text_b)) - GENERIC_SUPPORT_WORDS
    shared = toks_a & toks_b
    if len(shared) >= 2:
        return True
    union = toks_a | toks_b
    if union and (len(shared) / len(union)) >= 0.25 and len(shared) >= 1:
        return True
    return False


def _top_common_keywords(tickets: list[Ticket], limit: int = 6) -> list[str]:
    counts: Counter[str] = Counter()
    for t in tickets:
        unique_toks = set(_extract_tokens(_issue_text(t)))
        for tok in unique_toks:
            counts[tok] += 1
    ranked = [
        word
        for word, cnt in counts.most_common()
        if cnt >= 2 and word not in GENERIC_SUPPORT_WORDS
    ]
    if not ranked:
        ranked = [word for word, cnt in counts.most_common() if cnt >= 2]
    return ranked[:limit]


def _derive_severity(tickets: list[Ticket], distinct_customer_count: int) -> str:
    if any(t.urgency == "critical" for t in tickets) or distinct_customer_count >= 5:
        return "critical"
    if any(t.urgency == "high" for t in tickets) or distinct_customer_count >= 3:
        return "high"
    return "medium"


def _build_evidence_summary(
    tickets: list[Ticket],
    distinct_customers: list[str],
    keywords: list[str],
    status: str,
) -> str:
    kw_text = ", ".join(keywords[:5]) if keywords else "similar complaint keywords"
    if status == "confirmed":
        return (
            f"Confirmed outage/incident affecting {len(distinct_customers)} distinct customers "
            f"across {len(tickets)} separate support tickets ({kw_text})."
        )
    if status == "resolved":
        return (
            f"Resolved incident affecting {len(distinct_customers)} distinct customers "
            f"across {len(tickets)} support tickets ({kw_text})."
        )
    if status == "rejected":
        return (
            f"Dismissed suspected cluster involving {len(distinct_customers)} distinct customers "
            f"across {len(tickets)} tickets ({kw_text})."
        )
    return (
        f"Suspected incident pattern (unconfirmed): {len(distinct_customers)} distinct customers "
        f"reported similar issues within 1 hour across {len(tickets)} separate tickets ({kw_text}). "
        "Review evidence before confirming an outage."
    )


def _build_incident_title(tickets: list[Ticket], keywords: list[str]) -> str:
    if keywords:
        label = " / ".join(word.capitalize() for word in keywords[:3])
        return f"Suspected {label} Issue Cluster"
    first_subj = (tickets[0].subject or "Recurring Support Issue").strip()
    return f"Suspected Cluster: {first_subj[:80]}"


def detect_and_update_incidents(
    db: Session,
    *,
    organization_id: int,
    user_id: int | None = None,
) -> list[Incident]:
    """Cluster non-spam tickets from >= 3 distinct customers within 1 hour into Incident records.

    Never merges individual customer tickets together, never counts duplicate/repeated emails
    from the same customer as distinct affected customers, and never labels a newly detected
    cluster as a confirmed outage without explicit human confirmation.
    """
    tickets = (
        db.query(Ticket)
        .filter(
            Ticket.organization_id == organization_id,
            Ticket.category != "spam",
        )
        .order_by(Ticket.created_at.asc(), Ticket.id.asc())
        .all()
    )
    if len(tickets) < 3:
        return (
            db.query(Incident)
            .filter(Incident.organization_id == organization_id)
            .order_by(Incident.latest_detected_at.desc(), Incident.id.desc())
            .all()
        )

    corpus = [_issue_text(t) for t in tickets]
    texts = {t.id: _issue_text(t) for t in tickets}
    times = {t.id: as_utc(t.created_at) or utc_now() for t in tickets}

    assigned_ids: set[int] = set()
    clusters: list[list[Ticket]] = []

    for idx, anchor in enumerate(tickets):
        if anchor.id in assigned_ids:
            continue
        anchor_time = times[anchor.id]
        group = [anchor]
        for cand in tickets[idx + 1 :]:
            if cand.id in assigned_ids:
                continue
            cand_time = times[cand.id]
            # Strictly within 1 hour (3600 seconds) window from anchor or group bounds
            if (cand_time - anchor_time).total_seconds() > 3600:
                break
            # Require compatible problem type or high text similarity
            if cand.category != anchor.category and not (
                cand.category in ("bug_report", "refund_request")
                and anchor.category in ("bug_report", "refund_request")
                and tfidf_cosine_similarity(texts[anchor.id], texts[cand.id], corpus) >= 0.35
            ):
                continue
            if any(_similar_issue(texts[member.id], texts[cand.id], corpus) for member in group):
                group.append(cand)

        distinct_emails = sorted(
            {t.customer_email.strip().lower() for t in group if t.customer_email}
        )
        if len(distinct_emails) >= 3:
            clusters.append(group)
            for t in group:
                assigned_ids.add(t.id)

    existing_incidents = (
        db.query(Incident)
        .filter(Incident.organization_id == organization_id)
        .order_by(Incident.id.asc())
        .all()
    )

    touched_incidents: list[Incident] = []
    for group in clusters:
        group_ticket_ids = [t.id for t in group]
        group_ticket_id_set = set(group_ticket_ids)
        distinct_customers = sorted(
            {t.customer_email.strip().lower() for t in group if t.customer_email}
        )
        keywords = _top_common_keywords(group)
        first_at = min(times[t.id] for t in group)
        latest_at = max(times[t.id] for t in group)
        severity = _derive_severity(group, len(distinct_customers))

        matched_inc: Incident | None = None
        for inc in existing_incidents:
            existing_tids = set(inc.related_ticket_ids or [])
            if len(existing_tids & group_ticket_id_set) >= 2:
                matched_inc = inc
                break

        if matched_inc is not None:
            if matched_inc.status == "rejected" and set(matched_inc.related_ticket_ids or []) >= group_ticket_id_set:
                touched_incidents.append(matched_inc)
                continue
            matched_inc.common_keywords = keywords
            matched_inc.affected_customer_count = len(distinct_customers)
            matched_inc.affected_customers = distinct_customers
            matched_inc.related_ticket_ids = group_ticket_ids
            matched_inc.severity = severity
            matched_inc.first_detected_at = first_at
            matched_inc.latest_detected_at = latest_at
            matched_inc.summary = _build_evidence_summary(
                group, distinct_customers, keywords, matched_inc.status
            )
            if matched_inc.status in ("suspected", "under_review"):
                matched_inc.title = _build_incident_title(group, keywords)
            for t in group:
                t.incident_id = matched_inc.id
            touched_incidents.append(matched_inc)
        else:
            inc = Incident(
                user_id=user_id,
                organization_id=organization_id,
                title=_build_incident_title(group, keywords),
                summary=_build_evidence_summary(
                    group, distinct_customers, keywords, "suspected"
                ),
                common_keywords=keywords,
                affected_customer_count=len(distinct_customers),
                affected_customers=distinct_customers,
                related_ticket_ids=group_ticket_ids,
                severity=severity,
                status="suspected",
                first_detected_at=first_at,
                latest_detected_at=latest_at,
            )
            db.add(inc)
            db.flush()
            existing_incidents.append(inc)
            for t in group:
                t.incident_id = inc.id
            db.add(
                Activity(
                    user_id=user_id,
                    organization_id=organization_id,
                    ticket_id=group[0].id,
                    activity_type="incident_detected",
                    description=(
                        f"MailPilot Pulse flagged suspected incident #{inc.id}: "
                        f"{len(distinct_customers)} distinct customers affected within 1 hour."
                    ),
                )
            )
            if user_id is not None:
                db.add(
                    AuditLog(
                        user_id=user_id,
                        organization_id=organization_id,
                        entity_type="incident",
                        entity_id=inc.id,
                        ticket_id=group[0].id,
                        action="incident_suspected",
                        field_name="status",
                        previous_value=None,
                        new_value="suspected",
                        reason=f"Auto-clustered {len(distinct_customers)} distinct customers within 1h",
                    )
                )
            touched_incidents.append(inc)

    db.commit()
    return (
        db.query(Incident)
        .filter(Incident.organization_id == organization_id)
        .order_by(Incident.latest_detected_at.desc(), Incident.id.desc())
        .all()
    )


def serialize_incident(inc: Incident, db: Session) -> dict:
    """Serialize an Incident row along with its non-merged supporting ticket summaries."""
    ticket_ids = [int(tid) for tid in (inc.related_ticket_ids or [])]
    related_tickets: list[dict] = []
    if ticket_ids:
        rows = (
            db.query(Ticket)
            .filter(
                Ticket.organization_id == inc.organization_id,
                Ticket.id.in_(ticket_ids),
            )
            .order_by(Ticket.created_at.asc())
            .all()
        )
        related_tickets = [
            {
                "id": t.id,
                "ticket_number": t.ticket_number,
                "customer_email": t.customer_email,
                "customer_name": t.customer_name,
                "subject": t.subject,
                "category": t.category,
                "urgency": t.urgency,
                "status": t.status,
                "created_at": as_utc(t.created_at).isoformat(),
                "created_at_ist": format_ist(t.created_at),
            }
            for t in rows
        ]

    return {
        "id": inc.id,
        "title": inc.title,
        "summary": inc.summary,
        "common_keywords": list(inc.common_keywords or []),
        "affected_customer_count": inc.affected_customer_count,
        "affected_customers": list(inc.affected_customers or []),
        "related_ticket_ids": ticket_ids,
        "related_tickets": related_tickets,
        "severity": inc.severity,
        "status": inc.status,
        "first_detected_at": as_utc(inc.first_detected_at).isoformat(),
        "first_detected_at_ist": format_ist(inc.first_detected_at),
        "latest_detected_at": as_utc(inc.latest_detected_at).isoformat(),
        "latest_detected_at_ist": format_ist(inc.latest_detected_at),
    }
