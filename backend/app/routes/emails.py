"""Email ingestion, bulk CSV/JSON upload, sample inbox, and retrieval routes."""

from datetime import datetime, timedelta, timezone
import csv
import io
import json
import math
import re
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from pydantic import ValidationError
from sqlalchemy import String, cast, func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.database import get_db, utc_now
from app.models import Activity, AuditLog, Email, Organization, Ticket, User, UserSession
from app.routes.tickets import serialize_ticket_summary
from app.schemas import (
    BulkEmailReadRequest,
    BulkPreviewResponse,
    BulkPreviewRow,
    BulkUploadFailure,
    BulkUploadResponse,
    DemoResetRequest,
    EmailFeedResponse,
    EmailIngestRequest,
    EmailIngestResponse,
    EmailOverrideUpdateRequest,
    EmailReadStateRequest,
    EmailResponse,
    ensure_utc,
)
from app.services.auth import get_current_context, require_workspace_owner_or_admin
from app.services.classifier import classify_email
from app.services.duplicate import (
    clean_email_body,
    compute_body_hash,
    compute_dedup_key,
    find_duplicate_email,
    normalize_subject,
)
from app.services.email_intelligence import classify_email_intelligence
from app.services.extractor import extract_email_info
from app.services.industry_profiles import get_industry_profile, normalize_custom_config
from app.services.outage_detector import detect_and_update_incidents
from app.services.sentiment import analyze_urgency_and_sentiment, compute_email_flags, max_urgency
from app.services.sla import as_utc, calculate_sla_deadline, format_ist, load_settings_map
from app.services.threading import find_matching_ticket

router = APIRouter(prefix="/api/emails", tags=["Emails"])

REPO_ROOT = Path(__file__).resolve().parents[3]
SAMPLE_DATA_DIR = REPO_ROOT / "sample_data"
SAMPLE_JSON_PATH = SAMPLE_DATA_DIR / "sample_emails.json"
SAMPLE_DATASET_FILES = {
    "default": "sample_emails.json",
    "personal": "sample_emails.json",
    "other": "sample_emails.json",
    "ecommerce": "sample_emails.json",
    "custom": "sample_emails.json",
    "healthcare": "sample_emails_healthcare.json",
    "education": "sample_emails_education.json",
    "it": "sample_emails_it.json",
    "corporate": "sample_emails_corporate.json",
}
HEADER_ALIASES = {
    "sender_email": ("sender_email", "from_email", "from", "customer_email", "email"),
    "sender_name": ("sender_name", "from_name", "customer_name", "name", "sender"),
    "subject": ("subject", "email_subject", "title"),
    "body": ("body", "email_body", "message", "content", "text"),
    "received_at": ("received_at", "received_date", "date", "timestamp", "created_at"),
    "message_id": ("message_id", "msg_id", "id"),
}


def _next_ticket_number(db: Session) -> str:
    """Generate the next sequential human-friendly ticket number (MP-1001+)."""
    max_id = db.query(func.max(Ticket.id)).scalar() or 0
    return f"MP-{1001 + max_id}"


def _serialize_email(row: Email) -> EmailResponse:
    base = EmailResponse.model_validate(row)
    ticket_num = row.ticket.ticket_number if getattr(row, "ticket", None) is not None else None
    return base.model_copy(
        update={
            "received_at_ist": format_ist(row.received_at),
            "ticket_number": ticket_num,
        }
    )


def process_single_email(
    db: Session,
    payload: EmailIngestRequest,
    *,
    organization_id: int | None = None,
    user_id: int | None = None,
    source: str = "manual",
    gmail_message_id: str | None = None,
    gmail_thread_id: str | None = None,
    recipient_email: str | None = None,
    html_body_safe: str | None = None,
    headers_json: dict | None = None,
) -> EmailIngestResponse:
    """Run the full deterministic pipeline for one validated email payload."""
    cleaned_body = clean_email_body(payload.body)
    body_hash = compute_body_hash(cleaned_body)
    dedup_key = compute_dedup_key(
        payload.sender_email,
        payload.subject,
        body_hash,
        organization_id=organization_id,
    )

    existing = find_duplicate_email(
        db,
        message_id=payload.message_id,
        dedup_key=dedup_key,
        organization_id=organization_id,
        gmail_message_id=gmail_message_id,
        user_id=user_id,
    )
    if existing is not None:
        db.add(
            Activity(
                user_id=user_id,
                organization_id=organization_id,
                ticket_id=existing.ticket_id,
                activity_type="duplicate_prevented",
                description=(
                    f"Blocked duplicate import from {payload.sender_email.strip()} "
                    f"for subject '{payload.subject.strip()}'."
                ),
            )
        )
        db.commit()
        existing_ticket = (
            db.query(Ticket).filter(Ticket.id == existing.ticket_id).first()
            if existing.ticket_id
            else None
        )
        return EmailIngestResponse(
            outcome="duplicate",
            is_duplicate=True,
            message="Duplicate email detected; existing record preserved.",
            email=_serialize_email(existing),
            ticket=serialize_ticket_summary(existing_ticket, db) if existing_ticket else None,
        )

    org = (
        db.query(Organization).filter(Organization.id == organization_id).first()
        if organization_id is not None
        else None
    )
    user_row = (
        db.query(User).filter(User.id == user_id).first()
        if user_id is not None
        else None
    )
    industry = org.industry if org is not None else "ecommerce"
    custom_config = normalize_custom_config(org.custom_config) if org is not None else None
    prefs = user_row.preferences if user_row and isinstance(user_row.preferences, dict) else {}
    needs_review_threshold = float(prefs.get("needs_review_threshold", 65.0) or 65.0)

    classification = classify_email(
        payload.subject,
        payload.body,
        industry=industry,
        custom_config=custom_config,
    )
    extracted = extract_email_info(
        sender_name=payload.sender_name,
        sender_email=payload.sender_email,
        subject=payload.subject,
        body=payload.body,
        category=classification.category,
        industry=industry,
    )
    received_at = ensure_utc(payload.received_at) or utc_now()
    clean_subject = payload.subject.strip()
    norm_subject = normalize_subject(clean_subject)
    settings_map = load_settings_map(db, organization_id=organization_id)

    thread_match = find_matching_ticket(
        db,
        sender_email=payload.sender_email,
        subject=clean_subject,
        body=cleaned_body,
        category=classification.category,
        order_id=extracted.order_id,
        account_id=extracted.account_id,
        gmail_thread_id=gmail_thread_id,
        organization_id=organization_id,
    )
    thread_context = (
        f"{thread_match.ticket.subject}\n{thread_match.ticket.summary or ''}"
        if thread_match is not None
        else None
    )
    intel = classify_email_intelligence(
        sender_email=payload.sender_email,
        subject=clean_subject,
        body=payload.body,
        industry=industry,
        context_text=thread_context,
        headers_json=headers_json,
        needs_review_threshold=needs_review_threshold,
    )

    followup_count_for_scoring = (
        thread_match.ticket.followup_count + 1 if thread_match is not None else 0
    )
    us_result = analyze_urgency_and_sentiment(
        payload.subject,
        payload.body,
        category=classification.category,
        email_category=intel.email_category,
        industry=industry,
        followup_count=followup_count_for_scoring,
        custom_config=custom_config,
    )
    email_flags = compute_email_flags(
        email_category=intel.email_category,
        support_category=classification.category,
        urgency=us_result.urgency,
    )

    try:
        if thread_match is not None:
            ticket = thread_match.ticket
            ticket.followup_count += 1
            previous_urgency = ticket.urgency
            if not ticket.manual_priority_override:
                ticket.urgency = max_urgency(ticket.urgency, us_result.urgency)
                ticket.urgency_score = max(float(ticket.urgency_score or 0.0), us_result.urgency_score)
                ticket.urgency_factors = us_result.urgency_factors
            ticket.sentiment = us_result.sentiment
            ticket.updated_at = received_at
            if not ticket.customer_name and extracted.sender_name:
                ticket.customer_name = extracted.sender_name
            if not ticket.order_id and extracted.order_id:
                ticket.order_id = extracted.order_id
            if not ticket.account_id and extracted.account_id:
                ticket.account_id = extracted.account_id
            if not ticket.phone and extracted.phone:
                ticket.phone = extracted.phone

            recalculated_deadline = calculate_sla_deadline(
                ticket.created_at,
                ticket.category,
                ticket.urgency,
                settings_map,
            )
            if recalculated_deadline is not None:
                existing_dl = as_utc(ticket.sla_deadline)
                ticket.sla_deadline = (
                    min(existing_dl, recalculated_deadline)
                    if existing_dl is not None
                    else recalculated_deadline
                )

            db.flush()

            email_row = Email(
                user_id=user_id,
                organization_id=organization_id,
                message_id=payload.message_id,
                gmail_message_id=gmail_message_id,
                gmail_thread_id=gmail_thread_id,
                recipient_email=recipient_email,
                html_body_safe=html_body_safe,
                headers_json=headers_json,
                source=source,
                sender_name=extracted.sender_name,
                sender_email=payload.sender_email.strip(),
                subject=clean_subject,
                body=payload.body,
                cleaned_body=cleaned_body,
                body_hash=body_hash,
                dedup_key=dedup_key,
                received_at=received_at,
                category=classification.category,
                email_category=intel.email_category,
                confidence=intel.confidence,
                urgency=us_result.urgency,
                sentiment=us_result.sentiment,
                flags=email_flags,
                needs_review=intel.needs_review,
                extracted_data=extracted.to_dict(),
                reasoning_tags={
                    "category": classification.reasoning_tags,
                    "category_scores": classification.scores,
                    "email_intelligence": {
                        "email_category": intel.email_category,
                        "confidence": intel.confidence,
                        "needs_review": intel.needs_review,
                        "tags": intel.reasoning_tags,
                    },
                    "urgency": us_result.urgency_tags,
                    "urgency_score": us_result.urgency_score,
                    "urgency_factors": us_result.urgency_factors,
                    "sentiment": us_result.sentiment_tags,
                    **({"domain_intent": classification.domain_intent} if classification.domain_intent else {}),
                    "threading": {
                        "matched_ticket": ticket.ticket_number,
                        "score": thread_match.score,
                        "reasons": thread_match.reasons,
                    },
                },
                ticket_id=ticket.id,
                is_duplicate=False,
            )
            db.add(email_row)
            db.flush()

            urgency_note = (
                f" (urgency escalated {previous_urgency} -> {ticket.urgency})"
                if ticket.urgency != previous_urgency
                else ""
            )
            db.add(
                Activity(
                    user_id=user_id,
                    organization_id=organization_id,
                    ticket_id=ticket.id,
                    activity_type="followup_merged",
                    description=(
                        f"Merged follow-up email #{email_row.id} into {ticket.ticket_number} "
                        f"(score={thread_match.score}){urgency_note}."
                    ),
                )
            )
            db.commit()
            db.refresh(email_row)
            db.refresh(ticket)

            return EmailIngestResponse(
                outcome="followup_merged",
                is_duplicate=False,
                message=f"Follow-up attached to existing ticket {ticket.ticket_number}.",
                email=_serialize_email(email_row),
                ticket=serialize_ticket_summary(ticket, settings_map=settings_map),
            )

        auto_create_enabled = bool(prefs.get("auto_create_tickets", True))
        combined_text = f"{payload.subject} {payload.body}".lower()
        has_support_signal = bool(
            re.search(
                r"\b(complaint|damaged|broken|cracked|missing|not arrived|delayed|delay|incorrect|"
                r"discrepancy|error|fail(?:ed|ure|ing)?|outage|unavailable|refund|warranty|"
                r"incident|emergency|unauthorized|suspicious|blocked|crash(?:ing)?|500|502|503)\b",
                combined_text,
            )
        )
        is_routine_update = bool(
            re.search(
                r"\b(duty roster|shift rotation|progress report|meeting confirmation|"
                r"product availability|in stock|updated requirements|feedback on the initial|"
                r"final website delivery|deployment approval)\b",
                combined_text,
            )
        )
        is_spam_auto_skip = (
            source in ("gmail", "demo_seed")
            and (classification.category == "spam" or intel.email_category == "spam")
        )
        is_non_support_intel = (
            is_spam_auto_skip
            or (
                intel.email_category in ("promotional", "personal", "notifications")
                and classification.category not in ("bug_report", "refund_request")
                and us_result.urgency not in ("critical", "high")
            )
            or (
                is_routine_update
                and not has_support_signal
                and classification.category not in ("bug_report", "refund_request")
                and us_result.urgency != "critical"
            )
        )
        if not auto_create_enabled or is_non_support_intel:
            email_row = Email(
                user_id=user_id,
                organization_id=organization_id,
                message_id=payload.message_id,
                gmail_message_id=gmail_message_id,
                gmail_thread_id=gmail_thread_id,
                recipient_email=recipient_email,
                html_body_safe=html_body_safe,
                headers_json=headers_json,
                source=source,
                sender_name=extracted.sender_name,
                sender_email=payload.sender_email.strip(),
                subject=clean_subject,
                body=payload.body,
                cleaned_body=cleaned_body,
                body_hash=body_hash,
                dedup_key=dedup_key,
                received_at=received_at,
                category=classification.category,
                email_category=intel.email_category,
                confidence=intel.confidence,
                urgency=us_result.urgency,
                sentiment=us_result.sentiment,
                flags=email_flags,
                needs_review=intel.needs_review,
                extracted_data=extracted.to_dict(),
                reasoning_tags={
                    "category": classification.reasoning_tags,
                    "category_scores": classification.scores,
                    "email_intelligence": {
                        "email_category": intel.email_category,
                        "confidence": intel.confidence,
                        "needs_review": intel.needs_review,
                        "tags": intel.reasoning_tags,
                    },
                    "urgency": us_result.urgency_tags,
                    "urgency_score": us_result.urgency_score,
                    "urgency_factors": us_result.urgency_factors,
                    "sentiment": us_result.sentiment_tags,
                    **({"domain_intent": classification.domain_intent} if classification.domain_intent else {}),
                },
                ticket_id=None,
                is_duplicate=False,
            )
            db.add(email_row)
            db.flush()
            db.add(
                Activity(
                    user_id=user_id,
                    organization_id=organization_id,
                    ticket_id=None,
                    activity_type="email_stored",
                    description=(
                        f"Stored {intel.email_category} email #{email_row.id} in Smart Inbox "
                        "without automatic support ticket creation."
                    ),
                )
            )
            db.commit()
            db.refresh(email_row)
            return EmailIngestResponse(
                outcome="email_only",
                is_duplicate=False,
                message=(
                    f"Saved {intel.email_category.replace('_', ' ')} email to Smart Inbox "
                    "(no support ticket needed)."
                ),
                email=_serialize_email(email_row),
                ticket=None,
            )

        sla_deadline = calculate_sla_deadline(
            received_at,
            classification.category,
            us_result.urgency,
            settings_map,
        )
        ticket = Ticket(
            user_id=user_id,
            organization_id=organization_id,
            ticket_number=_next_ticket_number(db),
            customer_email=payload.sender_email.strip(),
            customer_name=extracted.sender_name,
            subject=clean_subject,
            normalized_subject=norm_subject,
            category=classification.category,
            urgency=us_result.urgency,
            urgency_score=us_result.urgency_score,
            urgency_factors=us_result.urgency_factors,
            sentiment=us_result.sentiment,
            summary=extracted.summary,
            requested_action=extracted.requested_action,
            order_id=extracted.order_id,
            account_id=extracted.account_id,
            phone=extracted.phone,
            status="new",
            created_at=received_at,
            updated_at=received_at,
            sla_deadline=sla_deadline,
            followup_count=0,
        )
        db.add(ticket)
        db.flush()

        email_row = Email(
            user_id=user_id,
            organization_id=organization_id,
            message_id=payload.message_id,
            gmail_message_id=gmail_message_id,
            gmail_thread_id=gmail_thread_id,
            recipient_email=recipient_email,
            html_body_safe=html_body_safe,
            headers_json=headers_json,
            source=source,
            sender_name=extracted.sender_name,
            sender_email=payload.sender_email.strip(),
            subject=clean_subject,
            body=payload.body,
            cleaned_body=cleaned_body,
            body_hash=body_hash,
            dedup_key=dedup_key,
            received_at=received_at,
            category=classification.category,
            email_category=intel.email_category,
            confidence=intel.confidence,
            urgency=us_result.urgency,
            sentiment=us_result.sentiment,
            flags=email_flags,
            needs_review=intel.needs_review,
            extracted_data=extracted.to_dict(),
            reasoning_tags={
                "category": classification.reasoning_tags,
                "category_scores": classification.scores,
                "email_intelligence": {
                    "email_category": intel.email_category,
                    "confidence": intel.confidence,
                    "needs_review": intel.needs_review,
                    "tags": intel.reasoning_tags,
                },
                "urgency": us_result.urgency_tags,
                "urgency_score": us_result.urgency_score,
                "urgency_factors": us_result.urgency_factors,
                "sentiment": us_result.sentiment_tags,
                **({"domain_intent": classification.domain_intent} if classification.domain_intent else {}),
            },
            ticket_id=ticket.id,
            is_duplicate=False,
        )
        db.add(email_row)
        db.flush()

        db.add(
            Activity(
                user_id=user_id,
                organization_id=organization_id,
                ticket_id=ticket.id,
                activity_type="ticket_created",
                description=(
                    f"Created ticket {ticket.ticket_number} from email #{email_row.id} "
                    f"({ticket.category}, urgency={ticket.urgency})."
                ),
            )
        )
        for rule in (custom_config or {}).get("routing_rules") or []:
            if rule.get("match_category") == ticket.category and rule.get("match_urgency") in (
                "any",
                ticket.urgency,
            ):
                db.add(
                    Activity(
                        user_id=user_id,
                        organization_id=organization_id,
                        ticket_id=ticket.id,
                        activity_type="routing_applied",
                        description=(
                            f"Routing rule queued {ticket.ticket_number} to '{rule.get('assign_queue')}'."
                        ),
                    )
                )
                break
        db.commit()
        db.refresh(email_row)
        db.refresh(ticket)
        if organization_id is not None and ticket.category != "spam":
            detect_and_update_incidents(
                db, organization_id=organization_id, user_id=user_id
            )
            db.refresh(ticket)
    except IntegrityError:
        db.rollback()
        existing_race = find_duplicate_email(
            db,
            message_id=payload.message_id,
            dedup_key=dedup_key,
            organization_id=organization_id,
        )
        if existing_race is not None:
            existing_ticket = (
                db.query(Ticket).filter(Ticket.id == existing_race.ticket_id).first()
                if existing_race.ticket_id
                else None
            )
            return EmailIngestResponse(
                outcome="duplicate",
                is_duplicate=True,
                message="Duplicate email detected; existing record preserved.",
                email=_serialize_email(existing_race),
                ticket=(
                    serialize_ticket_summary(existing_ticket, settings_map=settings_map)
                    if existing_ticket
                    else None
                ),
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email conflicts with an existing record.",
        )

    return EmailIngestResponse(
        outcome="ticket_created",
        is_duplicate=False,
        message=f"Email ingested and ticket {ticket.ticket_number} created.",
        email=_serialize_email(email_row),
        ticket=serialize_ticket_summary(ticket, settings_map=settings_map),
    )


def _process_batch(
    db: Session,
    raw_items: list[dict],
    *,
    organization_id: int | None = None,
    user_id: int | None = None,
    source: str = "upload",
) -> BulkUploadResponse:
    """Validate and process a sequence of raw email dicts with per-row error capture."""
    created_count = 0
    followup_count = 0
    duplicate_count = 0
    email_only_count = 0
    failures: list[BulkUploadFailure] = []
    results: list[EmailIngestResponse] = []
    base_now = utc_now()

    for idx, item in enumerate(raw_items, start=1):
        if not isinstance(item, dict):
            failures.append(
                BulkUploadFailure(
                    row_index=idx,
                    error="Row must be an object with sender_email, subject, and body.",
                )
            )
            continue

        row_data = dict(item)
        hours_ago = row_data.pop("hours_ago", None)
        resolved_after = row_data.pop("sample_resolved_hours_after", None)
        if not row_data.get("received_at") and hours_ago is not None:
            try:
                row_data["received_at"] = base_now - timedelta(hours=float(hours_ago))
            except (TypeError, ValueError):
                pass
        elif row_data.get("received_at") == "":
            row_data["received_at"] = None

        try:
            payload = EmailIngestRequest.model_validate(row_data)
        except ValidationError as exc:
            first_err = exc.errors()[0]
            field = ".".join(str(part) for part in first_err.get("loc", []))
            msg = f"{field}: {first_err.get('msg')}" if field else first_err.get("msg", "Invalid row")
            failures.append(
                BulkUploadFailure(
                    row_index=idx,
                    subject=str(row_data.get("subject")) if row_data.get("subject") else None,
                    sender_email=(
                        str(row_data.get("sender_email")) if row_data.get("sender_email") else None
                    ),
                    error=msg,
                )
            )
            continue

        outcome_res = process_single_email(
            db,
            payload,
            organization_id=organization_id,
            user_id=user_id,
            source=source,
        )
        if (
            resolved_after is not None
            and outcome_res.outcome == "ticket_created"
            and outcome_res.ticket is not None
        ):
            try:
                delay_hours = float(resolved_after)
                ticket_row = db.query(Ticket).filter(Ticket.id == outcome_res.ticket.id).first()
                if ticket_row is not None and ticket_row.status != "resolved":
                    resolved_ts = as_utc(ticket_row.created_at) + timedelta(hours=delay_hours)
                    ticket_row.status = "resolved"
                    ticket_row.resolved_at = min(resolved_ts, base_now)
                    ticket_row.updated_at = ticket_row.resolved_at
                    db.add(
                        Activity(
                            user_id=user_id,
                            organization_id=organization_id,
                            ticket_id=ticket_row.id,
                            activity_type="ticket_resolved",
                            description=f"Sample ticket {ticket_row.ticket_number} marked resolved for demo.",
                        )
                    )
                    db.commit()
                    db.refresh(ticket_row)
                    outcome_res = outcome_res.model_copy(
                        update={"ticket": serialize_ticket_summary(ticket_row, db)}
                    )
            except (TypeError, ValueError):
                pass

        results.append(outcome_res)
        if outcome_res.outcome == "ticket_created":
            created_count += 1
        elif outcome_res.outcome == "followup_merged":
            followup_count += 1
        elif outcome_res.outcome == "duplicate":
            duplicate_count += 1
        elif outcome_res.outcome == "email_only":
            email_only_count += 1

    return BulkUploadResponse(
        total_rows=len(raw_items),
        created_count=created_count,
        followup_count=followup_count,
        duplicate_count=duplicate_count,
        email_only_count=email_only_count,
        failed_count=len(failures),
        failures=failures,
        results=results,
    )


@router.post(
    "/ingest",
    response_model=EmailIngestResponse,
    status_code=status.HTTP_201_CREATED,
)
def ingest_email(
    payload: EmailIngestRequest,
    response: Response,
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> EmailIngestResponse:
    """Validate, analyze, suppress duplicates, thread/create ticket, and set SLA."""
    user, _, active_org = ctx
    result = process_single_email(
        db, payload, organization_id=active_org.id, user_id=user.id, source="manual"
    )
    if result.is_duplicate:
        response.status_code = status.HTTP_200_OK
    return result


def _resolve_field_mapping(
    detected_columns: list[str],
    field_mapping_raw: str | None,
) -> dict[str, str]:
    """Build target_field -> source_column mapping from explicit overrides and safe aliases."""
    lower_to_actual = {col.strip().lower(): col for col in detected_columns if col}
    mapping: dict[str, str] = {}

    for target, aliases in HEADER_ALIASES.items():
        for alias in aliases:
            if alias in lower_to_actual:
                mapping[target] = lower_to_actual[alias]
                break

    if field_mapping_raw and field_mapping_raw.strip():
        try:
            parsed_map = json.loads(field_mapping_raw)
        except json.JSONDecodeError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid field_mapping JSON: {exc.msg}",
            ) from exc
        if isinstance(parsed_map, dict):
            for target, source in parsed_map.items():
                if target in HEADER_ALIASES and source and str(source).strip():
                    mapping[target] = str(source).strip()

    return mapping


def _apply_field_mapping(raw_items: list[dict], resolved_mapping: dict[str, str]) -> list[dict]:
    """Map uploaded row keys to canonical EmailIngestRequest fields cleanly."""
    if not resolved_mapping:
        return raw_items
    mapped_items: list[dict] = []
    for item in raw_items:
        if not isinstance(item, dict):
            mapped_items.append(item)
            continue
        row_copy = dict(item)
        for target_field, source_col in resolved_mapping.items():
            if source_col in item and target_field not in row_copy:
                row_copy[target_field] = item.get(source_col)
            elif source_col in item and source_col != target_field:
                row_copy[target_field] = item.get(source_col)
        mapped_items.append(row_copy)
    return mapped_items


async def _parse_uploaded_file(
    file: UploadFile,
    field_mapping_raw: str | None = None,
) -> tuple[list[dict], list[str], dict[str, str]]:
    """Decode, parse, validate structure, and apply field mapping for CSV/JSON uploads."""
    filename = (file.filename or "").lower()
    raw_bytes = await file.read()
    if not raw_bytes.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File must be UTF-8 encoded.",
        ) from exc

    detected_columns: list[str] = []
    if filename.endswith(".json") or file.content_type == "application/json":
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid JSON syntax: {exc.msg}",
            ) from exc
        if isinstance(parsed, dict) and isinstance(parsed.get("emails"), list):
            items = parsed["emails"]
        elif isinstance(parsed, list):
            items = parsed
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="JSON file must be an array of email objects or {'emails': [...]}.",
            )
        seen_cols: list[str] = []
        for row in items[:20]:
            if isinstance(row, dict):
                for k in row.keys():
                    if str(k) not in seen_cols:
                        seen_cols.append(str(k))
        detected_columns = seen_cols
    elif filename.endswith(".csv") or "csv" in (file.content_type or ""):
        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="CSV file must include a header row.",
            )
        detected_columns = [str(c) for c in reader.fieldnames if c]
        items = [dict(row) for row in reader]
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file type. Please upload a .csv or .json file.",
        )

    if not items:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No email records found in uploaded file.",
        )

    resolved_mapping = _resolve_field_mapping(detected_columns, field_mapping_raw)
    mapped_items = _apply_field_mapping(items, resolved_mapping)
    return mapped_items, detected_columns, resolved_mapping


@router.post("/preview", response_model=BulkPreviewResponse)
async def preview_emails_file(
    file: UploadFile = File(...),
    field_mapping: str | None = Form(default=None),
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> BulkPreviewResponse:
    """Validate and preview CSV/JSON rows and detect duplicates before importing."""
    _, _, active_org = ctx
    items, detected_columns, resolved_mapping = await _parse_uploaded_file(file, field_mapping)

    valid_count = 0
    duplicate_count = 0
    invalid_count = 0
    preview_rows: list[BulkPreviewRow] = []
    seen_dedup_keys: set[str] = set()
    seen_message_ids: set[str] = set()

    for idx, raw_row in enumerate(items, start=1):
        if not isinstance(raw_row, dict):
            invalid_count += 1
            if len(preview_rows) < 100:
                preview_rows.append(
                    BulkPreviewRow(
                        row_index=idx,
                        status="invalid",
                        error="Row must be an object with sender_email, subject, and body.",
                    )
                )
            continue

        row_data = dict(raw_row)
        row_data.pop("hours_ago", None)
        row_data.pop("sample_resolved_hours_after", None)
        if row_data.get("received_at") == "":
            row_data["received_at"] = None

        try:
            payload = EmailIngestRequest.model_validate(row_data)
        except ValidationError as exc:
            first_err = exc.errors()[0]
            field = ".".join(str(part) for part in first_err.get("loc", []))
            msg = f"{field}: {first_err.get('msg')}" if field else first_err.get("msg", "Invalid row")
            invalid_count += 1
            if len(preview_rows) < 100:
                preview_rows.append(
                    BulkPreviewRow(
                        row_index=idx,
                        status="invalid",
                        sender_name=str(row_data.get("sender_name")) if row_data.get("sender_name") else None,
                        sender_email=str(row_data.get("sender_email")) if row_data.get("sender_email") else None,
                        subject=str(row_data.get("subject")) if row_data.get("subject") else None,
                        received_at=str(row_data.get("received_at")) if row_data.get("received_at") else None,
                        error=msg,
                    )
                )
            continue

        body_hash = compute_body_hash(payload.body)
        dedup_key = compute_dedup_key(
            payload.sender_email,
            payload.subject,
            body_hash,
            organization_id=active_org.id,
        )
        msg_id_norm = payload.message_id.strip() if payload.message_id else None
        existing = find_duplicate_email(
            db,
            message_id=msg_id_norm,
            dedup_key=dedup_key,
            organization_id=active_org.id,
        )
        is_dup = (
            existing is not None
            or dedup_key in seen_dedup_keys
            or (msg_id_norm is not None and msg_id_norm in seen_message_ids)
        )

        if is_dup:
            duplicate_count += 1
            row_status = "duplicate"
        else:
            valid_count += 1
            row_status = "ready"
            seen_dedup_keys.add(dedup_key)
            if msg_id_norm is not None:
                seen_message_ids.add(msg_id_norm)

        if len(preview_rows) < 100:
            preview_rows.append(
                BulkPreviewRow(
                    row_index=idx,
                    status=row_status,
                    sender_name=payload.sender_name,
                    sender_email=payload.sender_email,
                    subject=payload.subject,
                    received_at=payload.received_at.isoformat() if payload.received_at else None,
                    error="Duplicate of existing or earlier row" if is_dup else None,
                )
            )

    return BulkPreviewResponse(
        filename=file.filename or "upload",
        total_rows=len(items),
        valid_count=valid_count,
        duplicate_count=duplicate_count,
        invalid_count=invalid_count,
        detected_columns=detected_columns,
        resolved_mapping=resolved_mapping,
        rows=preview_rows,
    )


@router.post("/upload", response_model=BulkUploadResponse)
async def upload_emails_file(
    file: UploadFile = File(...),
    field_mapping: str | None = Form(default=None),
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> BulkUploadResponse:
    """Upload and process a CSV or JSON file of emails with per-row validation."""
    user, _, active_org = ctx
    items, _, _ = await _parse_uploaded_file(file, field_mapping)
    return _process_batch(db, items, organization_id=active_org.id, user_id=user.id, source="upload")


@router.post("/load-samples", response_model=BulkUploadResponse)
def load_sample_emails(
    dataset: str = Query(default="default"),
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> BulkUploadResponse:
    """Load synthetic sample dataset (PS01 default or industry-specific) into the active org."""
    user, _, active_org = ctx
    requested = (dataset or "default").strip().lower()
    if requested == "active_industry":
        requested = get_industry_profile(active_org.industry).sample_dataset

    filename = SAMPLE_DATASET_FILES.get(requested)
    if filename is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown sample dataset '{dataset}'.",
        )
    target_path = SAMPLE_DATA_DIR / filename
    if not target_path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Sample dataset file sample_data/{filename} not found.",
        )
    try:
        raw_items = json.loads(target_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to read sample dataset: {exc}",
        ) from exc

    return _process_batch(db, raw_items, organization_id=active_org.id, user_id=user.id, source="sample")


@router.post("/reset-demo")
def reset_demo_data(
    payload: DemoResetRequest,
    ctx: tuple[User, UserSession, Organization] = Depends(require_workspace_owner_or_admin),
    db: Session = Depends(get_db),
) -> dict[str, int | str]:
    """Clear emails, tickets, and activities for the active org (Administrator only)."""
    _, _, active_org = ctx
    if not payload.confirm:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit confirmation (confirm=true) is required to reset demo data.",
        )

    deleted_activities = (
        db.query(Activity).filter(Activity.organization_id == active_org.id).delete()
    )
    deleted_emails = db.query(Email).filter(Email.organization_id == active_org.id).delete()
    deleted_tickets = db.query(Ticket).filter(Ticket.organization_id == active_org.id).delete()
    db.commit()
    return {
        "status": "reset",
        "deleted_activities": deleted_activities,
        "deleted_emails": deleted_emails,
        "deleted_tickets": deleted_tickets,
    }


@router.post("/re-evaluate")
def trigger_email_reevaluation(
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict:
    """Re-evaluate automatic classifications and priorities while preserving manual overrides."""
    from app.services.reevaluate import reevaluate_emails_for_workspace

    user, _, active_org = ctx
    result = reevaluate_emails_for_workspace(db, organization=active_org, user=user)
    return {"status": "completed", **result}


def _parse_date_bound(raw: str | None, *, is_end: bool = False) -> datetime | None:
    """Parse an ISO date or datetime bound into UTC (date-only end spans through 23:59:59)."""
    if not raw or not raw.strip():
        return None
    cleaned = raw.strip()
    try:
        if len(cleaned) == 10 and cleaned[4] == "-" and cleaned[7] == "-":
            parsed = datetime.strptime(cleaned, "%Y-%m-%d")
            if is_end:
                parsed = parsed.replace(hour=23, minute=59, second=59, microsecond=999999)
            return ensure_utc(parsed)
        dt = datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
        return ensure_utc(dt)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Invalid date filter '{raw}'. Use YYYY-MM-DD or ISO-8601 format.",
        ) from exc


URGENCY_SORT_CRITICAL = {"critical": 0, "high": 1, "medium": 2, "low": 3}
URGENCY_SORT_LOW = {"low": 0, "medium": 1, "high": 2, "critical": 3}


def _email_sort_key(row: Email, sort_by: str) -> tuple:
    ts = as_utc(row.received_at).timestamp() if row.received_at else 0.0
    flags = set(row.flags or [])
    if sort_by == "oldest":
        return (ts, row.id)
    if sort_by in ("critical_to_low", "high_to_low"):
        return (URGENCY_SORT_CRITICAL.get(row.urgency, 4), -ts, -row.id)
    if sort_by == "low_to_high":
        return (URGENCY_SORT_LOW.get(row.urgency, 4), -ts, -row.id)
    if sort_by == "important_first":
        is_imp = 0 if "important" in flags else 1
        return (is_imp, URGENCY_SORT_CRITICAL.get(row.urgency, 4), -ts, -row.id)
    if sort_by == "urgent_first":
        is_urg = 0 if ("urgent" in flags or "critical" in flags or row.urgency in ("critical", "high")) else 1
        return (is_urg, URGENCY_SORT_CRITICAL.get(row.urgency, 4), -ts, -row.id)
    # Default: newest
    return (-ts, -row.id)


def _query_filtered_emails(
    db: Session,
    organization_id: int,
    *,
    category: str | None = None,
    email_category: str | None = None,
    needs_review: bool | None = None,
    urgency: str | None = None,
    sentiment: str | None = None,
    read_status: str | None = None,
    flag: str | None = None,
    source: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    q: str | None = None,
    sort_by: str = "newest",
) -> list[Email]:
    """Query, filter, search, and sort emails within the user's workspace."""
    query = (
        db.query(Email)
        .options(selectinload(Email.ticket))
        .outerjoin(Ticket, Email.ticket_id == Ticket.id)
        .filter(Email.organization_id == organization_id)
    )
    if category:
        query = query.filter(Email.category == category)
    if email_category:
        query = query.filter(Email.email_category == email_category)
    if needs_review is not None:
        query = query.filter(Email.needs_review.is_(needs_review))
    if urgency:
        query = query.filter(Email.urgency == urgency)
    if sentiment:
        query = query.filter(Email.sentiment == sentiment)
    if source:
        query = query.filter(Email.source == source)

    rs = (read_status or "").strip().lower()
    if rs == "read":
        query = query.filter(Email.is_read.is_(True))
    elif rs == "unread":
        query = query.filter(Email.is_read.is_(False))
    elif rs == "not_opened":
        query = query.filter(Email.is_opened.is_(False))

    dt_from = _parse_date_bound(date_from, is_end=False)
    dt_to = _parse_date_bound(date_to, is_end=True)
    if dt_from is not None:
        query = query.filter(Email.received_at >= dt_from)
    if dt_to is not None:
        query = query.filter(Email.received_at <= dt_to)

    if q and q.strip():
        terms = [t for t in q.strip().split() if t]
        for term in terms:
            pattern = f"%{term}%"
            query = query.filter(
                or_(
                    Email.sender_email.ilike(pattern),
                    Email.sender_name.ilike(pattern),
                    Email.subject.ilike(pattern),
                    Email.body.ilike(pattern),
                    Email.category.ilike(pattern),
                    Email.email_category.ilike(pattern),
                    Email.urgency.ilike(pattern),
                    Ticket.ticket_number.ilike(pattern),
                    cast(Email.extracted_data, String).ilike(pattern),
                )
            )

    if flag and flag.strip():
        target_flag = flag.strip().lower()
        query = query.filter(cast(Email.flags, String).ilike(f'%"{target_flag}"%'))

    rows = query.order_by(Email.received_at.desc(), Email.id.desc()).all()
    if flag and flag.strip():
        target_flag = flag.strip().lower()
        rows = [r for r in rows if target_flag in [str(x).lower() for x in (r.flags or [])]]

    normalized_sort = (sort_by or "newest").strip().lower()
    if normalized_sort != "newest":
        rows.sort(key=lambda r: _email_sort_key(r, normalized_sort))
    return rows


@router.get("/feed", response_model=EmailFeedResponse)
def list_emails_feed(
    category: str | None = Query(default=None),
    email_category: str | None = Query(default=None),
    needs_review: bool | None = Query(default=None),
    urgency: str | None = Query(default=None),
    sentiment: str | None = Query(default=None),
    read_status: str | None = Query(default=None),
    flag: str | None = Query(default=None),
    source: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    q: str | None = Query(default=None),
    sort_by: str = Query(default="newest"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> EmailFeedResponse:
    """Paginated, filtered, and sorted email feed with accurate unread/opened counters."""
    _, _, active_org = ctx
    rows = _query_filtered_emails(
        db,
        active_org.id,
        category=category,
        email_category=email_category,
        needs_review=needs_review,
        urgency=urgency,
        sentiment=sentiment,
        read_status=read_status,
        flag=flag,
        source=source,
        date_from=date_from,
        date_to=date_to,
        q=q,
        sort_by=sort_by,
    )
    total = len(rows)
    total_unread = (
        db.query(Email)
        .filter(Email.organization_id == active_org.id, Email.is_read.is_(False))
        .count()
    )
    total_not_opened = (
        db.query(Email)
        .filter(Email.organization_id == active_org.id, Email.is_opened.is_(False))
        .count()
    )
    total_pages = max(1, math.ceil(total / page_size)) if total else 1
    safe_page = min(page, total_pages)
    start = (safe_page - 1) * page_size
    sliced = rows[start : start + page_size]

    return EmailFeedResponse(
        items=[_serialize_email(row) for row in sliced],
        total=total,
        unread_count=total_unread,
        not_opened_count=total_not_opened,
        page=safe_page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get("/search")
def search_inbox_and_tickets(
    q: str = Query(default="", max_length=200),
    limit: int = Query(default=8, ge=1, le=25),
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict:
    """Global multi-entity search across emails, tickets, order IDs, account IDs, and subjects."""
    _, _, active_org = ctx
    if not q or not q.strip():
        return {"emails": [], "tickets": [], "total_matches": 0}

    email_rows = _query_filtered_emails(db, active_org.id, q=q)
    ticket_query = db.query(Ticket).filter(Ticket.organization_id == active_org.id)
    for term in [t for t in q.strip().split() if t]:
        pat = f"%{term}%"
        ticket_query = ticket_query.filter(
            or_(
                Ticket.ticket_number.ilike(pat),
                Ticket.customer_email.ilike(pat),
                Ticket.customer_name.ilike(pat),
                Ticket.subject.ilike(pat),
                Ticket.summary.ilike(pat),
                Ticket.order_id.ilike(pat),
                Ticket.account_id.ilike(pat),
                Ticket.category.ilike(pat),
                Ticket.urgency.ilike(pat),
            )
        )
    ticket_rows = ticket_query.order_by(Ticket.updated_at.desc(), Ticket.id.desc()).limit(limit).all()

    return {
        "emails": [
            {
                "id": e.id,
                "subject": e.subject,
                "sender_name": e.sender_name,
                "sender_email": e.sender_email,
                "email_category": e.email_category,
                "urgency": e.urgency,
                "is_read": e.is_read,
                "ticket_id": e.ticket_id,
                "ticket_number": e.ticket.ticket_number if e.ticket else None,
            }
            for e in email_rows[:limit]
        ],
        "tickets": [
            {
                "id": t.id,
                "ticket_number": t.ticket_number,
                "subject": t.subject,
                "customer_name": t.customer_name,
                "customer_email": t.customer_email,
                "urgency": t.urgency,
                "status": t.status,
                "order_id": t.order_id,
            }
            for t in ticket_rows
        ],
        "total_matches": len(email_rows) + len(ticket_rows),
    }


@router.get("", response_model=list[EmailResponse])
def list_emails(
    response: Response,
    category: str | None = Query(default=None),
    email_category: str | None = Query(default=None),
    needs_review: bool | None = Query(default=None),
    urgency: str | None = Query(default=None),
    sentiment: str | None = Query(default=None),
    read_status: str | None = Query(default=None),
    flag: str | None = Query(default=None),
    source: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    q: str | None = Query(default=None),
    sort_by: str = Query(default="newest"),
    page: int | None = Query(default=None, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[EmailResponse]:
    """List ingested emails in the active workspace with combined search, filtering, and sorting."""
    _, _, active_org = ctx
    rows = _query_filtered_emails(
        db,
        active_org.id,
        category=category,
        email_category=email_category,
        needs_review=needs_review,
        urgency=urgency,
        sentiment=sentiment,
        read_status=read_status,
        flag=flag,
        source=source,
        date_from=date_from,
        date_to=date_to,
        q=q,
        sort_by=sort_by,
    )
    unread_count = sum(1 for r in rows if not r.is_read)
    response.headers["X-Total-Count"] = str(len(rows))
    response.headers["X-Unread-Count"] = str(unread_count)
    if page is not None:
        start = (page - 1) * page_size
        rows = rows[start : start + page_size]
    return [_serialize_email(row) for row in rows]


@router.post("/bulk-read")
def bulk_update_read_state(
    payload: BulkEmailReadRequest,
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, int | bool]:
    """Mark multiple selected emails as read or unread cleanly in one transaction."""
    _, _, active_org = ctx
    rows = (
        db.query(Email)
        .filter(Email.organization_id == active_org.id, Email.id.in_(payload.email_ids))
        .all()
    )
    now = utc_now()
    for row in rows:
        row.is_read = payload.is_read
        if payload.is_read and not row.is_opened:
            row.is_opened = True
            row.opened_at = now
    db.commit()
    return {"updated_count": len(rows), "is_read": payload.is_read}


@router.get("/{email_id}", response_model=EmailResponse)
def get_email(
    email_id: int,
    mark_read: bool = Query(default=False),
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> EmailResponse:
    """Retrieve a single ingested email; optionally mark opened/read when opened by user."""
    user, _, active_org = ctx
    row = (
        db.query(Email)
        .options(selectinload(Email.ticket))
        .filter(Email.id == email_id, Email.organization_id == active_org.id)
        .first()
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Email {email_id} not found.",
        )
    if mark_read:
        prefs = user.preferences if isinstance(user.preferences, dict) else {}
        row.is_opened = True
        if row.opened_at is None:
            row.opened_at = utc_now()
        if prefs.get("mark_read_on_open", True):
            row.is_read = True
        db.commit()
        db.refresh(row)
    return _serialize_email(row)


@router.post("/{email_id}/open", response_model=EmailResponse)
def open_email(
    email_id: int,
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> EmailResponse:
    """Record that the user opened this email and auto-mark read per user preferences."""
    user, _, active_org = ctx
    row = (
        db.query(Email)
        .options(selectinload(Email.ticket))
        .filter(Email.id == email_id, Email.organization_id == active_org.id)
        .first()
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Email {email_id} not found.",
        )
    prefs = user.preferences if isinstance(user.preferences, dict) else {}
    row.is_opened = True
    if row.opened_at is None:
        row.opened_at = utc_now()
    if prefs.get("mark_read_on_open", True):
        row.is_read = True
    db.commit()
    db.refresh(row)
    return _serialize_email(row)


@router.post("/{email_id}/create-ticket", response_model=EmailIngestResponse)
def create_ticket_from_email(
    email_id: int,
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> EmailIngestResponse:
    """Manually promote an inbox-only email into a tracked Support Ticket (or return existing)."""
    user, _, active_org = ctx
    row = (
        db.query(Email)
        .options(selectinload(Email.ticket))
        .filter(Email.id == email_id, Email.organization_id == active_org.id)
        .first()
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Email {email_id} not found.",
        )
    settings_map = load_settings_map(db, organization_id=active_org.id)
    if row.ticket is not None:
        return EmailIngestResponse(
            outcome="ticket_exists",
            is_duplicate=False,
            message=f"Email already linked to ticket {row.ticket.ticket_number}.",
            email=_serialize_email(row),
            ticket=serialize_ticket_summary(row.ticket, settings_map=settings_map),
        )

    extracted = extract_email_info(
        sender_name=row.sender_name,
        sender_email=row.sender_email,
        subject=row.subject,
        body=row.body,
        category=row.category,
        industry=active_org.industry,
    )
    created_at = as_utc(row.received_at) or utc_now()
    sla_deadline = calculate_sla_deadline(created_at, row.category, row.urgency, settings_map)
    ticket = Ticket(
        user_id=row.user_id or user.id,
        organization_id=active_org.id,
        ticket_number=_next_ticket_number(db),
        customer_email=row.sender_email,
        customer_name=row.sender_name,
        subject=row.subject,
        normalized_subject=normalize_subject(row.subject),
        category=row.category,
        urgency=row.urgency,
        urgency_score=float((row.reasoning_tags or {}).get("urgency_score") or 40.0),
        urgency_factors=(row.reasoning_tags or {}).get("urgency_factors"),
        sentiment=row.sentiment,
        summary=extracted.summary,
        requested_action=extracted.requested_action,
        order_id=extracted.order_id,
        account_id=extracted.account_id,
        phone=extracted.phone,
        status="new",
        created_at=created_at,
        updated_at=utc_now(),
        sla_deadline=sla_deadline,
        followup_count=0,
    )
    db.add(ticket)
    db.flush()
    row.ticket_id = ticket.id
    db.add(
        Activity(
            user_id=user.id,
            organization_id=active_org.id,
            ticket_id=ticket.id,
            activity_type="ticket_created",
            description=f"Manually created ticket {ticket.ticket_number} from inbox email #{row.id}.",
        )
    )
    db.commit()
    db.refresh(row)
    db.refresh(ticket)
    if ticket.category != "spam":
        detect_and_update_incidents(
            db, organization_id=active_org.id, user_id=user.id
        )
        db.refresh(ticket)
    return EmailIngestResponse(
        outcome="ticket_created",
        is_duplicate=False,
        message=f"Created ticket {ticket.ticket_number} from email.",
        email=_serialize_email(row),
        ticket=serialize_ticket_summary(ticket, settings_map=settings_map),
    )


@router.patch("/{email_id}/read", response_model=EmailResponse)
def set_email_read_state(
    email_id: int,
    payload: EmailReadStateRequest,
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> EmailResponse:
    """Manually mark an email read or unread and persist in SQLite."""
    _, _, active_org = ctx
    row = (
        db.query(Email)
        .options(selectinload(Email.ticket))
        .filter(Email.id == email_id, Email.organization_id == active_org.id)
        .first()
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Email {email_id} not found.",
        )
    row.is_read = payload.is_read
    if payload.is_read and not row.is_opened:
        row.is_opened = True
        row.opened_at = utc_now()
    db.commit()
    db.refresh(row)
    return _serialize_email(row)


@router.patch("/{email_id}", response_model=EmailResponse)
def override_email_classification(
    email_id: int,
    payload: EmailOverrideUpdateRequest,
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> EmailResponse:
    """Manually recategorize an email, override priority/flags, or resolve Needs Review."""
    user, _, active_org = ctx
    row = (
        db.query(Email)
        .options(selectinload(Email.ticket))
        .filter(Email.id == email_id, Email.organization_id == active_org.id)
        .first()
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Email {email_id} not found.",
        )

    audit_entries: list[AuditLog] = []

    if payload.email_category is not None and payload.email_category != row.email_category:
        audit_entries.append(
            AuditLog(
                user_id=user.id,
                organization_id=active_org.id,
                entity_type="email",
                entity_id=row.id,
                ticket_id=row.ticket_id,
                email_id=row.id,
                action="manual_recategorize",
                field_name="email_category",
                previous_value=row.email_category,
                new_value=payload.email_category,
                reason=payload.reason,
            )
        )
        row.email_category = payload.email_category
        row.manual_category_override = True
        row.needs_review = False

    if payload.category is not None and payload.category != row.category:
        audit_entries.append(
            AuditLog(
                user_id=user.id,
                organization_id=active_org.id,
                entity_type="email",
                entity_id=row.id,
                ticket_id=row.ticket_id,
                email_id=row.id,
                action="manual_recategorize",
                field_name="category",
                previous_value=row.category,
                new_value=payload.category,
                reason=payload.reason,
            )
        )
        row.category = payload.category
        row.manual_category_override = True
        row.needs_review = False
        if row.ticket is not None:
            row.ticket.category = payload.category
            row.ticket.manual_category_override = True

    if payload.urgency is not None and payload.urgency != row.urgency:
        audit_entries.append(
            AuditLog(
                user_id=user.id,
                organization_id=active_org.id,
                entity_type="email",
                entity_id=row.id,
                ticket_id=row.ticket_id,
                email_id=row.id,
                action="manual_priority_override",
                field_name="urgency",
                previous_value=row.urgency,
                new_value=payload.urgency,
                reason=payload.reason,
            )
        )
        row.urgency = payload.urgency
        row.manual_priority_override = True
        if row.ticket is not None:
            row.ticket.urgency = payload.urgency
            row.ticket.manual_priority_override = True

    if payload.flags is not None:
        prev_flags = sorted(list(row.flags or []))
        next_flags = sorted(list(dict.fromkeys(payload.flags)))
        if prev_flags != next_flags:
            audit_entries.append(
                AuditLog(
                    user_id=user.id,
                    organization_id=active_org.id,
                    entity_type="email",
                    entity_id=row.id,
                    ticket_id=row.ticket_id,
                    email_id=row.id,
                    action="manual_flag_update",
                    field_name="flags",
                    previous_value=",".join(prev_flags),
                    new_value=",".join(next_flags),
                    reason=payload.reason,
                )
            )
            row.flags = next_flags
            row.manual_flag_override = True

    if payload.toggle_flag is not None:
        curr = set(row.flags or [])
        prev_str = ",".join(sorted(curr))
        if payload.toggle_flag in curr:
            curr.remove(payload.toggle_flag)
        else:
            curr.add(payload.toggle_flag)
        next_list = sorted(curr)
        row.flags = next_list
        row.manual_flag_override = True
        audit_entries.append(
            AuditLog(
                user_id=user.id,
                organization_id=active_org.id,
                entity_type="email",
                entity_id=row.id,
                ticket_id=row.ticket_id,
                email_id=row.id,
                action="manual_flag_toggle",
                field_name="flags",
                previous_value=prev_str,
                new_value=",".join(next_list),
                reason=payload.reason,
            )
        )

    if payload.needs_review is not None and payload.needs_review != row.needs_review:
        audit_entries.append(
            AuditLog(
                user_id=user.id,
                organization_id=active_org.id,
                entity_type="email",
                entity_id=row.id,
                ticket_id=row.ticket_id,
                email_id=row.id,
                action="review_status_updated",
                field_name="needs_review",
                previous_value=str(row.needs_review),
                new_value=str(payload.needs_review),
                reason=payload.reason,
            )
        )
        row.needs_review = payload.needs_review

    for entry in audit_entries:
        db.add(entry)
    if audit_entries:
        db.add(
            Activity(
                user_id=user.id,
                organization_id=active_org.id,
                ticket_id=row.ticket_id,
                activity_type="manual_override",
                description=(
                    f"Manual update on email #{row.id}: "
                    + ", ".join(f"{e.field_name} -> {e.new_value}" for e in audit_entries)
                ),
            )
        )

    db.commit()
    db.refresh(row)
    return _serialize_email(row)
