"""Email ingestion, bulk CSV/JSON upload, sample inbox, and retrieval routes."""

import csv
from datetime import timedelta
import io
import json
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from pydantic import ValidationError
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.database import get_db, utc_now
from app.models import Activity, Email, Organization, Ticket, User, UserSession
from app.routes.tickets import serialize_ticket_summary
from app.schemas import (
    BulkPreviewResponse,
    BulkPreviewRow,
    BulkUploadFailure,
    BulkUploadResponse,
    DemoResetRequest,
    EmailIngestRequest,
    EmailIngestResponse,
    EmailResponse,
    ensure_utc,
)
from app.services.auth import get_current_context, require_roles
from app.services.classifier import classify_email
from app.services.duplicate import (
    compute_body_hash,
    compute_dedup_key,
    find_duplicate_email,
    normalize_subject,
)
from app.services.extractor import extract_email_info
from app.services.industry_profiles import get_industry_profile, normalize_custom_config
from app.services.sentiment import analyze_urgency_and_sentiment, max_urgency
from app.services.sla import as_utc, calculate_sla_deadline, format_ist, load_settings_map
from app.services.threading import find_matching_ticket

router = APIRouter(prefix="/api/emails", tags=["Emails"])

REPO_ROOT = Path(__file__).resolve().parents[3]
SAMPLE_DATA_DIR = REPO_ROOT / "sample_data"
SAMPLE_JSON_PATH = SAMPLE_DATA_DIR / "sample_emails.json"
SAMPLE_DATASET_FILES = {
    "default": "sample_emails.json",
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
) -> EmailIngestResponse:
    """Run the full deterministic pipeline for one validated email payload."""
    body_hash = compute_body_hash(payload.body)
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
    )
    if existing is not None:
        db.add(
            Activity(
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
    industry = org.industry if org is not None else "ecommerce"
    custom_config = normalize_custom_config(org.custom_config) if org is not None else None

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
        body=payload.body,
        category=classification.category,
        order_id=extracted.order_id,
        account_id=extracted.account_id,
        organization_id=organization_id,
    )

    followup_count_for_scoring = (
        thread_match.ticket.followup_count + 1 if thread_match is not None else 0
    )
    us_result = analyze_urgency_and_sentiment(
        payload.subject,
        payload.body,
        category=classification.category,
        followup_count=followup_count_for_scoring,
        custom_config=custom_config,
    )

    try:
        if thread_match is not None:
            ticket = thread_match.ticket
            ticket.followup_count += 1
            previous_urgency = ticket.urgency
            ticket.urgency = max_urgency(ticket.urgency, us_result.urgency)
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
                organization_id=organization_id,
                message_id=payload.message_id,
                sender_name=extracted.sender_name,
                sender_email=payload.sender_email.strip(),
                subject=clean_subject,
                body=payload.body,
                body_hash=body_hash,
                dedup_key=dedup_key,
                received_at=received_at,
                category=classification.category,
                confidence=classification.confidence,
                urgency=us_result.urgency,
                sentiment=us_result.sentiment,
                extracted_data=extracted.to_dict(),
                reasoning_tags={
                    "category": classification.reasoning_tags,
                    "category_scores": classification.scores,
                    "urgency": us_result.urgency_tags,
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

        sla_deadline = calculate_sla_deadline(
            received_at,
            classification.category,
            us_result.urgency,
            settings_map,
        )
        ticket = Ticket(
            organization_id=organization_id,
            ticket_number=_next_ticket_number(db),
            customer_email=payload.sender_email.strip(),
            customer_name=extracted.sender_name,
            subject=clean_subject,
            normalized_subject=norm_subject,
            category=classification.category,
            urgency=us_result.urgency,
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
            organization_id=organization_id,
            message_id=payload.message_id,
            sender_name=extracted.sender_name,
            sender_email=payload.sender_email.strip(),
            subject=clean_subject,
            body=payload.body,
            body_hash=body_hash,
            dedup_key=dedup_key,
            received_at=received_at,
            category=classification.category,
            confidence=classification.confidence,
            urgency=us_result.urgency,
            sentiment=us_result.sentiment,
            extracted_data=extracted.to_dict(),
            reasoning_tags={
                "category": classification.reasoning_tags,
                "category_scores": classification.scores,
                "urgency": us_result.urgency_tags,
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
) -> BulkUploadResponse:
    """Validate and process a sequence of raw email dicts with per-row error capture."""
    created_count = 0
    followup_count = 0
    duplicate_count = 0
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

        outcome_res = process_single_email(db, payload, organization_id=organization_id)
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

    return BulkUploadResponse(
        total_rows=len(raw_items),
        created_count=created_count,
        followup_count=followup_count,
        duplicate_count=duplicate_count,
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
    _, _, active_org = ctx
    result = process_single_email(db, payload, organization_id=active_org.id)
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
    _, _, active_org = ctx
    items, _, _ = await _parse_uploaded_file(file, field_mapping)
    return _process_batch(db, items, organization_id=active_org.id)


@router.post("/load-samples", response_model=BulkUploadResponse)
def load_sample_emails(
    dataset: str = Query(default="default"),
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> BulkUploadResponse:
    """Load synthetic sample dataset (PS01 default or industry-specific) into the active org."""
    _, _, active_org = ctx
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

    return _process_batch(db, raw_items, organization_id=active_org.id)


@router.post("/reset-demo")
def reset_demo_data(
    payload: DemoResetRequest,
    ctx: tuple[User, UserSession, Organization] = Depends(require_roles("administrator")),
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


@router.get("", response_model=list[EmailResponse])
def list_emails(
    category: str | None = Query(default=None),
    urgency: str | None = Query(default=None),
    sentiment: str | None = Query(default=None),
    q: str | None = Query(default=None),
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[EmailResponse]:
    """List ingested emails in the active organization ordered newest-first."""
    _, _, active_org = ctx
    query = (
        db.query(Email)
        .options(selectinload(Email.ticket))
        .filter(Email.organization_id == active_org.id)
    )
    if category:
        query = query.filter(Email.category == category)
    if urgency:
        query = query.filter(Email.urgency == urgency)
    if sentiment:
        query = query.filter(Email.sentiment == sentiment)
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Email.sender_email.ilike(pattern),
                Email.sender_name.ilike(pattern),
                Email.subject.ilike(pattern),
                Email.body.ilike(pattern),
            )
        )
    rows = query.order_by(Email.received_at.desc(), Email.id.desc()).all()
    return [_serialize_email(row) for row in rows]


@router.get("/{email_id}", response_model=EmailResponse)
def get_email(
    email_id: int,
    ctx: tuple[User, UserSession, Organization] = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> EmailResponse:
    """Retrieve a single ingested email by ID within the active organization."""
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
    return _serialize_email(row)
