"""Timezone-aware SLA deadline, dynamic countdown, and escalation engine (TASK-10)."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.models import Activity, Settings, Ticket
from app.services.sentiment import bump_urgency, max_urgency

UTC = timezone.utc
IST = ZoneInfo("Asia/Kolkata")

DEFAULT_POLICY_KEY_BY_CATEGORY = {
    "bug_report": "bug_report",
    "refund_request": "refund_request",
    "general_inquiry": "general_inquiry",
    "spam": "spam",
}


@dataclass(frozen=True)
class SLAState:
    """Computed SLA status and remaining time relative to current UTC time."""

    sla_status: str  # on_track | approaching | overdue | resolved | no_sla
    remaining_seconds: int | None
    remaining_text: str
    deadline_ist: str | None
    created_at_ist: str
    resolved_at_ist: str | None


def as_utc(dt: datetime | None) -> datetime | None:
    """Attach UTC tzinfo when SQLite returns a naive datetime."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def format_ist(dt: datetime | None) -> str | None:
    """Format a datetime as an ISO-8601 string in Asia/Kolkata (+05:30)."""
    utc_dt = as_utc(dt)
    if utc_dt is None:
        return None
    return utc_dt.astimezone(IST).isoformat()


def format_duration(total_seconds: int) -> str:
    """Format an absolute second count into a concise human-readable duration."""
    secs = max(0, int(total_seconds))
    days, rem = divmod(secs, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, _ = divmod(rem, 60)

    parts: list[str] = []
    if days:
        parts.append(f"{days}d")
    if hours:
        parts.append(f"{hours}h")
    if minutes or not parts:
        parts.append(f"{minutes}m")
    return " ".join(parts[:2])


def load_settings_map(
    db: Session,
    organization_id: int | None = None,
) -> dict[str, Settings]:
    """Load Settings rows keyed by policy category, scoped to org when specified."""
    query = db.query(Settings)
    if organization_id is not None:
        query = query.filter(Settings.organization_id == organization_id)
    rows = query.order_by(Settings.id.asc()).all()
    return {row.category: row for row in rows}


def resolve_policy_for_ticket(
    category: str,
    urgency: str,
    settings_map: dict[str, Settings],
) -> Settings | None:
    """Resolve the matching SLA policy row for a ticket category and urgency."""
    if category == "bug_report":
        if urgency == "critical" and "bug_report_critical" in settings_map:
            return settings_map["bug_report_critical"]
        if urgency == "high" and "bug_report_high" in settings_map:
            return settings_map["bug_report_high"]
        return settings_map.get("bug_report")
    key = DEFAULT_POLICY_KEY_BY_CATEGORY.get(category, "general_inquiry")
    return settings_map.get(key)


def calculate_sla_deadline(
    created_at: datetime,
    category: str,
    urgency: str,
    settings_map: dict[str, Settings],
) -> datetime | None:
    """Calculate UTC SLA deadline from creation timestamp and active policy."""
    if category == "spam":
        return None
    policy = resolve_policy_for_ticket(category, urgency, settings_map)
    if policy is None:
        default_hours = {"bug_report": 24, "refund_request": 24, "general_inquiry": 48}.get(
            category, 48
        )
        return as_utc(created_at) + timedelta(hours=default_hours)
    if policy.sla_hours <= 0:
        return None
    return as_utc(created_at) + timedelta(hours=policy.sla_hours)


def compute_sla_state(
    ticket: Ticket,
    settings_map: dict[str, Settings],
    *,
    now: datetime | None = None,
) -> SLAState:
    """Compute live SLA status and countdown from current time without storing static strings."""
    current_utc = as_utc(now) or datetime.now(UTC)
    created_ist = format_ist(ticket.created_at) or ""
    deadline_utc = as_utc(ticket.sla_deadline)
    deadline_ist = format_ist(deadline_utc)
    resolved_ist = format_ist(ticket.resolved_at)

    if ticket.status == "resolved" or ticket.resolved_at is not None:
        return SLAState(
            sla_status="resolved",
            remaining_seconds=0,
            remaining_text="Resolved",
            deadline_ist=deadline_ist,
            created_at_ist=created_ist,
            resolved_at_ist=resolved_ist,
        )

    if ticket.category == "spam" or deadline_utc is None:
        return SLAState(
            sla_status="no_sla",
            remaining_seconds=None,
            remaining_text="No active SLA",
            deadline_ist=None,
            created_at_ist=created_ist,
            resolved_at_ist=None,
        )

    policy = resolve_policy_for_ticket(ticket.category, ticket.urgency, settings_map)
    warning_minutes = policy.warning_minutes if policy is not None else 120

    delta_seconds = int((deadline_utc - current_utc).total_seconds())
    if delta_seconds <= 0:
        overdue_by = format_duration(abs(delta_seconds))
        return SLAState(
            sla_status="overdue",
            remaining_seconds=delta_seconds,
            remaining_text=f"Overdue by {overdue_by}" if delta_seconds < 0 else "Overdue (at deadline)",
            deadline_ist=deadline_ist,
            created_at_ist=created_ist,
            resolved_at_ist=None,
        )

    if delta_seconds <= warning_minutes * 60:
        return SLAState(
            sla_status="approaching",
            remaining_seconds=delta_seconds,
            remaining_text=f"{format_duration(delta_seconds)} left",
            deadline_ist=deadline_ist,
            created_at_ist=created_ist,
            resolved_at_ist=None,
        )

    return SLAState(
        sla_status="on_track",
        remaining_seconds=delta_seconds,
        remaining_text=f"{format_duration(delta_seconds)} left",
        deadline_ist=deadline_ist,
        created_at_ist=created_ist,
        resolved_at_ist=None,
    )


def apply_sla_escalation(
    db: Session,
    ticket: Ticket,
    settings_map: dict[str, Settings],
    *,
    now: datetime | None = None,
) -> SLAState:
    """Escalate priority automatically when an active ticket approaches or breaches SLA."""
    state = compute_sla_state(ticket, settings_map, now=now)
    if ticket.status == "resolved" or ticket.category == "spam":
        return state

    policy = resolve_policy_for_ticket(ticket.category, ticket.urgency, settings_map)
    if policy is None or not policy.auto_escalate:
        return state

    target_urgency = ticket.urgency
    if state.sla_status == "overdue":
        target_urgency = max_urgency(ticket.urgency, "high")
        if ticket.urgency == "high":
            target_urgency = "critical"
    elif state.sla_status == "approaching" and ticket.urgency in ("low", "medium"):
        target_urgency = bump_urgency(ticket.urgency, 1)

    if target_urgency != ticket.urgency:
        previous = ticket.urgency
        ticket.urgency = target_urgency
        db.add(
            Activity(
                organization_id=ticket.organization_id,
                ticket_id=ticket.id,
                activity_type="sla_escalated",
                description=(
                    f"SLA {state.sla_status}: escalated {ticket.ticket_number} "
                    f"urgency from {previous} to {target_urgency}."
                ),
            )
        )
        db.commit()
        db.refresh(ticket)
        state = compute_sla_state(ticket, settings_map, now=now)

    return state
