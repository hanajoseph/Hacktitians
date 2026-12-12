"""Real-time analytics API routes scoped to the active organization."""

from collections import defaultdict
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Activity, Email, Organization, Ticket, User, UserSession
from app.routes.tickets import serialize_ticket_summary
from app.services.auth import get_current_context
from app.services.sla import IST, as_utc, compute_sla_state, format_ist, load_settings_map

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])

CATEGORY_LABELS = {
    "bug_report": "Bug Reports",
    "refund_request": "Refund Requests",
    "general_inquiry": "General Inquiries",
    "spam": "Spam",
}

URGENCY_LABELS = {
    "critical": "Critical",
    "high": "High",
    "medium": "Medium",
    "low": "Low",
}

SLA_LABELS = {
    "on_track": "On Track",
    "approaching": "Approaching Deadline",
    "overdue": "Overdue",
    "resolved": "Resolved",
    "no_sla": "No Active SLA",
}


def _compute_sla_compliance(tickets: list[Ticket], sla_states: list) -> float | None:
    tracked = 0
    compliant = 0
    for ticket, state in zip(tickets, sla_states):
        if ticket.category == "spam" or ticket.sla_deadline is None:
            continue
        tracked += 1
        deadline = as_utc(ticket.sla_deadline)
        if ticket.status == "resolved" and ticket.resolved_at is not None:
            if as_utc(ticket.resolved_at) <= deadline:
                compliant += 1
        elif state.sla_status != "overdue":
            compliant += 1
    if tracked == 0:
        return None
    return round((compliant / tracked) * 100.0, 1)


@router.get("/overview")
def analytics_overview(
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict:
    """Return live dashboard KPIs, volume trends, recent activity, and priority queues."""
    _, _, active_org = ctx
    now = datetime.now(timezone.utc)
    settings_map = load_settings_map(db, organization_id=active_org.id)
    emails = (
        db.query(Email)
        .filter(Email.organization_id == active_org.id)
        .order_by(Email.received_at.asc())
        .all()
    )
    tickets = (
        db.query(Ticket)
        .filter(Ticket.organization_id == active_org.id)
        .order_by(Ticket.created_at.desc(), Ticket.id.desc())
        .all()
    )

    sla_states = [compute_sla_state(t, settings_map, now=now) for t in tickets]

    open_tickets = sum(1 for t in tickets if t.status != "resolved")
    resolved_tickets = sum(1 for t in tickets if t.status == "resolved")
    critical_tickets = sum(
        1 for t in tickets if t.status != "resolved" and t.urgency == "critical"
    )
    overdue_tickets = sum(1 for s in sla_states if s.sla_status == "overdue")
    approaching_tickets = sum(1 for s in sla_states if s.sla_status == "approaching")

    resolution_durations = [
        (as_utc(t.resolved_at) - as_utc(t.created_at)).total_seconds() / 3600.0
        for t in tickets
        if t.status == "resolved" and t.resolved_at is not None and t.created_at is not None
    ]
    avg_resolution_hours = (
        round(sum(resolution_durations) / len(resolution_durations), 2)
        if resolution_durations
        else None
    )

    duplicates_prevented = (
        db.query(Activity)
        .filter(
            Activity.organization_id == active_org.id,
            Activity.activity_type == "duplicate_prevented",
        )
        .count()
    )
    merged_followups = sum(int(t.followup_count or 0) for t in tickets)
    sla_compliance_percent = _compute_sla_compliance(tickets, sla_states)

    daily_buckets: dict[str, dict[str, int]] = defaultdict(
        lambda: {"email_count": 0, "ticket_count": 0}
    )
    for em in emails:
        day_key = as_utc(em.received_at).astimezone(IST).strftime("%Y-%m-%d")
        daily_buckets[day_key]["email_count"] += 1
    for tk in tickets:
        day_key = as_utc(tk.created_at).astimezone(IST).strftime("%Y-%m-%d")
        daily_buckets[day_key]["ticket_count"] += 1

    daily_volume = [
        {"date": day, **counts} for day, counts in sorted(daily_buckets.items())
    ]

    recent_rows = (
        db.query(Activity)
        .filter(Activity.organization_id == active_org.id)
        .order_by(Activity.created_at.desc(), Activity.id.desc())
        .limit(8)
        .all()
    )
    recent_activity = [
        {
            "id": act.id,
            "ticket_id": act.ticket_id,
            "activity_type": act.activity_type,
            "description": act.description,
            "created_at": as_utc(act.created_at).isoformat(),
            "created_at_ist": format_ist(act.created_at),
        }
        for act in recent_rows
    ]

    critical_candidates = [
        t for t in tickets if t.status != "resolved" and t.urgency in ("critical", "high")
    ]
    critical_candidates.sort(
        key=lambda t: (0 if t.urgency == "critical" else 1, as_utc(t.created_at))
    )
    critical_priority_tickets = [
        serialize_ticket_summary(t, settings_map=settings_map).model_dump()
        for t in critical_candidates[:5]
    ]

    deadline_candidates = [
        t for t in tickets if t.status != "resolved" and t.sla_deadline is not None
    ]
    deadline_candidates.sort(key=lambda t: as_utc(t.sla_deadline))
    upcoming_sla_deadlines = [
        serialize_ticket_summary(t, settings_map=settings_map).model_dump()
        for t in deadline_candidates[:5]
    ]

    return {
        "total_emails": len(emails),
        "total_tickets": len(tickets),
        "open_tickets": open_tickets,
        "resolved_tickets": resolved_tickets,
        "critical_tickets": critical_tickets,
        "overdue_tickets": overdue_tickets,
        "approaching_tickets": approaching_tickets,
        "avg_resolution_hours": avg_resolution_hours,
        "duplicates_prevented": duplicates_prevented,
        "merged_followups": merged_followups,
        "sla_compliance_percent": sla_compliance_percent,
        "daily_volume": daily_volume,
        "recent_activity": recent_activity,
        "critical_priority_tickets": critical_priority_tickets,
        "upcoming_sla_deadlines": upcoming_sla_deadlines,
    }


@router.get("/categories")
def analytics_categories(
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Return email and ticket counts per classification category."""
    _, _, active_org = ctx
    emails = db.query(Email).filter(Email.organization_id == active_org.id).all()
    tickets = db.query(Ticket).filter(Ticket.organization_id == active_org.id).all()
    return [
        {
            "category": cat,
            "label": CATEGORY_LABELS[cat],
            "email_count": sum(1 for e in emails if e.category == cat),
            "ticket_count": sum(1 for t in tickets if t.category == cat),
        }
        for cat in ("bug_report", "refund_request", "general_inquiry", "spam")
    ]


@router.get("/urgency")
def analytics_urgency(
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Return ticket and email counts across urgency levels."""
    _, _, active_org = ctx
    emails = db.query(Email).filter(Email.organization_id == active_org.id).all()
    tickets = db.query(Ticket).filter(Ticket.organization_id == active_org.id).all()
    return [
        {
            "urgency": level,
            "label": URGENCY_LABELS[level],
            "ticket_count": sum(1 for t in tickets if t.urgency == level),
            "email_count": sum(1 for e in emails if e.urgency == level),
        }
        for level in ("critical", "high", "medium", "low")
    ]


@router.get("/sla")
def analytics_sla(
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict:
    """Return live SLA status distribution and overall compliance rate."""
    _, _, active_org = ctx
    now = datetime.now(timezone.utc)
    settings_map = load_settings_map(db, organization_id=active_org.id)
    tickets = db.query(Ticket).filter(Ticket.organization_id == active_org.id).all()
    sla_states = [compute_sla_state(t, settings_map, now=now) for t in tickets]

    distribution = [
        {
            "sla_status": status_key,
            "label": SLA_LABELS[status_key],
            "count": sum(1 for s in sla_states if s.sla_status == status_key),
        }
        for status_key in ("on_track", "approaching", "overdue", "resolved", "no_sla")
    ]
    return {
        "total_tickets": len(tickets),
        "sla_compliance_percent": _compute_sla_compliance(tickets, sla_states),
        "distribution": distribution,
    }
