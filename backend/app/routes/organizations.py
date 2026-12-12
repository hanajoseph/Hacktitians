"""Organization workspace and team routes with RBAC enforcement (MP2-02)."""

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Organization, User, UserSession
from app.schemas import (
    OrganizationResponse,
    OrganizationSwitchRequest,
    OrganizationUpdateRequest,
    UserResponse,
)
from app.services.auth import get_current_context, require_roles

router = APIRouter(tags=["Organizations & Team"])


@router.get("/api/organizations", response_model=list[OrganizationResponse])
def list_organizations(
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[OrganizationResponse]:
    """List organizations visible to the signed-in user."""
    user, _, active_org = ctx
    if user.role == "administrator":
        rows = db.query(Organization).order_by(Organization.id.asc()).all()
        return [OrganizationResponse.model_validate(r) for r in rows]
    return [OrganizationResponse.model_validate(active_org)]


@router.post("/api/organizations/switch", response_model=OrganizationResponse)
def switch_organization(
    payload: OrganizationSwitchRequest,
    ctx: tuple[User, UserSession, Organization] = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> OrganizationResponse:
    """Switch the Administrator's active organization workspace."""
    _, session_row, _ = ctx
    target_org = (
        db.query(Organization).filter(Organization.id == payload.organization_id).first()
    )
    if target_org is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Organization {payload.organization_id} not found.",
        )
    session_row.active_organization_id = target_org.id
    db.commit()
    return OrganizationResponse.model_validate(target_org)


@router.patch("/api/organizations/current", response_model=OrganizationResponse)
def update_current_organization(
    payload: OrganizationUpdateRequest,
    ctx: tuple[User, UserSession, Organization] = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
) -> OrganizationResponse:
    """Update the active organization's profile (Administrator only)."""
    _, _, active_org = ctx
    updates = payload.model_dump(exclude_unset=True)
    if "timezone" in updates and updates["timezone"]:
        try:
            ZoneInfo(updates["timezone"])
        except ZoneInfoNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Unknown timezone '{updates['timezone']}'.",
            ) from exc

    for key, value in updates.items():
        setattr(active_org, key, value.strip() if isinstance(value, str) else value)
    db.commit()
    db.refresh(active_org)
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
