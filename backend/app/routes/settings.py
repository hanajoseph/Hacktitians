"""Settings API routes for SLA deadlines, thresholds, and priority rules (TASK-10)."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Settings
from app.schemas import SettingsItemResponse, SettingsUpdateRequest

router = APIRouter(prefix="/api/settings", tags=["Settings"])

SETTING_LABELS = {
    "bug_report_critical": "Critical Bug Report",
    "bug_report_high": "High Bug Report",
    "bug_report": "Medium/Low Bug Report",
    "refund_request": "Refund Request",
    "general_inquiry": "General Inquiry",
    "spam": "Spam (No active SLA when 0h)",
}


def _to_response(row: Settings) -> SettingsItemResponse:
    return SettingsItemResponse(
        id=row.id,
        category=row.category,
        label=SETTING_LABELS.get(row.category, row.category),
        sla_hours=row.sla_hours,
        warning_minutes=row.warning_minutes,
        thread_similarity_threshold=row.thread_similarity_threshold,
        auto_escalate=row.auto_escalate,
    )


@router.get("", response_model=list[SettingsItemResponse])
def get_settings(db: Session = Depends(get_db)) -> list[SettingsItemResponse]:
    """Return all SLA and threading configuration rows."""
    rows = db.query(Settings).order_by(Settings.id.asc()).all()
    return [_to_response(row) for row in rows]


@router.put("", response_model=list[SettingsItemResponse])
def update_settings(
    payload: SettingsUpdateRequest,
    db: Session = Depends(get_db),
) -> list[SettingsItemResponse]:
    """Update SLA hours, warning minutes, similarity threshold, and auto-escalation rules."""
    existing_map = {row.category: row for row in db.query(Settings).all()}

    for item in payload.items:
        row = existing_map.get(item.category)
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Unknown settings category '{item.category}'.",
            )
        row.sla_hours = item.sla_hours
        row.warning_minutes = item.warning_minutes
        row.thread_similarity_threshold = item.thread_similarity_threshold
        row.auto_escalate = item.auto_escalate

    if payload.thread_similarity_threshold is not None:
        for row in existing_map.values():
            row.thread_similarity_threshold = payload.thread_similarity_threshold

    db.commit()
    rows = db.query(Settings).order_by(Settings.id.asc()).all()
    return [_to_response(row) for row in rows]
