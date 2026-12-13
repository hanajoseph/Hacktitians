"""Authentication, password hashing, session tokens, and RBAC dependencies (MP2-02)."""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db, utc_now
from app.models import Organization, User, UserSession

VALID_ROLES = ("administrator", "manager", "support_agent", "personal_user")
SESSION_HOURS_DEFAULT = 12
SESSION_DAYS_REMEMBER = 30


def hash_password(password: str) -> str:
    """Hash a password using scrypt with a random 16-byte salt."""
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32
    )
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored scrypt hash in constant time."""
    try:
        scheme, salt_hex, hash_hex = stored_hash.split("$", 2)
        if scheme != "scrypt":
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
    except (ValueError, TypeError):
        return False

    actual = hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32
    )
    return hmac.compare_digest(actual, expected)


def hash_token(raw_token: str) -> str:
    """Hash bearer tokens with SHA-256 before persistence."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_user_session(
    db: Session,
    user: User,
    *,
    remember_me: bool = False,
) -> tuple[str, UserSession]:
    """Create a new persisted session and return (raw_token, session_row)."""
    raw_token = secrets.token_urlsafe(32)
    ttl = (
        timedelta(days=SESSION_DAYS_REMEMBER)
        if remember_me
        else timedelta(hours=SESSION_HOURS_DEFAULT)
    )
    session_row = UserSession(
        token_hash=hash_token(raw_token),
        user_id=user.id,
        active_organization_id=user.organization_id,
        expires_at=utc_now() + ttl,
    )
    db.add(session_row)
    db.commit()
    db.refresh(session_row)
    return raw_token, session_row


def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def resolve_session_from_header(
    authorization: str | None,
    db: Session,
) -> tuple[User, UserSession, Organization]:
    """Validate Authorization Bearer header and return (user, session, active_org)."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please sign in.",
        )

    raw_token = authorization.split(" ", 1)[1].strip()
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer token.",
        )

    session_row = (
        db.query(UserSession)
        .filter(UserSession.token_hash == hash_token(raw_token))
        .first()
    )
    if session_row is None or _as_utc(session_row.expires_at) <= utc_now():
        if session_row is not None:
            db.delete(session_row)
            db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired or invalid. Please sign in again.",
        )

    user = db.query(User).filter(User.id == session_row.user_id).first()
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive or missing.",
        )

    org_id = session_row.active_organization_id or user.organization_id
    org = db.query(Organization).filter(Organization.id == org_id).first()
    if org is None:
        org = db.query(Organization).filter(Organization.id == user.organization_id).first()
    if org is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No active organization found for this account.",
        )
    if org.is_personal and org.owner_user_id is not None and org.owner_user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to another user's private workspace.",
        )

    return user, session_row, org


def get_current_context(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> tuple[User, UserSession, Organization]:
    """FastAPI dependency returning (current_user, active_session, active_organization)."""
    return resolve_session_from_header(authorization, db)


def get_current_user(
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
) -> User:
    """Return the authenticated User."""
    return ctx[0]


def require_roles(*allowed_roles: str):
    """Dependency factory enforcing backend RBAC roles."""

    def _checker(
        ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    ) -> tuple[User, UserSession, Organization]:
        user = ctx[0]
        if user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Permission denied for role '{user.role}'. "
                    f"Required role: {', '.join(allowed_roles)}."
                ),
            )
        return ctx

    return _checker


def require_workspace_owner_or_admin(
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
) -> tuple[User, UserSession, Organization]:
    """Allow platform/org Administrators OR the owner of a private personal workspace."""
    user, _, active_org = ctx
    if user.role == "administrator":
        return ctx
    if (
        user.role == "personal_user"
        and active_org.is_personal
        and active_org.owner_user_id == user.id
    ):
        return ctx
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=(
            f"Permission denied for role '{user.role}'. "
            "Requires Administrator or personal workspace ownership."
        ),
    )


def require_platform_admin(
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
) -> tuple[User, UserSession, Organization]:
    """Strictly allow only authenticated system/platform Administrators (never personal users)."""
    user, _, active_org = ctx
    if user.role != "administrator" or active_org.is_personal:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. Platform Administrator privileges are required.",
        )
    return ctx
