"""Timezone-aware SLA deadline, 75% escalation, dynamic countdown, and time simulator (Stage 7)."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.models import Activity, Organization, Settings, Ticket
from app.services.sentiment import URGENCY_ORDER, bump_urgency, max_urgency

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
    """Computed SLA status, elapsed metrics, escalation flag, and remaining countdown."""

    sla_status: str  # on_track | approaching | overdue | resolved | no_sla
    remaining_seconds: int | None
    remaining_text: str
    deadline_ist: str | None
    created_at_ist: str
    resolved_at_ist: str | None
    elapsed_seconds: int | None = None
    total_seconds: int | None = None
    elapsed_percent: float | None = None
    escalation_triggered: bool = False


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


def get_simulation_offset_hours(org: Organization | None) -> int:
    """Read controlled SLA simulation clock offset (0 when operating in live mode)."""
    if org is None or not isinstance(org.custom_config, dict):
        return 0
    try:
        val = int(org.custom_config.get("sla_sim_offset_hours") or 0)
        return max(0, min(val, 240))
    except (TypeError, ValueError):
        return 0


def get_effective_now(org: Organization | None = None, *, base_now: datetime | None = None) -> datetime:
    """Return current UTC timestamp shifted by controlled simulation offset when active."""
    anchor = as_utc(base_now) or datetime.now(UTC)
    offset = get_simulation_offset_hours(org)
    return anchor + timedelta(hours=offset) if offset > 0 else anchor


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
    """Calculate UTC SLA deadline from original email timestamp and active policy."""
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
    """Compute live SLA status, 75% escalation state, and countdown dynamically."""
    current_utc = as_utc(now) or datetime.now(UTC)
    created_utc = as_utc(ticket.created_at)
    created_ist = format_ist(created_utc) or ""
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
            elapsed_seconds=None,
            total_seconds=None,
            elapsed_percent=None,
            escalation_triggered=False,
        )

    if ticket.category == "spam" or deadline_utc is None or created_utc is None:
        return SLAState(
            sla_status="no_sla",
            remaining_seconds=None,
            remaining_text="No active SLA",
            deadline_ist=None,
            created_at_ist=created_ist,
            resolved_at_ist=None,
            elapsed_seconds=None,
            total_seconds=None,
            elapsed_percent=None,
            escalation_triggered=False,
        )

    policy = resolve_policy_for_ticket(ticket.category, ticket.urgency, settings_map)
    warning_minutes = policy.warning_minutes if policy is not None else 120

    total_seconds = max(1, int((deadline_utc - created_utc).total_seconds()))
    elapsed_seconds = max(0, int((current_utc - created_utc).total_seconds()))
    elapsed_percent = round((elapsed_seconds / total_seconds) * 100.0, 1)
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
            elapsed_seconds=elapsed_seconds,
            total_seconds=total_seconds,
            elapsed_percent=elapsed_percent,
            escalation_triggered=True,
        )

    if delta_seconds <= warning_minutes * 60 or elapsed_percent >= 75.0:
        return SLAState(
            sla_status="approaching",
            remaining_seconds=delta_seconds,
            remaining_text=f"{format_duration(delta_seconds)} left",
            deadline_ist=deadline_ist,
            created_at_ist=created_ist,
            resolved_at_ist=None,
            elapsed_seconds=elapsed_seconds,
            total_seconds=total_seconds,
            elapsed_percent=elapsed_percent,
            escalation_triggered=True,
        )

    return SLAState(
        sla_status="on_track",
        remaining_seconds=delta_seconds,
        remaining_text=f"{format_duration(delta_seconds)} left",
        deadline_ist=deadline_ist,
        created_at_ist=created_ist,
        resolved_at_ist=None,
        elapsed_seconds=elapsed_seconds,
        total_seconds=total_seconds,
        elapsed_percent=elapsed_percent,
        escalation_triggered=False,
    )


def compute_simulated_urgency_view(
    ticket: Ticket,
    sla_state: SLAState,
    settings_map: dict[str, Settings],
    *,
    simulation_active: bool = False,
) -> tuple[str, float, list[dict], bool]:
    """Compute non-destructive effective priority, score, and Why-This-Priority factors."""
    base_urgency = ticket.urgency
    base_score = float(ticket.urgency_score or 40.0)
    factors = list(ticket.urgency_factors or [])
    is_escalated = bool(ticket.is_escalated)

    if ticket.status == "resolved" or ticket.category == "spam":
        return base_urgency, base_score, factors, is_escalated

    policy = resolve_policy_for_ticket(ticket.category, ticket.urgency, settings_map)
    auto_esc = bool(policy.auto_escalate) if policy is not None else True

    eff_urgency = base_urgency
    eff_score = base_score

    if sla_state.sla_status == "overdue":
        if simulation_active:
            is_escalated = True
        eff_score = min(100.0, max(eff_score + 20.0, 88.0))
        factors.append(
            {
                "factor": f"SLA breached ({sla_state.remaining_text})",
                "impact": "+20",
            }
        )
        if simulation_active and auto_esc and not ticket.manual_priority_override:
            eff_urgency = max_urgency(eff_urgency, "high")
            if base_urgency == "high":
                eff_urgency = "critical"
    elif sla_state.sla_status == "approaching":
        if simulation_active:
            is_escalated = True
        eff_score = min(100.0, eff_score + 14.0)
        pct_text = (
            f"{sla_state.elapsed_percent:.0f}% SLA elapsed"
            if sla_state.elapsed_percent is not None
            else "Approaching SLA deadline"
        )
        factors.append(
            {
                "factor": f"{pct_text} · {sla_state.remaining_text}",
                "impact": "+14",
            }
        )
        if (
            simulation_active
            and auto_esc
            and not ticket.manual_priority_override
            and eff_urgency in ("low", "medium")
        ):
            eff_urgency = bump_urgency(eff_urgency, 1)

    if ticket.manual_priority_override:
        factors.append(
            {
                "factor": f"Manual priority override locked ({ticket.urgency})",
                "impact": "locked",
            }
        )

    return eff_urgency, round(eff_score, 1), factors, is_escalated


def apply_sla_escalation(
    db: Session,
    ticket: Ticket,
    settings_map: dict[str, Settings],
    *,
    now: datetime | None = None,
) -> SLAState:
    """Persist automatic SLA escalation at >=75% elapsed or breach, respecting manual priority overrides."""
    state = compute_sla_state(ticket, settings_map, now=now)
    if ticket.status == "resolved" or ticket.category == "spam":
        return state

    policy = resolve_policy_for_ticket(ticket.category, ticket.urgency, settings_map)
    if policy is None or not policy.auto_escalate:
        return state

    target_urgency = ticket.urgency
    if state.sla_status == "overdue":
        if not ticket.manual_priority_override:
            target_urgency = max_urgency(ticket.urgency, "high")
            if ticket.urgency == "high":
                target_urgency = "critical"
    elif state.sla_status == "approaching" and not ticket.manual_priority_override:
        if ticket.urgency in ("low", "medium"):
            target_urgency = bump_urgency(ticket.urgency, 1)

    changed = False
    if state.escalation_triggered and not ticket.is_escalated:
        ticket.is_escalated = True
        ticket.escalated_at = as_utc(now) or datetime.now(UTC)
        changed = True

    if target_urgency != ticket.urgency:
        previous = ticket.urgency
        ticket.urgency = target_urgency
        ticket.urgency_score = min(
            100.0,
            max(float(ticket.urgency_score or 45.0) + 15.0, 68.0 if target_urgency == "high" else 88.0),
        )
        existing_factors = list(ticket.urgency_factors or [])
        existing_factors.append(
            {
                "factor": f"Auto-escalated ({state.sla_status}: {state.remaining_text})",
                "impact": "+15",
            }
        )
        ticket.urgency_factors = existing_factors
        db.add(
            Activity(
                user_id=ticket.user_id,
                organization_id=ticket.organization_id,
                ticket_id=ticket.id,
                activity_type="sla_escalated",
                description=(
                    f"SLA {state.sla_status}: escalated {ticket.ticket_number} "
                    f"urgency from {previous} to {target_urgency}."
                ),
            )
        )
        changed = True

    if changed:
        db.commit()
        db.refresh(ticket)
        state = compute_sla_state(ticket, settings_map, now=now)

    return state
