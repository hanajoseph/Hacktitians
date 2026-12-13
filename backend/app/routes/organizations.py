"""Workspace and profile routes with strict private-user isolation."""

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Email, GmailConnection, Organization, Ticket, User, UserSession
from app.schemas import (
    OrganizationResponse,
    OrganizationSwitchRequest,
    OrganizationUpdateRequest,
    UserResponse,
)
from app.services.auth import (
    get_current_context,
    require_roles,
    require_workspace_owner_or_admin,
)
from app.services.reevaluate import reevaluate_emails_for_workspace
from app.services.sla import as_utc, format_ist

router = APIRouter(tags=["Organizations & Team"])


@router.get("/api/organizations", response_model=list[OrganizationResponse])
def list_organizations(
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[OrganizationResponse]:
    """List workspaces visible to the signed-in user without leaking other users' private workspaces."""
    user, _, active_org = ctx
    if user.role == "administrator" and not active_org.is_personal:
        rows = (
            db.query(Organization)
            .filter(
                or_(
                    Organization.owner_user_id == user.id,
                    Organization.id == active_org.id,
                    (Organization.is_personal.is_(False) & Organization.owner_user_id.is_(None)),
                )
            )
            .order_by(Organization.id.asc())
            .all()
        )
        return [OrganizationResponse.model_validate(r) for r in rows]
    return [OrganizationResponse.model_validate(active_org)]


@router.post("/api/organizations/switch", response_model=OrganizationResponse)
def switch_organization(
    payload: OrganizationSwitchRequest,
    ctx: tuple[User, UserSession, Organization] = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> OrganizationResponse:
    """Switch active workspace (blocked for another user's private personal workspace)."""
    user, session_row, _ = ctx
    target_org = (
        db.query(Organization).filter(Organization.id == payload.organization_id).first()
    )
    if target_org is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Organization {payload.organization_id} not found.",
        )
    if target_org.is_personal and target_org.owner_user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot switch into another user's private workspace.",
        )
    if target_org.owner_user_id is not None and target_org.owner_user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot switch into another user's organization.",
        )
    session_row.active_organization_id = target_org.id
    db.commit()
    return OrganizationResponse.model_validate(target_org)


@router.patch("/api/organizations/current", response_model=OrganizationResponse)
def update_current_organization(
    payload: OrganizationUpdateRequest,
    ctx: tuple[User, UserSession, Organization] = Depends(require_workspace_owner_or_admin),
    db: Session = Depends(get_db),
) -> OrganizationResponse:
    """Update the active organization's profile (Administrator only)."""
    user, _, active_org = ctx
    updates = payload.model_dump(exclude_unset=True)
    if "timezone" in updates and updates["timezone"]:
        try:
            ZoneInfo(updates["timezone"])
        except ZoneInfoNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Unknown timezone '{updates['timezone']}'.",
            ) from exc

    industry_changed = "industry" in updates and updates["industry"] and updates["industry"] != active_org.industry
    for key, value in updates.items():
        setattr(active_org, key, value.strip() if isinstance(value, str) else value)
    if active_org.is_personal and "industry" in updates and updates["industry"]:
        user.industry = active_org.industry
    db.commit()
    db.refresh(active_org)
    if industry_changed:
        reevaluate_emails_for_workspace(db, organization=active_org, user=user)
    return OrganizationResponse.model_validate(active_org)


@router.get("/api/users", response_model=list[UserResponse])
def list_team_users(
    ctx: tuple[User, UserSession, Organization] = Depends(
        require_roles("administrator", "manager")
    ),
    db: Session = Depends(get_db),
) -> list[UserResponse]:
    """List users in the active organization (Administrator & Manager only)."""
    _, _, active_org = ctx
    rows = (
        db.query(User)
        .filter(User.organization_id == active_org.id)
        .order_by(User.id.asc())
        .all()
    )
    return [UserResponse.model_validate(r) for r in rows]


@router.get("/api/admin/overview")
def get_platform_admin_overview(
    ctx: tuple[User, UserSession, Organization] = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> dict:
    """Platform Administrator console: inspect all users, organizations, Gmail status, and usage counts."""
    _, _, active_org = ctx
    if active_org.is_personal:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform Admin overview requires a system administrator account.",
        )

    orgs = db.query(Organization).order_by(Organization.id.asc()).all()
    users = db.query(User).order_by(User.id.asc()).all()
    org_by_id = {o.id: o for o in orgs}

    email_counts_by_org = dict(
        db.query(Email.organization_id, func.count(Email.id)).group_by(Email.organization_id).all()
    )
    ticket_counts_by_org = dict(
        db.query(Ticket.organization_id, func.count(Ticket.id)).group_by(Ticket.organization_id).all()
    )
    user_counts_by_org = dict(
        db.query(User.organization_id, func.count(User.id)).group_by(User.organization_id).all()
    )
    session_counts_by_user = dict(
        db.query(UserSession.user_id, func.count(UserSession.id)).group_by(UserSession.user_id).all()
    )
    gmail_conns = db.query(GmailConnection).all()
    gmail_by_user = {g.user_id: g for g in gmail_conns}

    user_rows = []
    for u in users:
        org = org_by_id.get(u.organization_id)
        gm = gmail_by_user.get(u.id)
        user_rows.append(
            {
                "id": u.id,
                "full_name": u.full_name,
                "email": u.email,
                "role": u.role,
                "industry": u.industry,
                "is_active": u.is_active,
                "organization_id": u.organization_id,
                "organization_name": org.name if org else "—",
                "is_personal_workspace": bool(org.is_personal) if org else False,
                "email_count": int(email_counts_by_org.get(u.organization_id, 0)),
                "ticket_count": int(ticket_counts_by_org.get(u.organization_id, 0)),
                "gmail_status": gm.status if gm else "disconnected",
                "gmail_email": gm.google_email if gm else None,
                "active_sessions": int(session_counts_by_user.get(u.id, 0)),
                "created_at": as_utc(u.created_at).isoformat(),
                "created_at_ist": format_ist(u.created_at),
            }
        )

    org_rows = [
        {
            "id": o.id,
            "name": o.name,
            "industry": o.industry,
            "org_type": o.org_type,
            "timezone": o.timezone,
            "is_personal": bool(o.is_personal),
            "owner_user_id": o.owner_user_id,
            "user_count": int(user_counts_by_org.get(o.id, 0)),
            "email_count": int(email_counts_by_org.get(o.id, 0)),
            "ticket_count": int(ticket_counts_by_org.get(o.id, 0)),
            "created_at": as_utc(o.created_at).isoformat(),
            "created_at_ist": format_ist(o.created_at),
        }
        for o in orgs
    ]

    return {
        "database_dialect": db.bind.dialect.name if db.bind is not None else "unknown",
        "total_users": len(users),
        "total_organizations": len(orgs),
        "total_emails": int(sum(email_counts_by_org.values())),
        "total_tickets": int(sum(ticket_counts_by_org.values())),
        "active_sessions": int(sum(session_counts_by_user.values())),
        "gmail_connected_count": sum(1 for g in gmail_conns if g.status == "connected"),
        "users": user_rows,
        "organizations": org_rows,
    }
