"""Email ingestion, bulk CSV/JSON upload, sample inbox, and retrieval routes."""

import csv
from datetime import timedelta
import io
import json
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from pydantic import ValidationError
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.database import get_db, utc_now
from app.models import Activity, Email, Ticket
from app.routes.tickets import serialize_ticket_summary
from app.schemas import (
    BulkUploadFailure,
    BulkUploadResponse,
    DemoResetRequest,
    EmailIngestRequest,
    EmailIngestResponse,
    EmailResponse,
    ensure_utc,
)
from app.services.classifier import classify_email
from app.services.duplicate import (
    compute_body_hash,
    compute_dedup_key,
    find_duplicate_email,
    normalize_subject,
)
from app.services.extractor import extract_email_info
from app.services.sentiment import analyze_urgency_and_sentiment, max_urgency
from app.services.sla import as_utc, calculate_sla_deadline, format_ist, load_settings_map
from app.services.threading import find_matching_ticket

router = APIRouter(prefix="/api/emails", tags=["Emails"])

REPO_ROOT = Path(__file__).resolve().parents[3]
SAMPLE_JSON_PATH = REPO_ROOT / "sample_data" / "sample_emails.json"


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
) -> EmailIngestResponse:
    """Run the full deterministic pipeline for one validated email payload."""
    body_hash = compute_body_hash(payload.body)
    dedup_key = compute_dedup_key(payload.sender_email, payload.subject, body_hash)

    existing = find_duplicate_email(
        db,
        message_id=payload.message_id,
        dedup_key=dedup_key,
    )
    if existing is not None:
        db.add(
            Activity(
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

    classification = classify_email(payload.subject, payload.body)
    extracted = extract_email_info(
        sender_name=payload.sender_name,
        sender_email=payload.sender_email,
        subject=payload.subject,
        body=payload.body,
        category=classification.category,
    )
    received_at = ensure_utc(payload.received_at) or utc_now()
    clean_subject = payload.subject.strip()
    norm_subject = normalize_subject(clean_subject)
    settings_map = load_settings_map(db)

    thread_match = find_matching_ticket(
        db,
        sender_email=payload.sender_email,
        subject=clean_subject,
        body=payload.body,
        category=classification.category,
        order_id=extracted.order_id,
        account_id=extracted.account_id,
    )

    followup_count_for_scoring = (
        thread_match.ticket.followup_count + 1 if thread_match is not None else 0
    )
    us_result = analyze_urgency_and_sentiment(
        payload.subject,
        payload.body,
        category=classification.category,
        followup_count=followup_count_for_scoring,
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
                ticket=serialize_ticket_summary(ticket, db),
            )

        sla_deadline = calculate_sla_deadline(
            received_at,
            classification.category,
            us_result.urgency,
            settings_map,
        )
        ticket = Ticket(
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
            },
            ticket_id=ticket.id,
            is_duplicate=False,
        )
        db.add(email_row)
        db.flush()

        db.add(
            Activity(
                ticket_id=ticket.id,
                activity_type="ticket_created",
                description=(
                    f"Created ticket {ticket.ticket_number} from email #{email_row.id} "
                    f"({ticket.category}, urgency={ticket.urgency})."
                ),
            )
        )
        db.commit()
        db.refresh(email_row)
        db.refresh(ticket)
    except IntegrityError:
        db.rollback()
        existing_race = find_duplicate_email(
            db,
            message_id=payload.message_id,
            dedup_key=dedup_key,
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
                ticket=serialize_ticket_summary(existing_ticket, db) if existing_ticket else None,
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
        ticket=serialize_ticket_summary(ticket, db),
    )


def _process_batch(db: Session, raw_items: list[dict]) -> BulkUploadResponse:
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

        outcome_res = process_single_email(db, payload)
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
    db: Session = Depends(get_db),
) -> EmailIngestResponse:
    """Validate, analyze, suppress duplicates, thread/create ticket, and set SLA."""
    result = process_single_email(db, payload)
    if result.is_duplicate:
        response.status_code = status.HTTP_200_OK
    return result


@router.post("/upload", response_model=BulkUploadResponse)
async def upload_emails_file(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> BulkUploadResponse:
    """Upload and process a CSV or JSON file of emails with per-row validation."""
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
    elif filename.endswith(".csv") or "csv" in (file.content_type or ""):
        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="CSV file must include a header row.",
            )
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

    return _process_batch(db, items)


@router.post("/load-samples", response_model=BulkUploadResponse)
def load_sample_emails(db: Session = Depends(get_db)) -> BulkUploadResponse:
    """Load the repeatable synthetic sample inbox dataset into MailPilot."""
    if not SAMPLE_JSON_PATH.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Sample dataset file sample_data/sample_emails.json not found.",
        )
    try:
        raw_items = json.loads(SAMPLE_JSON_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to read sample dataset: {exc}",
        ) from exc

    return _process_batch(db, raw_items)


@router.post("/reset-demo")
def reset_demo_data(
    payload: DemoResetRequest,
    db: Session = Depends(get_db),
) -> dict[str, int | str]:
    """Clear emails, tickets, and activities (preserving settings) when explicitly confirmed."""
    if not payload.confirm:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit confirmation (confirm=true) is required to reset demo data.",
        )

    deleted_activities = db.query(Activity).delete()
    deleted_emails = db.query(Email).delete()
    deleted_tickets = db.query(Ticket).delete()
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
    db: Session = Depends(get_db),
) -> list[EmailResponse]:
    """List ingested emails ordered newest-first with optional search and filters."""
    query = db.query(Email).options(selectinload(Email.ticket))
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
def get_email(email_id: int, db: Session = Depends(get_db)) -> EmailResponse:
    """Retrieve a single ingested email by ID."""
    row = (
        db.query(Email)
        .options(selectinload(Email.ticket))
        .filter(Email.id == email_id)
        .first()
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Email {email_id} not found.",
        )
    return _serialize_email(row)
