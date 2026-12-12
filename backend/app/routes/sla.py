"""Controlled SLA time-simulator routes (+4 Hours / Reset) for hackathon demos (Stage 7)."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Organization, Ticket, User, UserSession
from app.schemas import SLASimulationRequest, SLASimulationResponse
from app.services.auth import get_current_context
from app.services.sla import (
    compute_simulated_urgency_view,
    compute_sla_state,
    format_ist,
    get_effective_now,
    get_simulation_offset_hours,
    load_settings_map,
)

router = APIRouter(prefix="/api/sla", tags=["SLA Simulator"])


def _build_simulation_summary(db: Session, org: Organization) -> SLASimulationResponse:
    offset_hours = get_simulation_offset_hours(org)
    effective_now = get_effective_now(org)
    settings_map = load_settings_map(db, organization_id=org.id)
    open_tickets = (
        db.query(Ticket)
        .filter(Ticket.organization_id == org.id, Ticket.status != "resolved")
        .all()
    )

    approaching_count = 0
    overdue_count = 0
    escalated_count = 0
    for ticket in open_tickets:
        state = compute_sla_state(ticket, settings_map, now=effective_now)
        if state.sla_status == "approaching":
            approaching_count += 1
        elif state.sla_status == "overdue":
            overdue_count += 1
        _, _, _, sim_escalated = compute_simulated_urgency_view(
            ticket, state, settings_map, simulation_active=(offset_hours > 0)
        )
        if sim_escalated:
            escalated_count += 1

    return SLASimulationResponse(
        simulation_active=offset_hours > 0,
        offset_hours=offset_hours,
        effective_now_utc=effective_now,
        effective_now_ist=format_ist(effective_now) or "",
        open_tickets_evaluated=len(open_tickets),
        approaching_count=approaching_count,
        overdue_count=overdue_count,
        escalated_count=escalated_count,
    )


@router.get("/simulation", response_model=SLASimulationResponse)
def get_sla_simulation_status(
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> SLASimulationResponse:
    """Return current SLA simulation clock state without mutating real timestamps."""
    _, _, active_org = ctx
    return _build_simulation_summary(db, active_org)


@router.post("/simulate", response_model=SLASimulationResponse)
def control_sla_simulation(
    payload: SLASimulationRequest,
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> SLASimulationResponse:
    """Advance the controlled SLA simulation clock (e.g. +4 Hours) or reset back to live time."""
    _, _, active_org = ctx
    cfg = dict(active_org.custom_config or {})
    if payload.reset:
        cfg["sla_sim_offset_hours"] = 0
    else:
        current = get_simulation_offset_hours(active_org)
        cfg["sla_sim_offset_hours"] = min(240, max(0, current + payload.advance_hours))
    active_org.custom_config = cfg
    db.commit()
    db.refresh(active_org)
    return _build_simulation_summary(db, active_org)
