"""Re-evaluate automatic classifications and priorities when industry changes while preserving manual overrides (Stage 4)."""

from sqlalchemy.orm import Session, selectinload

from app.models import Email, Organization, Ticket, User
from app.services.classifier import classify_email
from app.services.email_intelligence import classify_email_intelligence
from app.services.industry_profiles import normalize_custom_config
from app.services.sentiment import analyze_urgency_and_sentiment, compute_email_flags


def reevaluate_emails_for_workspace(
    db: Session,
    *,
    organization: Organization,
    user: User | None = None,
) -> dict[str, int]:
    """Re-score automatic email fields using updated industry rules without touching manual overrides."""
    industry = (organization.industry or "ecommerce").strip().lower()
    custom_config = normalize_custom_config(organization.custom_config)
    prefs = user.preferences if user is not None and isinstance(user.preferences, dict) else {}
    threshold = float(prefs.get("needs_review_threshold", 65.0) or 65.0)

    emails = (
        db.query(Email)
        .options(selectinload(Email.ticket))
        .filter(Email.organization_id == organization.id)
        .order_by(Email.received_at.asc())
        .all()
    )

    updated_count = 0
    preserved_overrides = 0

    for em in emails:
        has_any_override = bool(
            em.manual_category_override
            or em.manual_priority_override
            or em.manual_flag_override
        )
        if has_any_override:
            preserved_overrides += 1

        context_text = em.ticket.summary if em.ticket else None
        intel = classify_email_intelligence(
            sender_email=em.sender_email,
            subject=em.subject,
            body=em.body,
            industry=industry,
            context_text=context_text,
            headers_json=em.headers_json,
            needs_review_threshold=threshold,
        )
        triage_cls = classify_email(
            em.subject,
            em.body,
            industry=industry,
            custom_config=custom_config,
        )

        effective_email_cat = em.email_category if em.manual_category_override else intel.email_category
        effective_support_cat = em.category if em.manual_category_override else triage_cls.category

        if not em.manual_category_override:
            em.email_category = intel.email_category
            em.category = triage_cls.category
            em.confidence = intel.confidence
            em.needs_review = intel.needs_review
        else:
            em.needs_review = False

        followup_count = em.ticket.followup_count if em.ticket else 0
        us_res = analyze_urgency_and_sentiment(
            em.subject,
            em.body,
            category=effective_support_cat,
            email_category=effective_email_cat,
            industry=industry,
            followup_count=followup_count,
            custom_config=custom_config,
        )
        if not em.manual_priority_override:
            em.urgency = us_res.urgency
            em.sentiment = us_res.sentiment

        if not em.manual_flag_override:
            em.flags = compute_email_flags(
                email_category=effective_email_cat,
                support_category=effective_support_cat,
                urgency=em.urgency,
                existing_flags=list(em.flags or []),
            )

        existing_tags = dict(em.reasoning_tags or {})
        existing_tags["email_intelligence"] = {
            "email_category": effective_email_cat,
            "confidence": em.confidence,
            "needs_review": em.needs_review,
            "tags": intel.reasoning_tags,
        }
        existing_tags["urgency"] = us_res.urgency_tags
        existing_tags["sentiment"] = us_res.sentiment_tags
        existing_tags["urgency_score"] = us_res.urgency_score
        existing_tags["urgency_factors"] = us_res.urgency_factors
        em.reasoning_tags = existing_tags

        if em.ticket is not None:
            if not em.ticket.manual_category_override and not em.manual_category_override:
                em.ticket.category = effective_support_cat
            if not em.ticket.manual_priority_override and not em.manual_priority_override:
                em.ticket.urgency = em.urgency
                em.ticket.urgency_score = us_res.urgency_score
                em.ticket.urgency_factors = us_res.urgency_factors

        updated_count += 1

    db.commit()
    return {
        "reevaluated_count": updated_count,
        "preserved_override_count": preserved_overrides,
    }
