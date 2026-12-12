"""Ticket retrieval and workflow API routes."""

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session, selectinload

from app.database import get_db, utc_now
from app.models import Activity, Organization, Settings, Ticket, User, UserSession
from app.schemas import (
    TicketDetailResponse,
    TicketReopenRequest,
    TicketResolveRequest,
    TicketStatusUpdateRequest,
    TicketSummaryResponse,
    TicketUpdateRequest,
)
from app.services.auth import get_current_context
from app.services.duplicate import normalize_subject
from app.services.reply_generator import generate_reply_draft
from app.services.sla import (
    as_utc,
    calculate_sla_deadline,
    compute_sla_state,
    load_settings_map,
)

router = APIRouter(prefix="/api/tickets", tags=["Tickets"])


def _get_ticket_or_404(db: Session, ticket_id: int, organization_id: int) -> Ticket:
    ticket = (
        db.query(Ticket)
        .options(selectinload(Ticket.emails), selectinload(Ticket.activities))
        .filter(Ticket.id == ticket_id, Ticket.organization_id == organization_id)
        .first()
    )
    if ticket is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Ticket {ticket_id} not found.",
        )
    return ticket


def serialize_ticket_summary(
    ticket: Ticket,
    db: Session | None = None,
    *,
    settings_map: dict[str, Settings] | None = None,
) -> TicketSummaryResponse:
    """Serialize a Ticket ORM row with pure read-only live SLA countdown & IST timestamps."""
    resolved_map = (
        settings_map
        if settings_map is not None
        else load_settings_map(db, organization_id=ticket.organization_id)
    )
    sla_state = compute_sla_state(ticket, resolved_map)
    base = TicketSummaryResponse.model_validate(ticket)
    return base.model_copy(
        update={
            "sla_status": sla_state.sla_status,
            "sla_remaining_seconds": sla_state.remaining_seconds,
            "sla_remaining_text": sla_state.remaining_text,
            "sla_deadline_ist": sla_state.deadline_ist,
            "created_at_ist": sla_state.created_at_ist,
            "resolved_at_ist": sla_state.resolved_at_ist,
        }
    )


def serialize_ticket_detail(
    ticket: Ticket,
    db: Session | None = None,
    *,
    settings_map: dict[str, Settings] | None = None,
) -> TicketDetailResponse:
    """Serialize full Ticket details with read-only live SLA state, emails, and activities."""
    resolved_map = (
        settings_map
        if settings_map is not None
        else load_settings_map(db, organization_id=ticket.organization_id)
    )
    sla_state = compute_sla_state(ticket, resolved_map)
    base = TicketDetailResponse.model_validate(ticket)
    return base.model_copy(
        update={
            "sla_status": sla_state.sla_status,
            "sla_remaining_seconds": sla_state.remaining_seconds,
            "sla_remaining_text": sla_state.remaining_text,
            "sla_deadline_ist": sla_state.deadline_ist,
            "created_at_ist": sla_state.created_at_ist,
            "resolved_at_ist": sla_state.resolved_at_ist,
        }
    )


def _apply_status_transition(
    db: Session,
    ticket: Ticket,
    new_status: str,
) -> None:
    """Apply workflow state transition, updating resolved_at, SLA deadline, and Activity."""
    previous_status = ticket.status
    now = utc_now()
    ticket.status = new_status
    ticket.updated_at = now

    if new_status == "resolved":
        if ticket.resolved_at is None:
            ticket.resolved_at = now
        activity_type = "ticket_resolved"
        desc = f"Resolved {ticket.ticket_number} (moved from {previous_status} to resolved)."
    elif previous_status == "resolved":
        ticket.resolved_at = None
        settings_map = load_settings_map(db, organization_id=ticket.organization_id)
        fresh_deadline = calculate_sla_deadline(
            now, ticket.category, ticket.urgency, settings_map
        )
        existing_deadline = as_utc(ticket.sla_deadline)
        if fresh_deadline is None:
            ticket.sla_deadline = None
        elif existing_deadline is None:
            ticket.sla_deadline = fresh_deadline
        else:
            ticket.sla_deadline = max(existing_deadline, fresh_deadline)
        activity_type = "ticket_reopened"
        desc = f"Reopened {ticket.ticket_number} to '{new_status}'."
    else:
        activity_type = "status_changed"
        desc = f"Moved {ticket.ticket_number} from '{previous_status}' to '{new_status}'."

    if previous_status != new_status:
        db.add(
            Activity(
                organization_id=ticket.organization_id,
                ticket_id=ticket.id,
                activity_type=activity_type,
                description=desc,
            )
        )


@router.get("", response_model=list[TicketSummaryResponse])
def list_tickets(
    ticket_status: str | None = Query(default=None, alias="status"),
    category: str | None = Query(default=None),
    urgency: str | None = Query(default=None),
    q: str | None = Query(default=None),
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[TicketSummaryResponse]:
    """List support tickets for the active organization ordered newest-first."""
    _, _, active_org = ctx
    query = db.query(Ticket).filter(Ticket.organization_id == active_org.id)
    if ticket_status:
        query = query.filter(Ticket.status == ticket_status)
    if category:
        query = query.filter(Ticket.category == category)
    if urgency:
        query = query.filter(Ticket.urgency == urgency)
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Ticket.ticket_number.ilike(pattern),
                Ticket.customer_email.ilike(pattern),
                Ticket.customer_name.ilike(pattern),
                Ticket.subject.ilike(pattern),
                Ticket.order_id.ilike(pattern),
                Ticket.account_id.ilike(pattern),
            )
        )
    rows = query.order_by(Ticket.created_at.desc(), Ticket.id.desc()).all()
    settings_map = load_settings_map(db, organization_id=active_org.id)
    return [serialize_ticket_summary(row, settings_map=settings_map) for row in rows]


@router.get("/{ticket_id}", response_model=TicketDetailResponse)
def get_ticket(
    ticket_id: int,
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> TicketDetailResponse:
    """Return full ticket details with chronological emails, activities, and SLA."""
    _, _, active_org = ctx
    ticket = _get_ticket_or_404(db, ticket_id, active_org.id)
    return serialize_ticket_detail(ticket, db)


@router.patch("/{ticket_id}/status", response_model=TicketDetailResponse)
def update_ticket_status(
    ticket_id: int,
    payload: TicketStatusUpdateRequest,
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> TicketDetailResponse:
    """Transition a ticket between New, Draft Ready, Ticket Created, and Resolved."""
    _, _, active_org = ctx
    ticket = _get_ticket_or_404(db, ticket_id, active_org.id)
    _apply_status_transition(db, ticket, payload.status)
    db.commit()
    return serialize_ticket_detail(_get_ticket_or_404(db, ticket_id, active_org.id), db)


@router.patch("/{ticket_id}", response_model=TicketDetailResponse)
def update_ticket(
    ticket_id: int,
    payload: TicketUpdateRequest,
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> TicketDetailResponse:
    """Edit ticket metadata, reply draft, internal notes, or workflow status."""
    _, _, active_org = ctx
    ticket = _get_ticket_or_404(db, ticket_id, active_org.id)
    updates = payload.model_dump(exclude_unset=True)
    changed_fields: list[str] = []

    new_status = updates.pop("status", None)
    recalc_sla = False

    for field, value in updates.items():
        if getattr(ticket, field) != value:
            setattr(ticket, field, value)
            changed_fields.append(field)
            if field == "subject" and value:
                ticket.normalized_subject = normalize_subject(value)
            if field in ("category", "urgency"):
                recalc_sla = True

    if recalc_sla and ticket.status != "resolved":
        settings_map = load_settings_map(db, organization_id=active_org.id)
        ticket.sla_deadline = calculate_sla_deadline(
            ticket.created_at,
            ticket.category,
            ticket.urgency,
            settings_map,
        )

    if new_status is not None and new_status != ticket.status:
        _apply_status_transition(db, ticket, new_status)

    if changed_fields:
        ticket.updated_at = utc_now()
        db.add(
            Activity(
                organization_id=ticket.organization_id,
                ticket_id=ticket.id,
                activity_type="ticket_updated",
                description=(
                    f"Updated {ticket.ticket_number} fields: {', '.join(changed_fields)}."
                ),
            )
        )

    db.commit()
    return serialize_ticket_detail(_get_ticket_or_404(db, ticket_id, active_org.id), db)


@router.post("/{ticket_id}/resolve", response_model=TicketDetailResponse)
def resolve_ticket(
    ticket_id: int,
    payload: TicketResolveRequest | None = Body(default=None),
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> TicketDetailResponse:
    """Resolve a ticket and stop its active SLA countdown."""
    _, _, active_org = ctx
    ticket = _get_ticket_or_404(db, ticket_id, active_org.id)
    if payload and payload.internal_notes is not None:
        ticket.internal_notes = payload.internal_notes
    _apply_status_transition(db, ticket, "resolved")
    db.commit()
    return serialize_ticket_detail(_get_ticket_or_404(db, ticket_id, active_org.id), db)


@router.post("/{ticket_id}/reopen", response_model=TicketDetailResponse)
def reopen_ticket(
    ticket_id: int,
    payload: TicketReopenRequest | None = Body(default=None),
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> TicketDetailResponse:
    """Reopen a resolved ticket to an active workflow state and restore SLA tracking."""
    _, _, active_org = ctx
    ticket = _get_ticket_or_404(db, ticket_id, active_org.id)
    if ticket.status != "resolved":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Ticket {ticket.ticket_number} is not resolved (current status: {ticket.status}).",
        )
    target = payload.status if payload else "ticket_created"
    _apply_status_transition(db, ticket, target)
    db.commit()
    return serialize_ticket_detail(_get_ticket_or_404(db, ticket_id, active_org.id), db)


@router.post("/{ticket_id}/generate-reply", response_model=TicketDetailResponse)
def generate_ticket_reply(
    ticket_id: int,
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> TicketDetailResponse:
    """Generate and persist a grounded editable reply draft for a ticket."""
    _, _, active_org = ctx
    ticket = _get_ticket_or_404(db, ticket_id, active_org.id)
    draft = generate_reply_draft(ticket)
    ticket.reply_draft = draft
    ticket.updated_at = utc_now()
    if ticket.status == "new":
        ticket.status = "draft_ready"
    db.add(
        Activity(
            organization_id=ticket.organization_id,
            ticket_id=ticket.id,
            activity_type="reply_generated",
            description=f"Generated context-aware reply draft for {ticket.ticket_number}.",
        )
    )
    db.commit()
    return serialize_ticket_detail(_get_ticket_or_404(db, ticket_id, active_org.id), db)
