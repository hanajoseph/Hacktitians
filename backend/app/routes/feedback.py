"""Customer feedback and review submission routes for authenticated MailPilot users."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models import Activity, Feedback, Organization, User, UserSession
from app.schemas import FeedbackCreateRequest, FeedbackResponse
from app.services.auth import get_current_context
from app.services.sla import as_utc, format_ist

router = APIRouter(prefix="/api/feedback", tags=["Feedback"])


def serialize_feedback(row: Feedback) -> FeedbackResponse:
    """Serialize a Feedback ORM row safely with IST formatted timestamps."""
    user = row.user
    return FeedbackResponse(
        id=row.id,
        user_id=row.user_id,
        user_name=user.full_name if user else f"User #{row.user_id}",
        user_email=user.email if user else "unknown",
        rating=row.rating,
        category=row.category,
        title=row.title,
        message=row.message,
        suggestions=row.suggestions,
        status=row.status,
        admin_note=row.admin_note,
        created_at=as_utc(row.created_at).isoformat(),
        created_at_ist=format_ist(row.created_at),
        resolved_at=as_utc(row.resolved_at).isoformat() if row.resolved_at else None,
        resolved_at_ist=format_ist(row.resolved_at) if row.resolved_at else None,
    )


@router.post("", response_model=FeedbackResponse, status_code=status.HTTP_201_CREATED)
def submit_feedback(
    payload: FeedbackCreateRequest,
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> FeedbackResponse:
    """Submit genuine user feedback and star rating (1-5) persisted in the database."""
    user, _, active_org = ctx
    row = Feedback(
        user_id=user.id,
        rating=payload.rating,
        category=payload.category,
        title=payload.title.strip(),
        message=payload.message.strip(),
        suggestions=payload.suggestions.strip() if payload.suggestions and payload.suggestions.strip() else None,
        status="pending",
    )
    db.add(row)
    db.flush()
    db.add(
        Activity(
            user_id=user.id,
            organization_id=active_org.id,
            ticket_id=None,
            activity_type="feedback_submitted",
            description=(
                f"{user.full_name} ({user.email}) submitted {payload.rating}-star feedback "
                f"[{payload.category}]: {row.title}"
            ),
        )
    )
    db.commit()
    db.refresh(row)
    loaded = (
        db.query(Feedback)
        .options(selectinload(Feedback.user))
        .filter(Feedback.id == row.id)
        .first()
    )
    return serialize_feedback(loaded)


@router.get("/mine", response_model=list[FeedbackResponse])
def list_my_feedback(
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[FeedbackResponse]:
    """List feedback items submitted by the signed-in user only."""
    user, _, _ = ctx
    rows = (
        db.query(Feedback)
        .options(selectinload(Feedback.user))
        .filter(Feedback.user_id == user.id)
        .order_by(Feedback.created_at.desc(), Feedback.id.desc())
        .all()
    )
    return [serialize_feedback(r) for r in rows]
