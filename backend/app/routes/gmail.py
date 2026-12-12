"""Google OAuth 2.0 and Gmail API synchronization routes (Stage 3)."""

from urllib.parse import urlencode

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import GmailConnection, Organization, User, UserSession
from app.schemas import (
    GmailAuthUrlResponse,
    GmailDisconnectResponse,
    GmailStatusResponse,
    GmailSyncRequest,
    GmailSyncResponse,
)
from app.services.auth import get_current_context
from app.services.gmail_crypto import verify_oauth_state
from app.services.gmail_service import (
    GMAIL_SCOPES,
    GmailAuthRevokedError,
    GmailNotConfiguredError,
    GmailOAuthError,
    build_google_auth_url,
    disconnect_gmail_connection,
    exchange_code_and_connect,
    get_google_oauth_config,
    get_or_create_connection,
    run_background_gmail_sync,
    sync_gmail_messages,
)

router = APIRouter(prefix="/api/gmail", tags=["Gmail Integration"])


@router.get("/status", response_model=GmailStatusResponse)
def get_gmail_status(
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> GmailStatusResponse:
    """Return safe Gmail OAuth connection metadata for the current user."""
    user, _, active_org = ctx
    cfg = get_google_oauth_config()
    conn = db.query(GmailConnection).filter(GmailConnection.user_id == user.id).first()
    if conn is None:
        return GmailStatusResponse(
            status="disconnected",
            oauth_configured=cfg["configured"],
            redirect_uri=cfg["redirect_uri"],
            missing_env_vars=cfg["missing_env_vars"],
        )
    return GmailStatusResponse(
        status=conn.status if conn.status in ("disconnected", "connected", "revoked", "error") else "disconnected",
        google_email=conn.google_email,
        scopes=list(conn.scopes or []),
        history_id=conn.history_id,
        last_synced_at=conn.last_synced_at,
        last_error=conn.last_error,
        oauth_configured=cfg["configured"],
        redirect_uri=cfg["redirect_uri"],
        missing_env_vars=cfg["missing_env_vars"],
    )


@router.get("/auth-url", response_model=GmailAuthUrlResponse)
def get_gmail_auth_url(
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
) -> GmailAuthUrlResponse:
    """Generate a Google OAuth 2.0 authorization URL bound to the signed-in user."""
    user, _, active_org = ctx
    try:
        auth_url, state = build_google_auth_url(user, active_org.id)
    except GmailNotConfiguredError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    return GmailAuthUrlResponse(auth_url=auth_url, state=state, scopes=list(GMAIL_SCOPES))


@router.get("/callback")
def gmail_oauth_callback(
    request: Request,
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    response_mode: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """Handle Google OAuth 2.0 callback, verify CSRF state, and persist encrypted tokens."""
    cfg = get_google_oauth_config()
    wants_json = response_mode == "json" or "application/json" in (
        request.headers.get("accept") or ""
    )

    if error:
        if wants_json:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Google authorization canceled or denied: {error}",
            )
        qs = urlencode({"gmail": "error", "reason": error})
        return RedirectResponse(url=f"{cfg['frontend_url']}/inbox?{qs}", status_code=302)

    state_data = verify_oauth_state(state or "")
    if state_data is None or not code:
        if wants_json:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired OAuth state or missing authorization code.",
            )
        qs = urlencode({"gmail": "error", "reason": "invalid_or_expired_state"})
        return RedirectResponse(url=f"{cfg['frontend_url']}/inbox?{qs}", status_code=302)

    user = db.query(User).filter(User.id == int(state_data["uid"])).first()
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found.")

    org_id = int(state_data["oid"])
    try:
        conn = exchange_code_and_connect(
            db, user=user, organization_id=org_id, code=code
        )
    except (GmailNotConfiguredError, GmailOAuthError) as exc:
        if wants_json:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        qs = urlencode({"gmail": "error", "reason": str(exc)[:180]})
        return RedirectResponse(url=f"{cfg['frontend_url']}/inbox?{qs}", status_code=302)

    if wants_json:
        return GmailStatusResponse(
            status=conn.status,
            google_email=conn.google_email,
            scopes=list(conn.scopes or []),
            history_id=conn.history_id,
            last_synced_at=conn.last_synced_at,
            last_error=conn.last_error,
            oauth_configured=cfg["configured"],
            redirect_uri=cfg["redirect_uri"],
            missing_env_vars=cfg["missing_env_vars"],
        )

    qs = urlencode({"gmail": "connected", "email": conn.google_email or ""})
    return RedirectResponse(url=f"{cfg['frontend_url']}/inbox?{qs}", status_code=302)


@router.post("/sync", response_model=GmailSyncResponse)
def trigger_gmail_sync(
    background_tasks: BackgroundTasks,
    payload: GmailSyncRequest | None = None,
    background: bool = Query(default=False),
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> GmailSyncResponse:
    """Run incremental Gmail history sync or initial paginated import for the signed-in user."""
    user, _, active_org = ctx
    req = payload or GmailSyncRequest()
    if background:
        conn = get_or_create_connection(db, user, organization_id=active_org.id)
        if conn.status != "connected":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Gmail is not connected. Connect your Gmail account before syncing.",
            )
        background_tasks.add_task(
            run_background_gmail_sync, user.id, active_org.id, req.max_messages
        )
        return GmailSyncResponse(
            status="queued",
            sync_mode="background",
            fetched_count=0,
            created_count=0,
            followup_count=0,
            duplicate_count=0,
            history_id=conn.history_id,
            last_synced_at=conn.last_synced_at,
            message="Background Gmail sync scheduled.",
        )

    try:
        result = sync_gmail_messages(
            db,
            user=user,
            organization_id=active_org.id,
            max_messages=req.max_messages,
            page_token=req.page_token,
            force_full=req.force_full,
            query=req.query,
        )
    except GmailAuthRevokedError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    except GmailOAuthError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    return GmailSyncResponse(**result)


@router.post("/disconnect", response_model=GmailDisconnectResponse)
def disconnect_gmail(
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> GmailDisconnectResponse:
    """Revoke Gmail OAuth access and wipe stored encrypted tokens for the current user."""
    user, _, active_org = ctx
    _, revoked_remotely = disconnect_gmail_connection(
        db, user=user, organization_id=active_org.id
    )
    return GmailDisconnectResponse(
        status="disconnected",
        revoked_remotely=revoked_remotely,
        message="Gmail disconnected and OAuth tokens removed. Existing imported emails were preserved.",
    )
