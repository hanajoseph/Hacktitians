"""Authentication, single-user registration, preferences, and workspace onboarding routes."""

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database import get_db, seed_default_settings, utc_now
from app.models import Activity, Organization, User, UserSession
from app.schemas import (
    AuthTokenResponse,
    ChangePasswordRequest,
    LoginRequest,
    MeResponse,
    OnboardRequest,
    OrganizationResponse,
    RegisterRequest,
    UserPreferencesUpdateRequest,
    UserResponse,
)
from app.services.auth import (
    create_user_session,
    get_current_context,
    hash_password,
    verify_password,
)
from app.services.reevaluate import reevaluate_emails_for_workspace

DEFAULT_USER_PREFERENCES = {
    "auto_create_tickets": True,
    "mark_read_on_open": True,
    "needs_review_threshold": 60.0,
    "sla_sim_offset_hours": 0.0,
}

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def _normalized_preferences(user: User) -> dict:
    merged = dict(DEFAULT_USER_PREFERENCES)
    if isinstance(user.preferences, dict):
        merged.update(user.preferences)
    return merged


@router.get("/demo-accounts")
def list_demo_accounts(db: Session = Depends(get_db)) -> list[dict[str, str]]:
    """Return seeded industry demo user profiles (no passwords or secrets)."""
    demo_users = (
        db.query(User, Organization)
        .join(Organization, User.organization_id == Organization.id)
        .filter(User.email.like("%@demo.mailpilot.test"), User.is_active.is_(True))
        .order_by(User.id.asc())
        .all()
    )
    return [
        {
            "role": user.role,
            "industry": org.industry,
            "label": f"{user.full_name} ({org.industry.title()})",
            "email": user.email,
            "description": org.org_type or org.name,
        }
        for user, org in demo_users
    ]


@router.post("/login", response_model=AuthTokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> AuthTokenResponse:
    """Authenticate an existing MailPilot user and issue a bearer token."""
    user = db.query(User).filter(User.email == payload.email).first()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This user account is inactive.",
        )

    org = db.query(Organization).filter(Organization.id == user.organization_id).first()
    if org is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="User organization missing.",
        )

    user.last_login_at = utc_now()
    db.add(
        Activity(
            user_id=user.id,
            organization_id=org.id,
            ticket_id=None,
            activity_type="user_login",
            description=f"Signed in: {user.email} ({user.role}).",
        )
    )
    raw_token, session_row = create_user_session(
        db, user, remember_me=payload.remember_me
    )
    return AuthTokenResponse(
        access_token=raw_token,
        expires_at=session_row.expires_at,
        user=UserResponse.model_validate(user),
        organization=OrganizationResponse.model_validate(org),
    )


@router.post("/onboard", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
def onboard_organization(
    payload: OnboardRequest,
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    """Create a new organization workspace and its initial Administrator user."""
    try:
        ZoneInfo(payload.timezone)
    except ZoneInfoNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Unknown timezone '{payload.timezone}'. Use an IANA timezone such as Asia/Kolkata.",
        ) from exc

    existing = db.query(User).filter(User.email == payload.email).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    org = Organization(
        name=payload.organization_name.strip(),
        industry=payload.industry,
        org_type=payload.org_type.strip(),
        timezone=payload.timezone.strip(),
        size=payload.size.strip() if payload.size else None,
    )
    db.add(org)
    db.flush()

    user = User(
        organization_id=org.id,
        full_name=payload.full_name.strip(),
        email=payload.email,
        password_hash=hash_password(payload.password),
        role="administrator",
        industry=org.industry,
        preferences=dict(DEFAULT_USER_PREFERENCES),
        is_active=True,
    )
    db.add(user)
    db.flush()
    org.owner_user_id = user.id
    seed_default_settings(db, organization_id=org.id, industry=org.industry)
    db.add(
        Activity(
            user_id=user.id,
            organization_id=org.id,
            ticket_id=None,
            activity_type="user_registered",
            description=f"New account registered: {user.full_name} ({user.email}, {user.industry}).",
        )
    )
    db.commit()
    db.refresh(org)
    db.refresh(user)

    raw_token, session_row = create_user_session(db, user, remember_me=True)
    return AuthTokenResponse(
        access_token=raw_token,
        expires_at=session_row.expires_at,
        user=UserResponse.model_validate(user),
        organization=OrganizationResponse.model_validate(org),
    )


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
def register_account(
    payload: RegisterRequest,
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    """Create an individual MailPilot user account with an isolated personal workspace."""
    try:
        ZoneInfo(payload.timezone)
    except ZoneInfoNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Unknown timezone '{payload.timezone}'. Use an IANA timezone such as Asia/Kolkata.",
        ) from exc

    existing = db.query(User).filter(User.email == payload.email).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    workspace_label = (
        payload.workspace_name.strip()
        if payload.workspace_name and payload.workspace_name.strip()
        else f"{payload.full_name.strip()}'s Workspace"
    )
    org = Organization(
        is_personal=True,
        name=workspace_label,
        industry=payload.industry,
        org_type="Individual Workspace",
        timezone=payload.timezone.strip(),
        size="1",
    )
    db.add(org)
    db.flush()

    user = User(
        organization_id=org.id,
        full_name=payload.full_name.strip(),
        email=payload.email,
        password_hash=hash_password(payload.password),
        role="personal_user",
        industry=payload.industry,
        preferences=dict(DEFAULT_USER_PREFERENCES),
        is_active=True,
    )
    db.add(user)
    db.flush()
    org.owner_user_id = user.id
    seed_default_settings(db, organization_id=org.id, industry=org.industry)
    db.add(
        Activity(
            user_id=user.id,
            organization_id=org.id,
            ticket_id=None,
            activity_type="user_registered",
            description=f"New account registered: {user.full_name} ({user.email}, {user.industry}).",
        )
    )
    db.commit()
    db.refresh(org)
    db.refresh(user)

    raw_token, session_row = create_user_session(db, user, remember_me=payload.remember_me)
    return AuthTokenResponse(
        access_token=raw_token,
        expires_at=session_row.expires_at,
        user=UserResponse.model_validate(user),
        organization=OrganizationResponse.model_validate(org),
    )


@router.post("/logout")
def logout(
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Revoke the current bearer session."""
    _, session_row, _ = ctx
    db.delete(session_row)
    db.commit()
    return {"status": "signed_out"}


@router.get("/me", response_model=MeResponse)
def get_me(
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> MeResponse:
    """Return authenticated user profile, active workspace, and non-private workspaces."""
    user, _, active_org = ctx
    if user.role == "administrator" and not active_org.is_personal:
        orgs = (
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
    else:
        orgs = [active_org]
    return MeResponse(
        user=UserResponse.model_validate(user),
        organization=OrganizationResponse.model_validate(active_org),
        organizations=[OrganizationResponse.model_validate(o) for o in orgs],
    )


@router.get("/preferences")
def get_preferences(
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
) -> dict:
    """Return current user preferences and active industry profile."""
    user, _, active_org = ctx
    return {
        "user_id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "industry": user.industry or active_org.industry,
        "timezone": active_org.timezone,
        "preferences": _normalized_preferences(user),
    }


@router.patch("/preferences")
def update_preferences(
    payload: UserPreferencesUpdateRequest,
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict:
    """Update personal account preferences, timezone, or industry selection."""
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
        active_org.timezone = updates["timezone"].strip()

    if "full_name" in updates and updates["full_name"]:
        user.full_name = updates["full_name"].strip()

    industry_changed = False
    if "industry" in updates and updates["industry"] and updates["industry"] != active_org.industry:
        user.industry = updates["industry"]
        active_org.industry = updates["industry"]
        industry_changed = True

    threshold_changed = False
    prefs = _normalized_preferences(user)
    for pref_key in ("auto_create_tickets", "mark_read_on_open", "needs_review_threshold"):
        if pref_key in updates and updates[pref_key] is not None:
            if pref_key == "needs_review_threshold" and updates[pref_key] != prefs.get(pref_key):
                threshold_changed = True
            prefs[pref_key] = updates[pref_key]
    user.preferences = prefs

    db.commit()
    db.refresh(user)
    db.refresh(active_org)

    reevaluation = None
    if industry_changed or threshold_changed:
        reevaluation = reevaluate_emails_for_workspace(
            db, organization=active_org, user=user
        )
    return {
        "user": UserResponse.model_validate(user),
        "organization": OrganizationResponse.model_validate(active_org),
        "preferences": prefs,
        **({"reevaluation": reevaluation} if reevaluation is not None else {}),
    }


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Verify current password, store new scrypt hash, and revoke other active sessions."""
    user, current_session, _ = ctx
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )

    user.password_hash = hash_password(payload.new_password)
    db.query(UserSession).filter(
        UserSession.user_id == user.id,
        UserSession.id != current_session.id,
    ).delete(synchronize_session=False)
    db.commit()
    return {
        "status": "password_updated",
        "message": "Password changed successfully. Other active sessions were signed out.",
    }
