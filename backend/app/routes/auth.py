"""Authentication and organization onboarding routes (MP2-02)."""

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db, seed_default_settings
from app.models import Organization, User, UserSession
from app.schemas import (
    AuthTokenResponse,
    LoginRequest,
    MeResponse,
    OnboardRequest,
    OrganizationResponse,
    UserResponse,
)
from app.services.auth import (
    create_user_session,
    get_current_context,
    hash_password,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.get("/demo-accounts")
def list_demo_accounts() -> list[dict[str, str]]:
    """Return documented demo account emails and roles for hackathon evaluation."""
    return [
        {
            "role": "administrator",
            "label": "Administrator",
            "email": "admin@mailpilot.demo",
            "description": "Full access: settings, team, demo reset, organization switching.",
        },
        {
            "role": "manager",
            "label": "Manager",
            "email": "manager@mailpilot.demo",
            "description": "View team, monitor escalations, triage & resolve tickets.",
        },
        {
            "role": "support_agent",
            "label": "Support Agent",
            "email": "agent@mailpilot.demo",
            "description": "Process emails, draft replies, update & resolve tickets.",
        },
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
        is_active=True,
    )
    db.add(user)
    db.flush()
    seed_default_settings(db, organization_id=org.id, industry=org.industry)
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
    """Return authenticated user profile, active organization, and switchable orgs."""
    user, _, active_org = ctx
    if user.role == "administrator":
        orgs = db.query(Organization).order_by(Organization.id.asc()).all()
    else:
        orgs = [active_org]
    return MeResponse(
        user=UserResponse.model_validate(user),
        organization=OrganizationResponse.model_validate(active_org),
        organizations=[OrganizationResponse.model_validate(o) for o in orgs],
    )
