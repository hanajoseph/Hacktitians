"""Pydantic request and response schemas for MailPilot."""

from datetime import datetime
import re
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, field_validator

IST = ZoneInfo("Asia/Kolkata")
EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

TicketStatus = Literal["new", "draft_ready", "ticket_created", "resolved"]
TicketCategory = Literal["bug_report", "refund_request", "general_inquiry", "spam"]
TicketUrgency = Literal["critical", "high", "medium", "low"]
TicketSentiment = Literal["negative", "neutral", "positive"]


def ensure_utc(dt: datetime | None) -> datetime | None:
    """Normalize datetimes to UTC; treat naive datetimes as Asia/Kolkata."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=IST)
    return dt.astimezone(ZoneInfo("UTC"))


class EmailIngestRequest(BaseModel):
    """Payload for ingesting a single pasted email."""

    message_id: str | None = Field(default=None, max_length=255)
    sender_name: str | None = Field(default=None, max_length=255)
    sender_email: str = Field(..., min_length=3, max_length=255)
    subject: str = Field(..., min_length=1, max_length=500)
    body: str = Field(..., min_length=1)
    received_at: datetime | None = None

    @field_validator("sender_name", "message_id", mode="before")
    @classmethod
    def _strip_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip()
        return cleaned or None

    @field_validator("sender_email")
    @classmethod
    def _validate_email(cls, value: str) -> str:
        cleaned = value.strip()
        if not EMAIL_REGEX.match(cleaned):
            raise ValueError("Please provide a valid sender email address.")
        return cleaned

    @field_validator("subject", "body")
    @classmethod
    def _require_non_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("Field cannot be empty or whitespace only.")
        return value


class EmailResponse(BaseModel):
    """Serialized representation of a stored Email record."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    message_id: str | None
    sender_name: str | None
    sender_email: str
    subject: str
    body: str
    received_at: datetime
    created_at: datetime
    category: str
    confidence: float
    urgency: str
    sentiment: str
    extracted_data: dict | None = None
    reasoning_tags: dict | None = None
    ticket_id: int | None = None
    is_duplicate: bool
    received_at_ist: str | None = None
    ticket_number: str | None = None


class BulkUploadFailure(BaseModel):
    """Per-row validation failure details from CSV/JSON upload."""

    row_index: int
    subject: str | None = None
    sender_email: str | None = None
    error: str


class BulkUploadResponse(BaseModel):
    """Summary returned after processing a CSV/JSON upload or sample inbox load."""

    total_rows: int
    created_count: int
    followup_count: int
    duplicate_count: int
    failed_count: int
    failures: list[BulkUploadFailure] = Field(default_factory=list)
    results: list[EmailIngestResponse] = Field(default_factory=list)


class DemoResetRequest(BaseModel):
    """Confirmation payload required before clearing demo data."""

    confirm: bool = False


class ActivityResponse(BaseModel):
    """Serialized ticket audit activity record."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    ticket_id: int | None
    activity_type: str
    description: str
    created_at: datetime


class TicketSummaryResponse(BaseModel):
    """Ticket summary returned in lists, board views, and ingestion responses."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    ticket_number: str
    customer_email: str
    customer_name: str | None
    subject: str
    category: str
    urgency: str
    sentiment: str
    summary: str | None
    requested_action: str | None
    order_id: str | None
    account_id: str | None
    phone: str | None
    status: str
    created_at: datetime
    updated_at: datetime
    sla_deadline: datetime | None
    resolved_at: datetime | None
    followup_count: int
    reply_draft: str | None
    internal_notes: str | None
    sla_status: str = "no_sla"
    sla_remaining_seconds: int | None = None
    sla_remaining_text: str = "No active SLA"
    sla_deadline_ist: str | None = None
    created_at_ist: str | None = None
    resolved_at_ist: str | None = None


class TicketDetailResponse(TicketSummaryResponse):
    """Full ticket details including chronological emails and activities."""

    emails: list[EmailResponse] = Field(default_factory=list)
    activities: list[ActivityResponse] = Field(default_factory=list)


class EmailIngestResponse(BaseModel):
    """Outcome returned when ingesting an email."""

    outcome: str
    is_duplicate: bool
    message: str
    email: EmailResponse
    ticket: TicketSummaryResponse | None = None


class TicketStatusUpdateRequest(BaseModel):
    """Request body for moving a ticket to a valid workflow status."""

    status: TicketStatus


class TicketUpdateRequest(BaseModel):
    """Editable ticket fields supported by PATCH /api/tickets/{ticket_id}."""

    subject: str | None = Field(default=None, min_length=1, max_length=500)
    category: TicketCategory | None = None
    urgency: TicketUrgency | None = None
    sentiment: TicketSentiment | None = None
    summary: str | None = None
    requested_action: str | None = None
    order_id: str | None = Field(default=None, max_length=100)
    account_id: str | None = Field(default=None, max_length=100)
    phone: str | None = Field(default=None, max_length=50)
    status: TicketStatus | None = None
    reply_draft: str | None = None
    internal_notes: str | None = None

    @field_validator("subject")
    @classmethod
    def _subject_non_blank(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("Subject cannot be blank.")
        return value.strip() if value is not None else None


class TicketResolveRequest(BaseModel):
    """Optional note when resolving a ticket."""

    internal_notes: str | None = None


class TicketReopenRequest(BaseModel):
    """Target active status when reopening a resolved ticket."""

    status: Literal["new", "draft_ready", "ticket_created"] = "ticket_created"


class SettingsItemPayload(BaseModel):
    """Editable configuration for one SLA policy category."""

    category: str = Field(..., min_length=1, max_length=64)
    sla_hours: int = Field(..., ge=0, le=720)
    warning_minutes: int = Field(..., ge=0, le=10080)
    thread_similarity_threshold: float = Field(default=0.45, ge=0.1, le=0.99)
    auto_escalate: bool = True


class SettingsUpdateRequest(BaseModel):
    """Payload for updating SLA and threading settings."""

    items: list[SettingsItemPayload] = Field(default_factory=list)
    thread_similarity_threshold: float | None = Field(default=None, ge=0.1, le=0.99)


class SettingsItemResponse(BaseModel):
    """Serialized SLA and threading setting item."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    category: str
    label: str
    sla_hours: int
    warning_minutes: int
    thread_similarity_threshold: float
    auto_escalate: bool
