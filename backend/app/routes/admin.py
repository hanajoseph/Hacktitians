"""Platform Administrator dashboard, user management, feedback, analytics & system health APIs."""

from collections import defaultdict
from datetime import timedelta
import time

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, text
from sqlalchemy.orm import Session, selectinload

from app.database import get_db, utc_now
from app.models import (
    Activity,
    AuditLog,
    Email,
    Feedback,
    GmailConnection,
    Incident,
    Organization,
    Ticket,
    User,
    UserSession,
)
from app.routes.feedback import serialize_feedback
from app.schemas import (
    AdminFeedbackUpdateRequest,
    AdminUserStatusUpdateRequest,
    FeedbackResponse,
)
from app.services.auth import require_platform_admin
from app.services.gmail_service import get_google_oauth_config
from app.services.sla import IST, as_utc, format_ist

router = APIRouter(prefix="/api/admin", tags=["Platform Administration"])


def _range_cutoff(range_key: str):
    now = utc_now()
    key = (range_key or "all").strip().lower()
    if key == "today":
        local_now = now.astimezone(IST)
        start_ist = local_now.replace(hour=0, minute=0, second=0, microsecond=0)
        return start_ist.astimezone(now.tzinfo)
    if key == "7d":
        return now - timedelta(days=7)
    if key == "30d":
        return now - timedelta(days=30)
    if key == "90d":
        return now - timedelta(days=90)
    return None


def _check_database_health(db: Session) -> dict:
    started = time.perf_counter()
    try:
        db.execute(text("SELECT 1"))
        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        dialect = db.bind.dialect.name if db.bind is not None else "unknown"
        return {"status": "ok", "dialect": dialect, "latency_ms": latency_ms, "error": None}
    except Exception as exc:
        return {"status": "error", "dialect": "unknown", "latency_ms": None, "error": str(exc)[:200]}


def _serialize_admin_user_row(
    u: User,
    *,
    org: Organization | None,
    gmail: GmailConnection | None,
    email_count: int,
    ticket_count: int,
    session_count: int,
) -> dict:
    return {
        "id": u.id,
        "full_name": u.full_name,
        "email": u.email,
        "industry": u.industry,
        "role": u.role,
        "is_active": bool(u.is_active),
        "account_status": "active" if u.is_active else "inactive",
        "organization_id": u.organization_id,
        "organization_name": org.name if org else "—",
        "is_personal_workspace": bool(org.is_personal) if org else False,
        "gmail_status": gmail.status if gmail else "disconnected",
        "gmail_email": gmail.google_email if gmail else None,
        "email_count": email_count,
        "ticket_count": ticket_count,
        "active_sessions": session_count,
        "last_login_at": as_utc(u.last_login_at).isoformat() if u.last_login_at else None,
        "last_login_at_ist": format_ist(u.last_login_at) if u.last_login_at else "Never signed in",
        "created_at": as_utc(u.created_at).isoformat(),
        "created_at_ist": format_ist(u.created_at),
    }


@router.get("/dashboard")
def get_admin_dashboard(
    date_range: str = Query(default="all", alias="range"),
    _ctx: tuple[User, UserSession, Organization] = Depends(require_platform_admin),
    db: Session = Depends(get_db),
) -> dict:
    """Return full platform-wide admin overview statistics, user analytics, activity & real health."""
    cutoff = _range_cutoff(date_range)
    db_health = _check_database_health(db)
    oauth_cfg = get_google_oauth_config()

    users = db.query(User).order_by(User.created_at.desc(), User.id.desc()).all()
    orgs = db.query(Organization).order_by(Organization.id.asc()).all()
    org_by_id = {o.id: o for o in orgs}
    user_by_id = {u.id: u for u in users}
    gmail_conns = db.query(GmailConnection).all()
    gmail_by_user = {g.user_id: g for g in gmail_conns}

    total_users = len(users)
    active_users = sum(1 for u in users if u.is_active)
    inactive_users = sum(1 for u in users if not u.is_active)
    filtered_users = (
        [u for u in users if as_utc(u.created_at) >= cutoff] if cutoff else users
    )
    new_registrations = len(filtered_users)

    email_query = db.query(Email)
    ticket_query = db.query(Ticket)
    feedback_query = db.query(Feedback).options(selectinload(Feedback.user))
    if cutoff:
        email_query = email_query.filter(Email.created_at >= cutoff)
        ticket_query = ticket_query.filter(Ticket.created_at >= cutoff)
        feedback_query = feedback_query.filter(Feedback.created_at >= cutoff)

    total_emails_processed = email_query.count()
    total_tickets_created = ticket_query.count()
    total_ai_classifications = (
        email_query.filter(Email.email_category.is_not(None)).count()
    )
    feedback_rows = feedback_query.order_by(Feedback.created_at.desc()).all()
    total_feedback = len(feedback_rows)
    avg_rating = (
        round(sum(f.rating for f in feedback_rows) / total_feedback, 2)
        if total_feedback > 0
        else None
    )
    total_gmail_connected = sum(1 for g in gmail_conns if g.status == "connected")

    # Daily registration trend over filtered range
    reg_buckets: dict[str, int] = defaultdict(int)
    industry_counts: dict[str, int] = defaultdict(int)
    for u in filtered_users:
        day_key = as_utc(u.created_at).astimezone(IST).strftime("%Y-%m-%d")
        reg_buckets[day_key] += 1
    for u in users:
        industry_counts[u.industry or "other"] += 1

    registration_trends = [
        {"date": d, "registrations": c} for d, c in sorted(reg_buckets.items())
    ]
    industry_distribution = [
        {"industry": k, "label": k.replace("_", " ").title(), "count": v}
        for k, v in sorted(industry_counts.items(), key=lambda kv: (-kv[1], kv[0]))
    ]

    email_counts_by_org = dict(
        db.query(Email.organization_id, func.count(Email.id)).group_by(Email.organization_id).all()
    )
    ticket_counts_by_org = dict(
        db.query(Ticket.organization_id, func.count(Ticket.id)).group_by(Ticket.organization_id).all()
    )
    session_counts_by_user = dict(
        db.query(UserSession.user_id, func.count(UserSession.id)).group_by(UserSession.user_id).all()
    )

    recently_registered = [
        _serialize_admin_user_row(
            u,
            org=org_by_id.get(u.organization_id),
            gmail=gmail_by_user.get(u.id),
            email_count=int(email_counts_by_org.get(u.organization_id, 0)),
            ticket_count=int(ticket_counts_by_org.get(u.organization_id, 0)),
            session_count=int(session_counts_by_user.get(u.id, 0)),
        )
        for u in users[:6]
    ]

    active_login_users = [u for u in users if u.last_login_at is not None]
    active_login_users.sort(key=lambda u: as_utc(u.last_login_at), reverse=True)
    recently_active_users = [
        _serialize_admin_user_row(
            u,
            org=org_by_id.get(u.organization_id),
            gmail=gmail_by_user.get(u.id),
            email_count=int(email_counts_by_org.get(u.organization_id, 0)),
            ticket_count=int(ticket_counts_by_org.get(u.organization_id, 0)),
            session_count=int(session_counts_by_user.get(u.id, 0)),
        )
        for u in active_login_users[:6]
    ]

    act_rows = (
        db.query(Activity)
        .order_by(Activity.created_at.desc(), Activity.id.desc())
        .limit(20)
        .all()
    )
    platform_activity = [
        {
            "id": a.id,
            "user_id": a.user_id,
            "user_email": user_by_id[a.user_id].email if a.user_id in user_by_id else None,
            "activity_type": a.activity_type,
            "description": a.description,
            "created_at": as_utc(a.created_at).isoformat(),
            "created_at_ist": format_ist(a.created_at),
        }
        for a in act_rows
    ]

    gmail_errors = [
        {
            "user_id": g.user_id,
            "user_email": user_by_id[g.user_id].email if g.user_id in user_by_id else None,
            "status": g.status,
            "last_error": g.last_error,
            "updated_at_ist": format_ist(g.updated_at),
        }
        for g in gmail_conns
        if g.last_error or g.status in ("error", "revoked")
    ]
    sync_timestamps = [as_utc(g.last_synced_at) for g in gmail_conns if g.last_synced_at is not None]
    last_sync_ist = format_ist(max(sync_timestamps)) if sync_timestamps else "No sync run yet"

    return {
        "range": date_range,
        "stats": {
            "total_users": total_users,
            "active_users": active_users,
            "inactive_users": inactive_users,
            "new_registrations": new_registrations,
            "total_gmail_connected": total_gmail_connected,
            "total_emails_processed": total_emails_processed,
            "total_tickets_created": total_tickets_created,
            "total_ai_classifications": total_ai_classifications,
            "total_feedback": total_feedback,
            "average_platform_rating": avg_rating,
        },
        "user_analytics": {
            "registration_trends": registration_trends,
            "active_vs_inactive": [
                {"name": "Active", "value": active_users},
                {"name": "Inactive", "value": inactive_users},
            ],
            "industry_distribution": industry_distribution,
            "recently_registered_users": recently_registered,
            "recently_active_users": recently_active_users,
        },
        "platform_activity": platform_activity,
        "system_health": {
            "backend_api": "ok",
            "database": db_health,
            "gmail_integration": {
                "oauth_configured": oauth_cfg["configured"],
                "connected_count": total_gmail_connected,
                "error_or_revoked_count": len(gmail_errors),
                "missing_env_vars": oauth_cfg["missing_env_vars"],
            },
            "background_sync": {
                "status": "degraded" if gmail_errors else "ready",
                "last_synced_at_ist": last_sync_ist,
            },
            "ai_service": {
                "status": "operational",
                "mode": "Offline Hybrid NB + Rule Engine",
                "classifications_count": db.query(Email).filter(Email.email_category.is_not(None)).count(),
            },
            "recent_errors": gmail_errors,
            "active_sessions": db.query(UserSession).count(),
        },
    }


@router.get("/users")
def list_admin_users(
    q: str | None = Query(default=None),
    account_status: str = Query(default="all", alias="status"),
    industry: str = Query(default="all"),
    sort_by: str = Query(default="newest"),
    _ctx: tuple[User, UserSession, Organization] = Depends(require_platform_admin),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Search, filter, and sort all registered MailPilot accounts safely (without tokens/passwords)."""
    query = db.query(User)
    if account_status == "active":
        query = query.filter(User.is_active.is_(True))
    elif account_status == "inactive":
        query = query.filter(User.is_active.is_(False))
    if industry and industry != "all":
        query = query.filter(User.industry == industry)
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        query = query.filter(
            or_(
                User.full_name.ilike(pattern),
                User.email.ilike(pattern),
                User.industry.ilike(pattern),
                User.role.ilike(pattern),
            )
        )

    users = query.all()
    orgs = db.query(Organization).all()
    org_by_id = {o.id: o for o in orgs}
    gmail_by_user = {g.user_id: g for g in db.query(GmailConnection).all()}
    email_counts = dict(
        db.query(Email.organization_id, func.count(Email.id)).group_by(Email.organization_id).all()
    )
    ticket_counts = dict(
        db.query(Ticket.organization_id, func.count(Ticket.id)).group_by(Ticket.organization_id).all()
    )
    session_counts = dict(
        db.query(UserSession.user_id, func.count(UserSession.id)).group_by(UserSession.user_id).all()
    )

    rows = [
        _serialize_admin_user_row(
            u,
            org=org_by_id.get(u.organization_id),
            gmail=gmail_by_user.get(u.id),
            email_count=int(email_counts.get(u.organization_id, 0)),
            ticket_count=int(ticket_counts.get(u.organization_id, 0)),
            session_count=int(session_counts.get(u.id, 0)),
        )
        for u in users
    ]

    sb = (sort_by or "newest").lower()
    if sb == "oldest":
        rows.sort(key=lambda r: (r["created_at"], r["id"]))
    elif sb == "last_login":
        rows.sort(key=lambda r: (r["last_login_at"] or "", r["id"]), reverse=True)
    elif sb == "name_az":
        rows.sort(key=lambda r: (r["full_name"] or "").lower())
    else:
        rows.sort(key=lambda r: (r["created_at"], r["id"]), reverse=True)
    return rows


@router.get("/users/{user_id}")
def get_admin_user_detail(
    user_id: int,
    _ctx: tuple[User, UserSession, Organization] = Depends(require_platform_admin),
    db: Session = Depends(get_db),
) -> dict:
    """View user account metadata and account activity history (never exposes private email bodies or tokens)."""
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"User {user_id} not found.")
    org = db.query(Organization).filter(Organization.id == user.organization_id).first()
    gmail = db.query(GmailConnection).filter(GmailConnection.user_id == user.id).first()
    email_count = db.query(Email).filter(Email.organization_id == user.organization_id).count()
    ticket_count = db.query(Ticket).filter(Ticket.organization_id == user.organization_id).count()
    session_count = db.query(UserSession).filter(UserSession.user_id == user.id).count()

    acts = (
        db.query(Activity)
        .filter(Activity.user_id == user.id)
        .order_by(Activity.created_at.desc(), Activity.id.desc())
        .limit(20)
        .all()
    )
    audits = (
        db.query(AuditLog)
        .filter(or_(AuditLog.user_id == user.id, (AuditLog.entity_type == "user") & (AuditLog.entity_id == user.id)))
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .limit(20)
        .all()
    )

    return {
        "user": _serialize_admin_user_row(
            user,
            org=org,
            gmail=gmail,
            email_count=email_count,
            ticket_count=ticket_count,
            session_count=session_count,
        ),
        "activities": [
            {
                "id": a.id,
                "activity_type": a.activity_type,
                "description": a.description,
                "created_at_ist": format_ist(a.created_at),
            }
            for a in acts
        ],
        "audit_logs": [
            {
                "id": l.id,
                "action": l.action,
                "field_name": l.field_name,
                "previous_value": l.previous_value,
                "new_value": l.new_value,
                "reason": l.reason,
                "created_at_ist": format_ist(l.created_at),
            }
            for l in audits
        ],
    }


@router.patch("/users/{user_id}/status")
def update_user_account_status(
    user_id: int,
    payload: AdminUserStatusUpdateRequest,
    ctx: tuple[User, UserSession, Organization] = Depends(require_platform_admin),
    db: Session = Depends(get_db),
) -> dict:
    """Activate or deactivate a user account; deactivation revokes active sessions immediately."""
    admin_user, _, _ = ctx
    target = db.query(User).filter(User.id == user_id).first()
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"User {user_id} not found.")
    if target.id == admin_user.id and not payload.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot deactivate your own active administrator account.",
        )
    if target.role == "administrator" and not payload.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="System administrator accounts cannot be deactivated via API.",
        )

    prev = "active" if target.is_active else "inactive"
    nxt = "active" if payload.is_active else "inactive"
    target.is_active = payload.is_active
    revoked_sessions = 0
    if not payload.is_active:
        revoked_sessions = (
            db.query(UserSession).filter(UserSession.user_id == target.id).delete()
        )

    if prev != nxt:
        db.add(
            AuditLog(
                user_id=admin_user.id,
                organization_id=target.organization_id,
                entity_type="user",
                entity_id=target.id,
                action="user_activated" if payload.is_active else "user_deactivated",
                field_name="is_active",
                previous_value=prev,
                new_value=nxt,
                reason=payload.reason,
            )
        )
        db.add(
            Activity(
                user_id=target.id,
                organization_id=target.organization_id,
                ticket_id=None,
                activity_type="account_status_changed",
                description=(
                    f"Account {target.email} status changed {prev} -> {nxt} by {admin_user.email}."
                ),
            )
        )
    db.commit()
    db.refresh(target)
    return {
        "id": target.id,
        "email": target.email,
        "is_active": target.is_active,
        "revoked_sessions": revoked_sessions,
    }


@router.get("/feedback")
def list_admin_feedback(
    q: str | None = Query(default=None),
    rating: int | None = Query(default=None, ge=1, le=5),
    category: str | None = Query(default=None),
    fb_status: str | None = Query(default=None, alias="status"),
    _ctx: tuple[User, UserSession, Organization] = Depends(require_platform_admin),
    db: Session = Depends(get_db),
) -> dict:
    """Return customer feedback analytics and searchable/filterable reviews."""
    all_rows = (
        db.query(Feedback)
        .options(selectinload(Feedback.user))
        .order_by(Feedback.created_at.desc(), Feedback.id.desc())
        .all()
    )
    total_reviews = len(all_rows)
    avg_rating = (
        round(sum(r.rating for r in all_rows) / total_reviews, 2)
        if total_reviews > 0
        else None
    )
    star_counts = {s: sum(1 for r in all_rows if r.rating == s) for s in range(1, 6)}
    summary = {
        "total_reviews": total_reviews,
        "average_rating": avg_rating,
        "five_star": star_counts[5],
        "four_star": star_counts[4],
        "three_star": star_counts[3],
        "two_star": star_counts[2],
        "one_star": star_counts[1],
        "positive_feedback": sum(1 for r in all_rows if r.rating >= 4),
        "negative_feedback": sum(1 for r in all_rows if r.rating <= 2),
        "pending_feedback": sum(1 for r in all_rows if r.status == "pending"),
        "reviewed_feedback": sum(1 for r in all_rows if r.status == "reviewed"),
        "resolved_feedback": sum(1 for r in all_rows if r.status == "resolved"),
    }
    rating_distribution = [
        {"stars": f"{s} Star{'s' if s > 1 else ''}", "rating": s, "count": star_counts[s]}
        for s in range(5, 0, -1)
    ]

    filtered = all_rows
    if rating is not None:
        filtered = [r for r in filtered if r.rating == rating]
    if category and category != "all":
        filtered = [r for r in filtered if r.category == category]
    if fb_status and fb_status != "all":
        filtered = [r for r in filtered if r.status == fb_status]
    if q and q.strip():
        needle = q.strip().lower()
        filtered = [
            r
            for r in filtered
            if needle in (r.title or "").lower()
            or needle in (r.message or "").lower()
            or needle in (r.category or "").lower()
            or needle in (r.user.full_name if r.user else "").lower()
            or needle in (r.user.email if r.user else "").lower()
        ]

    return {
        "summary": summary,
        "rating_distribution": rating_distribution,
        "items": [serialize_feedback(r).model_dump() for r in filtered],
    }


@router.patch("/feedback/{feedback_id}", response_model=FeedbackResponse)
def update_admin_feedback(
    feedback_id: int,
    payload: AdminFeedbackUpdateRequest,
    ctx: tuple[User, UserSession, Organization] = Depends(require_platform_admin),
    db: Session = Depends(get_db),
) -> FeedbackResponse:
    """Mark feedback reviewed or resolved and store an optional internal administrative note."""
    admin_user, _, _ = ctx
    row = (
        db.query(Feedback)
        .options(selectinload(Feedback.user))
        .filter(Feedback.id == feedback_id)
        .first()
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Feedback {feedback_id} not found.")

    prev_status = row.status
    row.status = payload.status
    if payload.admin_note is not None:
        row.admin_note = payload.admin_note.strip() or None
    if payload.status == "resolved" and row.resolved_at is None:
        row.resolved_at = utc_now()
    elif payload.status != "resolved":
        row.resolved_at = None

    db.add(
        AuditLog(
            user_id=admin_user.id,
            organization_id=row.user.organization_id if row.user else None,
            entity_type="feedback",
            entity_id=row.id,
            action="feedback_updated",
            field_name="status",
            previous_value=prev_status,
            new_value=payload.status,
            reason=payload.admin_note,
        )
    )
    db.commit()
    db.refresh(row)
    return serialize_feedback(row)


@router.get("/analytics")
def get_admin_platform_analytics(
    date_range: str = Query(default="30d", alias="range"),
    _ctx: tuple[User, UserSession, Organization] = Depends(require_platform_admin),
    db: Session = Depends(get_db),
) -> dict:
    """Return date-filtered platform trends across users, emails, tickets, AI, Gmail & feedback."""
    cutoff = _range_cutoff(date_range)
    users = db.query(User).all()
    emails = db.query(Email).all()
    tickets = db.query(Ticket).all()
    conns = db.query(GmailConnection).all()
    feedbacks = db.query(Feedback).all()

    if cutoff:
        users_f = [u for u in users if as_utc(u.created_at) >= cutoff]
        emails_f = [e for e in emails if as_utc(e.created_at) >= cutoff]
        tickets_f = [t for t in tickets if as_utc(t.created_at) >= cutoff]
        conns_f = [c for c in conns if c.status == "connected" and as_utc(c.created_at) >= cutoff]
        feedback_f = [f for f in feedbacks if as_utc(f.created_at) >= cutoff]
    else:
        users_f, emails_f, tickets_f = users, emails, tickets
        conns_f = [c for c in conns if c.status == "connected"]
        feedback_f = feedbacks

    daily = defaultdict(
        lambda: {
            "registrations": 0,
            "emails": 0,
            "ai_classifications": 0,
            "tickets": 0,
            "gmail_connections": 0,
            "feedback_sum": 0,
            "feedback_count": 0,
        }
    )

    for u in users_f:
        d = as_utc(u.created_at).astimezone(IST).strftime("%Y-%m-%d")
        daily[d]["registrations"] += 1
    for e in emails_f:
        d = as_utc(e.created_at).astimezone(IST).strftime("%Y-%m-%d")
        daily[d]["emails"] += 1
        if e.email_category:
            daily[d]["ai_classifications"] += 1
    for t in tickets_f:
        d = as_utc(t.created_at).astimezone(IST).strftime("%Y-%m-%d")
        daily[d]["tickets"] += 1
    for c in conns_f:
        d = as_utc(c.created_at).astimezone(IST).strftime("%Y-%m-%d")
        daily[d]["gmail_connections"] += 1
    for f in feedback_f:
        d = as_utc(f.created_at).astimezone(IST).strftime("%Y-%m-%d")
        daily[d]["feedback_sum"] += f.rating
        daily[d]["feedback_count"] += 1

    timeline = []
    for day in sorted(daily.keys()):
        b = daily[day]
        avg_r = round(b["feedback_sum"] / b["feedback_count"], 2) if b["feedback_count"] > 0 else 0
        timeline.append(
            {
                "date": day,
                "registrations": b["registrations"],
                "emails": b["emails"],
                "ai_classifications": b["ai_classifications"],
                "tickets": b["tickets"],
                "gmail_connections": b["gmail_connections"],
                "feedback_count": b["feedback_count"],
                "avg_rating": avg_r,
            }
        )

    ind_counts: dict[str, int] = defaultdict(int)
    for u in users_f:
        ind_counts[u.industry or "other"] += 1

    return {
        "range": date_range,
        "totals": {
            "registrations": len(users_f),
            "emails": len(emails_f),
            "tickets": len(tickets_f),
            "ai_classifications": sum(1 for e in emails_f if e.email_category),
            "gmail_connected": len(conns_f),
            "feedback_count": len(feedback_f),
        },
        "timeline": timeline,
        "industry_distribution": [
            {"industry": k, "label": k.replace("_", " ").title(), "count": v}
            for k, v in sorted(ind_counts.items(), key=lambda kv: (-kv[1], kv[0]))
        ],
    }


@router.get("/system")
def get_admin_system_health(
    _ctx: tuple[User, UserSession, Organization] = Depends(require_platform_admin),
    db: Session = Depends(get_db),
) -> dict:
    """Return real DB health, Gmail sync error logs, API/platform activities, and Admin audit logs."""
    db_health = _check_database_health(db)
    oauth_cfg = get_google_oauth_config()
    conns = db.query(GmailConnection).all()
    users = {u.id: u for u in db.query(User).all()}

    error_logs = [
        {
            "id": g.id,
            "source": "gmail_sync",
            "user_email": users[g.user_id].email if g.user_id in users else f"user:{g.user_id}",
            "status": g.status,
            "message": g.last_error or f"Gmail status is '{g.status}'",
            "timestamp_ist": format_ist(g.updated_at),
        }
        for g in conns
        if g.last_error or g.status in ("error", "revoked")
    ]
    recent_activities = [
        {
            "id": a.id,
            "activity_type": a.activity_type,
            "description": a.description,
            "user_email": users[a.user_id].email if a.user_id in users else None,
            "timestamp_ist": format_ist(a.created_at),
        }
        for a in db.query(Activity).order_by(Activity.created_at.desc(), Activity.id.desc()).limit(30).all()
    ]
    audit_logs = [
        {
            "id": l.id,
            "actor_email": users[l.user_id].email if l.user_id in users else f"user:{l.user_id}",
            "entity_type": l.entity_type,
            "entity_id": l.entity_id,
            "action": l.action,
            "field_name": l.field_name,
            "previous_value": l.previous_value,
            "new_value": l.new_value,
            "reason": l.reason,
            "timestamp_ist": format_ist(l.created_at),
        }
        for l in db.query(AuditLog).order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(40).all()
    ]
    incidents_count = db.query(Incident).count()

    return {
        "database": db_health,
        "gmail_oauth": {
            "configured": oauth_cfg["configured"],
            "missing_env_vars": oauth_cfg["missing_env_vars"],
            "connected_mailboxes": sum(1 for g in conns if g.status == "connected"),
            "revoked_or_errored": len(error_logs),
        },
        "ai_engine": {
            "status": "operational",
            "classified_emails": db.query(Email).filter(Email.email_category.is_not(None)).count(),
            "incident_clusters": incidents_count,
        },
        "active_sessions": db.query(UserSession).count(),
        "error_logs": error_logs,
        "recent_activities": recent_activities,
        "audit_logs": audit_logs,
    }
