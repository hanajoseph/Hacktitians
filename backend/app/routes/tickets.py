"""Ticket retrieval and workflow API routes."""

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, selectinload

from app.database import get_db, utc_now
from app.models import Activity, AuditLog, Email, Organization, Settings, Ticket, User, UserSession
from app.schemas import (
    AuditLogResponse,
    TicketDetailResponse,
    TicketGenerateReplyRequest,
    TicketMergeRequest,
    TicketReopenRequest,
    TicketResolveRequest,
    TicketSendReplyRequest,
    TicketSendReplyResponse,
    TicketSplitRequest,
    TicketSplitResponse,
    TicketStatusUpdateRequest,
    TicketSummaryResponse,
    TicketUpdateRequest,
)
from app.services.auth import get_current_context
from app.services.duplicate import normalize_subject
from app.services.extractor import extract_email_info
from app.services.reply_generator import generate_reply_draft
from app.services.sla import (
    apply_sla_escalation,
    as_utc,
    calculate_sla_deadline,
    compute_simulated_urgency_view,
    compute_sla_state,
    get_effective_now,
    get_simulation_offset_hours,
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


def _resolve_sim_context(
    db: Session | None,
    ticket: Ticket,
    org: Organization | None = None,
) -> tuple[int, any]:
    resolved_org = org
    if resolved_org is None and db is not None and ticket.organization_id is not None:
        resolved_org = (
            db.query(Organization).filter(Organization.id == ticket.organization_id).first()
        )
    offset_hours = get_simulation_offset_hours(resolved_org)
    effective_now = get_effective_now(resolved_org)
    return offset_hours, effective_now


def serialize_ticket_summary(
    ticket: Ticket,
    db: Session | None = None,
    *,
    settings_map: dict[str, Settings] | None = None,
    org: Organization | None = None,
) -> TicketSummaryResponse:
    """Serialize a Ticket ORM row with pure read-only live/simulated SLA & Why-This-Priority data."""
    resolved_map = (
        settings_map
        if settings_map is not None
        else load_settings_map(db, organization_id=ticket.organization_id)
    )
    offset_hours, effective_now = _resolve_sim_context(db, ticket, org=org)
    sla_state = compute_sla_state(ticket, resolved_map, now=effective_now)
    eff_urgency, eff_score, eff_factors, eff_escalated = compute_simulated_urgency_view(
        ticket, sla_state, resolved_map, simulation_active=(offset_hours > 0)
    )
    base = TicketSummaryResponse.model_validate(ticket)
    return base.model_copy(
        update={
            "urgency": eff_urgency,
            "urgency_score": eff_score,
            "urgency_factors": eff_factors,
            "is_escalated": eff_escalated,
            "sla_status": sla_state.sla_status,
            "sla_remaining_seconds": sla_state.remaining_seconds,
            "sla_remaining_text": sla_state.remaining_text,
            "sla_elapsed_seconds": sla_state.elapsed_seconds,
            "sla_total_seconds": sla_state.total_seconds,
            "sla_elapsed_percent": sla_state.elapsed_percent,
            "sla_deadline_ist": sla_state.deadline_ist,
            "created_at_ist": sla_state.created_at_ist,
            "resolved_at_ist": sla_state.resolved_at_ist,
            "simulation_active": offset_hours > 0,
            "simulation_offset_hours": offset_hours,
        }
    )


def serialize_ticket_detail(
    ticket: Ticket,
    db: Session | None = None,
    *,
    settings_map: dict[str, Settings] | None = None,
    org: Organization | None = None,
) -> TicketDetailResponse:
    """Serialize full Ticket details with read-only live/simulated SLA, emails, and activities."""
    resolved_map = (
        settings_map
        if settings_map is not None
        else load_settings_map(db, organization_id=ticket.organization_id)
    )
    offset_hours, effective_now = _resolve_sim_context(db, ticket, org=org)
    sla_state = compute_sla_state(ticket, resolved_map, now=effective_now)
    eff_urgency, eff_score, eff_factors, eff_escalated = compute_simulated_urgency_view(
        ticket, sla_state, resolved_map, simulation_active=(offset_hours > 0)
    )
    base = TicketDetailResponse.model_validate(ticket)
    audit_rows: list[AuditLog] = []
    if db is not None:
        audit_rows = (
            db.query(AuditLog)
            .filter(AuditLog.ticket_id == ticket.id)
            .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
            .all()
        )
    return base.model_copy(
        update={
            "urgency": eff_urgency,
            "urgency_score": eff_score,
            "urgency_factors": eff_factors,
            "is_escalated": eff_escalated,
            "sla_status": sla_state.sla_status,
            "sla_remaining_seconds": sla_state.remaining_seconds,
            "sla_remaining_text": sla_state.remaining_text,
            "sla_elapsed_seconds": sla_state.elapsed_seconds,
            "sla_total_seconds": sla_state.total_seconds,
            "sla_elapsed_percent": sla_state.elapsed_percent,
            "sla_deadline_ist": sla_state.deadline_ist,
            "created_at_ist": sla_state.created_at_ist,
            "resolved_at_ist": sla_state.resolved_at_ist,
            "simulation_active": offset_hours > 0,
            "simulation_offset_hours": offset_hours,
            "audit_logs": [AuditLogResponse.model_validate(a) for a in audit_rows],
        }
    )


def _next_ticket_number_in_tickets(db: Session) -> str:
    max_id = db.query(func.max(Ticket.id)).scalar() or 0
    return f"MP-{1001 + max_id}"


def _record_ticket_audit(
    db: Session,
    *,
    user_id: int | None,
    ticket: Ticket,
    action: str,
    field_name: str,
    previous_value: str | None,
    new_value: str | None,
    reason: str | None = None,
) -> None:
    if user_id is None:
        return
    db.add(
        AuditLog(
            user_id=user_id,
            organization_id=ticket.organization_id,
            entity_type="ticket",
            entity_id=ticket.id,
            ticket_id=ticket.id,
            action=action,
            field_name=field_name,
            previous_value=previous_value,
            new_value=new_value,
            reason=reason,
        )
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
    sentiment: str | None = Query(default=None),
    sla_status: str | None = Query(default=None),
    followup_min: int | None = Query(default=None, ge=0),
    q: str | None = Query(default=None),
    sort_by: str = Query(default="newest"),
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[TicketSummaryResponse]:
    """List support tickets for the active workspace with combined filtering and sorting."""
    _, _, active_org = ctx
    query = db.query(Ticket).filter(Ticket.organization_id == active_org.id)
    if ticket_status:
        query = query.filter(Ticket.status == ticket_status)
    if category:
        query = query.filter(Ticket.category == category)
    if urgency:
        query = query.filter(Ticket.urgency == urgency)
    if sentiment:
        query = query.filter(Ticket.sentiment == sentiment)
    if followup_min is not None:
        query = query.filter(Ticket.followup_count >= followup_min)
    if q and q.strip():
        for term in [t for t in q.strip().split() if t]:
            pattern = f"%{term}%"
            query = query.filter(
                or_(
                    Ticket.ticket_number.ilike(pattern),
                    Ticket.customer_email.ilike(pattern),
                    Ticket.customer_name.ilike(pattern),
                    Ticket.subject.ilike(pattern),
                    Ticket.summary.ilike(pattern),
                    Ticket.order_id.ilike(pattern),
                    Ticket.account_id.ilike(pattern),
                    Ticket.category.ilike(pattern),
                    Ticket.urgency.ilike(pattern),
                )
            )
    rows = query.order_by(Ticket.created_at.desc(), Ticket.id.desc()).all()
    settings_map = load_settings_map(db, organization_id=active_org.id)
    summaries = [
        serialize_ticket_summary(row, settings_map=settings_map, org=active_org)
        for row in rows
    ]

    if sla_status:
        summaries = [s for s in summaries if s.sla_status == sla_status]

    prio_rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    low_rank = {"low": 0, "medium": 1, "high": 2, "critical": 3}
    sent_rank = {"negative": 0, "neutral": 1, "positive": 2}
    sb = (sort_by or "newest").strip().lower()
    if sb == "priority_desc":
        summaries.sort(key=lambda s: (prio_rank.get(s.urgency, 4), -s.created_at.timestamp()))
    elif sb == "priority_asc":
        summaries.sort(key=lambda s: (low_rank.get(s.urgency, 4), -s.created_at.timestamp()))
    elif sb == "sla_nearest":
        summaries.sort(
            key=lambda s: (
                1 if s.sla_remaining_seconds is None else 0,
                s.sla_remaining_seconds if s.sla_remaining_seconds is not None else 10**9,
            )
        )
    elif sb == "oldest":
        summaries.sort(key=lambda s: (s.created_at.timestamp(), s.id))
    elif sb == "updated":
        summaries.sort(key=lambda s: (-s.updated_at.timestamp(), -s.id))
    elif sb == "sentiment_neg":
        summaries.sort(key=lambda s: (sent_rank.get(s.sentiment, 3), -s.created_at.timestamp()))
    elif sb == "followups":
        summaries.sort(key=lambda s: (-s.followup_count, -s.created_at.timestamp()))
    elif sb == "customer_az":
        summaries.sort(key=lambda s: (s.customer_name or s.customer_email).lower())
    elif sb == "customer_za":
        summaries.sort(key=lambda s: (s.customer_name or s.customer_email).lower(), reverse=True)

    return summaries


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
    user, _, active_org = ctx
    ticket = _get_ticket_or_404(db, ticket_id, active_org.id)
    prev = ticket.status
    _apply_status_transition(db, ticket, payload.status)
    if prev != payload.status:
        _record_ticket_audit(
            db,
            user_id=user.id,
            ticket=ticket,
            action="status_changed",
            field_name="status",
            previous_value=prev,
            new_value=payload.status,
            reason=payload.reason,
        )
    db.commit()
    return serialize_ticket_detail(_get_ticket_or_404(db, ticket_id, active_org.id), db, org=active_org)


@router.patch("/{ticket_id}", response_model=TicketDetailResponse)
def update_ticket(
    ticket_id: int,
    payload: TicketUpdateRequest,
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> TicketDetailResponse:
    """Edit ticket metadata, reply draft, internal notes, or workflow status with audit logging."""
    user, _, active_org = ctx
    ticket = _get_ticket_or_404(db, ticket_id, active_org.id)
    updates = payload.model_dump(exclude_unset=True)
    reason = updates.pop("reason", None)
    changed_fields: list[str] = []

    new_status = updates.pop("status", None)
    recalc_sla = False

    for field, value in updates.items():
        prev_val = getattr(ticket, field)
        is_explicit_override = (
            (field == "urgency" and value is not None and not ticket.manual_priority_override)
            or (field == "category" and value is not None and not ticket.manual_category_override)
        )
        if prev_val != value or is_explicit_override:
            setattr(ticket, field, value)
            if prev_val != value:
                changed_fields.append(field)
            if field == "subject" and value:
                ticket.normalized_subject = normalize_subject(value)
            if field in ("category", "urgency") and prev_val != value:
                recalc_sla = True
            if field == "urgency":
                ticket.manual_priority_override = True
                action = "manual_priority_override"
            elif field == "category":
                ticket.manual_category_override = True
                action = "manual_category_override"
            else:
                action = f"ticket_{field}_updated"
            prev_str = str(prev_val)[:200] if prev_val is not None else None
            new_str = str(value)[:200] if value is not None else None
            _record_ticket_audit(
                db,
                user_id=user.id,
                ticket=ticket,
                action=action,
                field_name=field,
                previous_value=prev_str,
                new_value=new_str,
                reason=reason,
            )

    if recalc_sla and ticket.status != "resolved":
        settings_map = load_settings_map(db, organization_id=active_org.id)
        ticket.sla_deadline = calculate_sla_deadline(
            ticket.created_at,
            ticket.category,
            ticket.urgency,
            settings_map,
        )

    if new_status is not None and new_status != ticket.status:
        prev_st = ticket.status
        _apply_status_transition(db, ticket, new_status)
        _record_ticket_audit(
            db,
            user_id=user.id,
            ticket=ticket,
            action="status_changed",
            field_name="status",
            previous_value=prev_st,
            new_value=new_status,
            reason=reason,
        )

    if changed_fields:
        ticket.updated_at = utc_now()
        db.add(
            Activity(
                user_id=user.id,
                organization_id=ticket.organization_id,
                ticket_id=ticket.id,
                activity_type="ticket_updated",
                description=(
                    f"Updated {ticket.ticket_number} fields: {', '.join(changed_fields)}."
                ),
            )
        )

    db.commit()
    return serialize_ticket_detail(_get_ticket_or_404(db, ticket_id, active_org.id), db, org=active_org)


@router.post("/{ticket_id}/evaluate-sla", response_model=TicketDetailResponse)
def evaluate_ticket_sla(
    ticket_id: int,
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> TicketDetailResponse:
    """Evaluate and persist live SLA 75%-elapsed / breach escalation on a single ticket."""
    _, _, active_org = ctx
    ticket = _get_ticket_or_404(db, ticket_id, active_org.id)
    settings_map = load_settings_map(db, organization_id=active_org.id)
    apply_sla_escalation(db, ticket, settings_map)
    return serialize_ticket_detail(_get_ticket_or_404(db, ticket_id, active_org.id), db, org=active_org)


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
    payload: TicketGenerateReplyRequest | None = Body(default=None),
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> TicketDetailResponse:
    """Generate and persist an evidence-grounded editable reply draft over full ticket history."""
    user, _, active_org = ctx
    ticket = _get_ticket_or_404(db, ticket_id, active_org.id)
    tone = payload.tone if payload else "professional"
    prev_draft = ticket.reply_draft
    draft = generate_reply_draft(
        ticket,
        emails=ticket.emails,
        organization=active_org,
        tone=tone,
    )
    ticket.reply_draft = draft
    ticket.updated_at = utc_now()
    if ticket.status == "new":
        ticket.status = "draft_ready"
    db.add(
        Activity(
            user_id=user.id,
            organization_id=ticket.organization_id,
            ticket_id=ticket.id,
            activity_type="reply_generated",
            description=f"Generated {tone} context-aware reply draft for {ticket.ticket_number}.",
        )
    )
    _record_ticket_audit(
        db,
        user_id=user.id,
        ticket=ticket,
        action="reply_draft_generated",
        field_name="reply_draft",
        previous_value=prev_draft[:160] if prev_draft else None,
        new_value=f"tone={tone}",
        reason=f"Generated safe draft from {len(ticket.emails)} message(s)",
    )
    db.commit()
    return serialize_ticket_detail(_get_ticket_or_404(db, ticket_id, active_org.id), db, org=active_org)


@router.post("/{ticket_id}/send-reply", response_model=TicketSendReplyResponse)
def send_ticket_reply_via_gmail(
    ticket_id: int,
    payload: TicketSendReplyRequest,
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> TicketSendReplyResponse:
    """Send an explicitly approved reply draft through the user's connected Gmail account."""
    if not payload.confirm_send:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit confirmation (confirm_send=true) is required before sending an email.",
        )
    from app.services.gmail_service import (
        GmailAuthRevokedError,
        GmailOAuthError,
        send_gmail_reply,
    )

    user, _, active_org = ctx
    ticket = _get_ticket_or_404(db, ticket_id, active_org.id)
    emails_sorted = sorted(list(ticket.emails or []), key=lambda e: e.received_at)
    latest_email = emails_sorted[-1] if emails_sorted else None
    thread_id = latest_email.gmail_thread_id if latest_email else None
    in_reply_to = latest_email.message_id if latest_email else None

    try:
        send_result = send_gmail_reply(
            db,
            user=user,
            organization_id=active_org.id,
            to_email=ticket.customer_email,
            subject=payload.subject or ticket.subject,
            body_text=payload.reply_text,
            thread_id=thread_id,
            in_reply_to=in_reply_to,
        )
    except GmailAuthRevokedError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except GmailOAuthError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    ticket.reply_draft = payload.reply_text
    ticket.updated_at = utc_now()
    if ticket.status in ("new", "draft_ready"):
        ticket.status = "ticket_created"
    db.add(
        Activity(
            user_id=user.id,
            organization_id=ticket.organization_id,
            ticket_id=ticket.id,
            activity_type="gmail_reply_sent",
            description=(
                f"Sent confirmed reply for {ticket.ticket_number} to {ticket.customer_email} via Gmail."
            ),
        )
    )
    _record_ticket_audit(
        db,
        user_id=user.id,
        ticket=ticket,
        action="gmail_reply_sent",
        field_name="reply_sent",
        previous_value=None,
        new_value=send_result.get("gmail_message_id") or ticket.customer_email,
        reason="Explicit user confirmation to send via Gmail",
    )
    db.commit()
    updated = _get_ticket_or_404(db, ticket_id, active_org.id)
    return TicketSendReplyResponse(
        sent=True,
        gmail_message_id=send_result.get("gmail_message_id"),
        gmail_thread_id=send_result.get("gmail_thread_id"),
        recipient_email=ticket.customer_email,
        detail=f"Reply sent to {ticket.customer_email} via Gmail.",
        ticket=serialize_ticket_detail(updated, db, org=active_org),
    )


@router.post("/{ticket_id}/merge", response_model=TicketDetailResponse)
def merge_tickets(
    ticket_id: int,
    payload: TicketMergeRequest,
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> TicketDetailResponse:
    """Merge a source ticket's email history into this target ticket with full audit logging."""
    user, _, active_org = ctx
    if payload.source_ticket_id == ticket_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot merge a ticket into itself.",
        )

    target = _get_ticket_or_404(db, ticket_id, active_org.id)
    source = _get_ticket_or_404(db, payload.source_ticket_id, active_org.id)

    moved_count = 0
    for em in list(source.emails):
        em.ticket = target
        moved_count += 1

    db.query(AuditLog).filter(AuditLog.ticket_id == source.id).update({"ticket_id": target.id})
    db.flush()
    db.expire(source, ["emails"])

    all_emails = (
        db.query(Email)
        .filter(Email.ticket_id == target.id)
        .order_by(Email.received_at.asc())
        .all()
    )
    target.followup_count = max(0, len(all_emails) - 1)
    earliest = as_utc(all_emails[0].received_at) if all_emails else as_utc(target.created_at)
    target_created = as_utc(target.created_at)
    if earliest and target_created and earliest < target_created:
        target.created_at = earliest

    # Never extend an existing SLA deadline during merge
    s_dl = as_utc(source.sla_deadline)
    t_dl = as_utc(target.sla_deadline)
    if s_dl and t_dl:
        target.sla_deadline = min(t_dl, s_dl)
    elif s_dl and not t_dl:
        target.sla_deadline = s_dl

    if source.internal_notes:
        prefix = f"[Merged from {source.ticket_number}]: {source.internal_notes}"
        target.internal_notes = (
            f"{target.internal_notes}\n{prefix}".strip() if target.internal_notes else prefix
        )

    target.updated_at = utc_now()
    source_number = source.ticket_number
    db.add(
        Activity(
            user_id=user.id,
            organization_id=active_org.id,
            ticket_id=target.id,
            activity_type="ticket_merged",
            description=(
                f"Merged {source_number} ({moved_count} email(s)) into {target.ticket_number}."
            ),
        )
    )
    _record_ticket_audit(
        db,
        user_id=user.id,
        ticket=target,
        action="ticket_merged",
        field_name="merged_ticket",
        previous_value=f"{source_number} ({moved_count} emails)",
        new_value=target.ticket_number,
        reason=payload.reason,
    )
    db.delete(source)
    db.commit()
    return serialize_ticket_detail(_get_ticket_or_404(db, target.id, active_org.id), db, org=active_org)


@router.post("/{ticket_id}/split", response_model=TicketSplitResponse)
def split_ticket(
    ticket_id: int,
    payload: TicketSplitRequest,
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> TicketSplitResponse:
    """Split selected email message(s) out of a ticket into a separate ticket with its own SLA."""
    user, _, active_org = ctx
    source = _get_ticket_or_404(db, ticket_id, active_org.id)
    split_id_set = set(payload.email_ids)
    source_emails = sorted(list(source.emails), key=lambda e: e.received_at)

    selected = [e for e in source_emails if e.id in split_id_set]
    remaining = [e for e in source_emails if e.id not in split_id_set]
    if len(selected) != len(split_id_set):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="One or more selected email IDs do not belong to this ticket.",
        )
    if not remaining:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot split all emails out of a ticket; at least one email must remain.",
        )

    lead_email = selected[0]
    extracted = extract_email_info(
        sender_name=lead_email.sender_name,
        sender_email=lead_email.sender_email,
        subject=payload.subject or lead_email.subject,
        body=lead_email.body,
        category=lead_email.category,
        industry=active_org.industry,
    )
    settings_map = load_settings_map(db, organization_id=active_org.id)
    new_created_at = as_utc(lead_email.received_at) or utc_now()
    new_sla = calculate_sla_deadline(
        new_created_at, lead_email.category, lead_email.urgency, settings_map
    )

    new_ticket = Ticket(
        user_id=user.id,
        organization_id=active_org.id,
        ticket_number=_next_ticket_number_in_tickets(db),
        customer_email=lead_email.sender_email,
        customer_name=lead_email.sender_name,
        subject=payload.subject.strip() if payload.subject and payload.subject.strip() else lead_email.subject,
        normalized_subject=normalize_subject(payload.subject or lead_email.subject),
        category=lead_email.category,
        urgency=lead_email.urgency,
        urgency_score=float((lead_email.reasoning_tags or {}).get("urgency_score") or 40.0),
        urgency_factors=(lead_email.reasoning_tags or {}).get("urgency_factors"),
        sentiment=lead_email.sentiment,
        summary=extracted.summary,
        requested_action=extracted.requested_action,
        order_id=extracted.order_id,
        account_id=extracted.account_id,
        phone=extracted.phone,
        status="new",
        created_at=new_created_at,
        updated_at=utc_now(),
        sla_deadline=new_sla,
        followup_count=max(0, len(selected) - 1),
    )
    db.add(new_ticket)
    db.flush()

    for em in selected:
        em.ticket_id = new_ticket.id

    source.followup_count = max(0, len(remaining) - 1)
    source.created_at = as_utc(remaining[0].received_at) or source.created_at
    source.updated_at = utc_now()

    db.add(
        Activity(
            user_id=user.id,
            organization_id=active_org.id,
            ticket_id=source.id,
            activity_type="ticket_split",
            description=(
                f"Split {len(selected)} email(s) from {source.ticket_number} into new ticket {new_ticket.ticket_number}."
            ),
        )
    )
    db.add(
        Activity(
            user_id=user.id,
            organization_id=active_org.id,
            ticket_id=new_ticket.id,
            activity_type="ticket_split",
            description=(
                f"Created {new_ticket.ticket_number} by splitting {len(selected)} email(s) from {source.ticket_number}."
            ),
        )
    )
    _record_ticket_audit(
        db,
        user_id=user.id,
        ticket=source,
        action="ticket_split",
        field_name="split_emails",
        previous_value=source.ticket_number,
        new_value=f"{new_ticket.ticket_number} ({len(selected)} emails)",
        reason=payload.reason,
    )
    _record_ticket_audit(
        db,
        user_id=user.id,
        ticket=new_ticket,
        action="ticket_split_created",
        field_name="source_ticket",
        previous_value=source.ticket_number,
        new_value=new_ticket.ticket_number,
        reason=payload.reason,
    )
    db.commit()

    return TicketSplitResponse(
        source_ticket=serialize_ticket_detail(_get_ticket_or_404(db, source.id, active_org.id), db, org=active_org),
        new_ticket=serialize_ticket_detail(_get_ticket_or_404(db, new_ticket.id, active_org.id), db, org=active_org),
    )
