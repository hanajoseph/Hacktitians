"""MailPilot Pulse incident & audit history API routes (Stage 8)."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db, utc_now
from app.models import Activity, AuditLog, Incident, Organization, Ticket, User, UserSession
from app.schemas import (
    AuditLogResponse,
    IncidentResponse,
    IncidentScanResponse,
    IncidentStatusUpdateRequest,
)
from app.services.auth import get_current_context
from app.services.outage_detector import detect_and_update_incidents, serialize_incident

router = APIRouter(tags=["Pulse & Audit"])


@router.get("/api/incidents", response_model=list[IncidentResponse])
def list_incidents(
    status_filter: str | None = Query(default=None, alias="status"),
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[IncidentResponse]:
    """List detected incident clusters scoped to the active workspace."""
    _, _, active_org = ctx
    query = db.query(Incident).filter(Incident.organization_id == active_org.id)
    if status_filter and status_filter != "all":
        query = query.filter(Incident.status == status_filter)
    rows = query.order_by(Incident.latest_detected_at.desc(), Incident.id.desc()).all()
    return [IncidentResponse.model_validate(serialize_incident(r, db)) for r in rows]


@router.post("/api/incidents/scan", response_model=IncidentScanResponse)
def scan_incidents(
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> IncidentScanResponse:
    """Run MailPilot Pulse clustering across the active workspace's tickets."""
    user, _, active_org = ctx
    incidents = detect_and_update_incidents(
        db, organization_id=active_org.id, user_id=user.id
    )
    serialized = [IncidentResponse.model_validate(serialize_incident(r, db)) for r in incidents]
    active_count = sum(1 for r in incidents if r.status in ("suspected", "under_review", "confirmed"))
    return IncidentScanResponse(
        scanned=True,
        total_incidents=len(serialized),
        active_incidents=active_count,
        incidents=serialized,
    )


@router.get("/api/incidents/{incident_id}", response_model=IncidentResponse)
def get_incident_detail(
    incident_id: int,
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> IncidentResponse:
    """Retrieve a single incident cluster and its supporting evidence tickets."""
    _, _, active_org = ctx
    inc = (
        db.query(Incident)
        .filter(Incident.id == incident_id, Incident.organization_id == active_org.id)
        .first()
    )
    if inc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Incident {incident_id} not found.",
        )
    return IncidentResponse.model_validate(serialize_incident(inc, db))


@router.patch("/api/incidents/{incident_id}/status", response_model=IncidentResponse)
def update_incident_status(
    incident_id: int,
    payload: IncidentStatusUpdateRequest,
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> IncidentResponse:
    """Confirm, mark under review, resolve, or reject a detected incident with audit trail."""
    user, _, active_org = ctx
    inc = (
        db.query(Incident)
        .filter(Incident.id == incident_id, Incident.organization_id == active_org.id)
        .first()
    )
    if inc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Incident {incident_id} not found.",
        )

    previous_status = inc.status
    if previous_status != payload.status:
        inc.status = payload.status
        inc.updated_at = utc_now()
        if payload.status == "confirmed":
            inc.summary = (
                f"Confirmed incident affecting {inc.affected_customer_count} distinct customers "
                f"across {len(inc.related_ticket_ids or [])} tickets."
            )
            inc.title = inc.title.replace("Suspected ", "Confirmed ", 1)
        elif payload.status == "resolved":
            inc.summary = (
                f"Resolved incident affecting {inc.affected_customer_count} distinct customers."
            )
        elif payload.status == "rejected":
            inc.summary = (
                f"Rejected suspected cluster ({inc.affected_customer_count} distinct customers); "
                "tickets remain independent."
            )
            # Clear incident link on tickets when cluster is rejected
            db.query(Ticket).filter(
                Ticket.organization_id == active_org.id,
                Ticket.incident_id == inc.id,
            ).update({"incident_id": None})

        db.add(
            AuditLog(
                user_id=user.id,
                organization_id=active_org.id,
                entity_type="incident",
                entity_id=inc.id,
                ticket_id=(inc.related_ticket_ids or [None])[0],
                action=f"incident_{payload.status}",
                field_name="status",
                previous_value=previous_status,
                new_value=payload.status,
                reason=payload.reason,
            )
        )
        db.add(
            Activity(
                user_id=user.id,
                organization_id=active_org.id,
                ticket_id=(inc.related_ticket_ids or [None])[0],
                activity_type=f"incident_{payload.status}",
                description=(
                    f"Incident #{inc.id} status changed {previous_status} -> {payload.status}"
                    + (f" ({payload.reason})" if payload.reason else ".")
                ),
            )
        )
        db.commit()
        db.refresh(inc)

    return IncidentResponse.model_validate(serialize_incident(inc, db))


@router.get("/api/audit-logs", response_model=list[AuditLogResponse])
def list_audit_logs(
    ticket_id: int | None = Query(default=None),
    email_id: int | None = Query(default=None),
    entity_type: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[AuditLogResponse]:
    """List structured human-correction audit history for the active workspace."""
    _, _, active_org = ctx
    query = db.query(AuditLog).filter(AuditLog.organization_id == active_org.id)
    if ticket_id is not None:
        query = query.filter(AuditLog.ticket_id == ticket_id)
    if email_id is not None:
        query = query.filter(AuditLog.email_id == email_id)
    if entity_type:
        query = query.filter(AuditLog.entity_type == entity_type)
    rows = query.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(limit).all()
    return [AuditLogResponse.model_validate(r) for r in rows]
