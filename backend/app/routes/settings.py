"""Settings and Multi-Industry Profile API routes with Administrator RBAC enforcement."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db, seed_default_settings
from app.models import Organization, Settings, User, UserSession
from app.schemas import (
    ApplyIndustryRequest,
    CustomConfigPayload,
    SettingsItemResponse,
    SettingsUpdateRequest,
)
from app.services.auth import get_current_context, require_workspace_owner_or_admin
from app.services.industry_profiles import (
    get_industry_profile,
    get_sla_defaults_for_industry,
    list_all_industry_profiles,
    normalize_custom_config,
)
from app.services.reevaluate import reevaluate_emails_for_workspace

router = APIRouter(prefix="/api/settings", tags=["Settings"])

SETTING_LABELS = {
    "bug_report_critical": "Critical Bug / Outage SLA",
    "bug_report_high": "High Technical Issue SLA",
    "bug_report": "Medium/Low Bug Report SLA",
    "refund_request": "Refund / Billing SLA",
    "general_inquiry": "General / Domain Inquiry SLA",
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


def _ensure_org_settings(db: Session, org: Organization) -> list[Settings]:
    rows = (
        db.query(Settings)
        .filter(Settings.organization_id == org.id)
        .order_by(Settings.id.asc())
        .all()
    )
    if not rows:
        seed_default_settings(db, organization_id=org.id, industry=org.industry)
        rows = (
            db.query(Settings)
            .filter(Settings.organization_id == org.id)
            .order_by(Settings.id.asc())
            .all()
        )
    return rows


@router.get("", response_model=list[SettingsItemResponse])
def get_settings(
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[SettingsItemResponse]:
    """Return all SLA and threading configuration rows for the active organization."""
    _, _, active_org = ctx
    rows = _ensure_org_settings(db, active_org)
    return [_to_response(row) for row in rows]


@router.put("", response_model=list[SettingsItemResponse])
def update_settings(
    payload: SettingsUpdateRequest,
    ctx: tuple[User, UserSession, Organization] = Depends(require_workspace_owner_or_admin),
    db: Session = Depends(get_db),
) -> list[SettingsItemResponse]:
    """Update SLA hours, warning minutes, similarity threshold, and auto-escalation (Admin only)."""
    _, _, active_org = ctx
    rows = _ensure_org_settings(db, active_org)
    existing_map = {row.category: row for row in rows}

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
    updated = _ensure_org_settings(db, active_org)
    return [_to_response(row) for row in updated]


@router.get("/profiles")
def get_industry_profiles(
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
) -> dict:
    """Return built-in industry presets and the active workspace custom rules."""
    _, _, active_org = ctx
    active_spec = get_industry_profile(active_org.industry)
    return {
        "active_industry": active_spec.key,
        "active_profile": {
            "key": active_spec.key,
            "label": active_spec.label,
            "description": active_spec.description,
            "sample_dataset": active_spec.sample_dataset,
            "domain_categories": list(active_spec.domain_categories),
            "extraction_fields": list(active_spec.extraction_fields),
        },
        "custom_config": normalize_custom_config(active_org.custom_config),
        "profiles": list_all_industry_profiles(),
    }


@router.post("/apply-industry")
def apply_industry_profile(
    payload: ApplyIndustryRequest,
    ctx: tuple[User, UserSession, Organization] = Depends(require_workspace_owner_or_admin),
    db: Session = Depends(get_db),
) -> dict:
    """Switch active organization industry and optionally reset SLA rows to its defaults."""
    user, _, active_org = ctx
    active_org.industry = payload.industry
    user.industry = payload.industry
    if payload.apply_sla_defaults:
        rows = _ensure_org_settings(db, active_org)
        by_cat = {r.category: r for r in rows}
        for preset in get_sla_defaults_for_industry(payload.industry):
            row = by_cat.get(preset["category"])
            if row is not None:
                row.sla_hours = preset["sla_hours"]
                row.warning_minutes = preset["warning_minutes"]
                row.auto_escalate = preset["auto_escalate"]
    db.commit()
    db.refresh(active_org)
    reeval = reevaluate_emails_for_workspace(db, organization=active_org, user=user)
    updated_rows = _ensure_org_settings(db, active_org)
    spec = get_industry_profile(active_org.industry)
    return {
        "active_industry": spec.key,
        "sample_dataset": spec.sample_dataset,
        "settings": [_to_response(r) for r in updated_rows],
        "reevaluation": reeval,
    }


@router.put("/custom-config")
def update_custom_config(
    payload: CustomConfigPayload,
    ctx: tuple[User, UserSession, Organization] = Depends(require_workspace_owner_or_admin),
    db: Session = Depends(get_db),
) -> dict:
    """Save custom category rules, priority keywords, and routing rules (Admin only)."""
    _, _, active_org = ctx
    normalized = normalize_custom_config(payload.model_dump())
    active_org.custom_config = normalized
    db.commit()
    db.refresh(active_org)
    return {
        "status": "updated",
        "custom_config": normalized,
    }
