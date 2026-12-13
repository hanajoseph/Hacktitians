"""Pydantic request and response schemas for MailPilot."""

from datetime import datetime
import re
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

IST = ZoneInfo("Asia/Kolkata")
EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

TicketStatus = Literal["new", "draft_ready", "ticket_created", "resolved"]
TicketCategory = Literal["bug_report", "refund_request", "general_inquiry", "spam"]
EmailIntelligenceCategory = Literal[
    "personal",
    "professional_work",
    "transactional",
    "promotional",
    "shopping",
    "financial_security",
    "healthcare",
    "notifications",
    "spam",
    "other",
]
EmailFlag = Literal["starred", "important", "urgent", "critical", "spam", "promotional"]
TicketUrgency = Literal["critical", "high", "medium", "low"]
TicketSentiment = Literal["negative", "neutral", "positive"]
UserRole = Literal["administrator", "manager", "support_agent"]
IndustryType = Literal[
    "personal",
    "corporate",
    "ecommerce",
    "healthcare",
    "education",
    "it",
    "custom",
    "other",
]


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
    user_id: int | None = None
    message_id: str | None
    gmail_message_id: str | None = None
    gmail_thread_id: str | None = None
    sender_name: str | None
    sender_email: str
    recipient_email: str | None = None
    subject: str
    body: str
    cleaned_body: str | None = None
    html_body_safe: str | None = None
    headers_json: dict | None = None
    received_at: datetime
    created_at: datetime
    category: str
    email_category: str | None = None
    confidence: float
    urgency: str
    sentiment: str
    flags: list[str] | None = None
    needs_review: bool = False
    is_read: bool = False
    is_opened: bool = False
    opened_at: datetime | None = None
    manual_category_override: bool = False
    manual_priority_override: bool = False
    manual_flag_override: bool = False
    source: str = "manual"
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
    email_only_count: int = 0
    failed_count: int
    failures: list[BulkUploadFailure] = Field(default_factory=list)
    results: list[EmailIngestResponse] = Field(default_factory=list)


class DemoResetRequest(BaseModel):
    """Confirmation payload required before clearing demo data."""

    confirm: bool = False


class OrganizationResponse(BaseModel):
    """Serialized Workspace profile."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    owner_user_id: int | None = None
    is_personal: bool = False
    name: str
    industry: str
    org_type: str
    timezone: str
    size: str | None = None
    custom_config: dict | None = None
    created_at: datetime


class UserResponse(BaseModel):
    """Safe user profile without password hash."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    organization_id: int
    full_name: str
    email: str
    role: str
    industry: str = "ecommerce"
    preferences: dict | None = None
    is_active: bool
    last_login_at: datetime | None = None
    created_at: datetime


class RegisterRequest(BaseModel):
    """Single-user account registration with personal workspace & industry selection."""

    full_name: str = Field(..., min_length=2, max_length=200)
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=6, max_length=128)
    confirm_password: str | None = Field(default=None, min_length=6, max_length=128)
    industry: IndustryType = "personal"
    timezone: str = Field(default="Asia/Kolkata", min_length=2, max_length=64)
    workspace_name: str | None = Field(default=None, max_length=200)
    remember_me: bool = True

    @field_validator("email")
    @classmethod
    def _validate_register_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not EMAIL_REGEX.match(cleaned):
            raise ValueError("Please provide a valid email address.")
        return cleaned

    @model_validator(mode="after")
    def _validate_passwords_match(self) -> "RegisterRequest":
        if self.confirm_password is not None and self.confirm_password != self.password:
            raise ValueError("Passwords do not match.")
        return self


class ChangePasswordRequest(BaseModel):
    """Authenticated user password update request."""

    current_password: str = Field(..., min_length=1, max_length=255)
    new_password: str = Field(..., min_length=6, max_length=128)
    confirm_new_password: str = Field(..., min_length=6, max_length=128)

    @model_validator(mode="after")
    def _validate_new_passwords(self) -> "ChangePasswordRequest":
        if self.new_password != self.confirm_new_password:
            raise ValueError("New password and confirmation do not match.")
        if self.new_password == self.current_password:
            raise ValueError("New password must be different from your current password.")
        return self


class UserPreferencesUpdateRequest(BaseModel):
    """Editable user preferences and personal industry selection."""

    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    industry: IndustryType | None = None
    timezone: str | None = Field(default=None, min_length=2, max_length=64)
    auto_create_tickets: bool | None = None
    mark_read_on_open: bool | None = None
    needs_review_threshold: float | None = Field(default=None, ge=0.0, le=100.0)


class LoginRequest(BaseModel):
    """MailPilot application login credentials."""

    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=255)
    remember_me: bool = False

    @field_validator("email")
    @classmethod
    def _validate_login_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not EMAIL_REGEX.match(cleaned):
            raise ValueError("Please provide a valid email address.")
        return cleaned


class OnboardRequest(BaseModel):
    """Create a new organization workspace and initial Administrator account."""

    organization_name: str = Field(..., min_length=2, max_length=200)
    industry: IndustryType = "ecommerce"
    org_type: str = Field(default="Support Operations", min_length=2, max_length=64)
    timezone: str = Field(default="Asia/Kolkata", min_length=2, max_length=64)
    size: str | None = Field(default=None, max_length=64)
    full_name: str = Field(..., min_length=2, max_length=200)
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=6, max_length=128)

    @field_validator("email")
    @classmethod
    def _validate_onboard_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not EMAIL_REGEX.match(cleaned):
            raise ValueError("Please provide a valid email address.")
        return cleaned


class AuthTokenResponse(BaseModel):
    """Returned after successful login or workspace onboarding."""

    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    user: UserResponse
    organization: OrganizationResponse


class MeResponse(BaseModel):
    """Current authenticated user, active organization, and switchable workspaces."""

    user: UserResponse
    organization: OrganizationResponse
    organizations: list[OrganizationResponse] = Field(default_factory=list)


class OrganizationSwitchRequest(BaseModel):
    """Target organization ID for Administrator workspace switching."""

    organization_id: int = Field(..., ge=1)


class OrganizationUpdateRequest(BaseModel):
    """Editable fields on the current organization profile."""

    name: str | None = Field(default=None, min_length=2, max_length=200)
    industry: IndustryType | None = None
    org_type: str | None = Field(default=None, min_length=2, max_length=64)
    timezone: str | None = Field(default=None, min_length=2, max_length=64)
    size: str | None = Field(default=None, max_length=64)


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
    user_id: int | None = None
    incident_id: int | None = None
    ticket_number: str
    customer_email: str
    customer_name: str | None
    subject: str
    category: str
    urgency: str
    urgency_score: float = 0.0
    urgency_factors: list | None = None
    sentiment: str
    summary: str | None
    requested_action: str | None
    order_id: str | None
    account_id: str | None
    phone: str | None
    status: str
    manual_priority_override: bool = False
    manual_category_override: bool = False
    is_escalated: bool = False
    escalated_at: datetime | None = None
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
    sla_elapsed_seconds: int | None = None
    sla_total_seconds: int | None = None
    sla_elapsed_percent: float | None = None
    sla_deadline_ist: str | None = None
    created_at_ist: str | None = None
    resolved_at_ist: str | None = None
    simulation_active: bool = False
    simulation_offset_hours: int = 0


class AuditLogResponse(BaseModel):
    """Structured audit log tracking human corrections and manual overrides."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    entity_type: str
    entity_id: int
    ticket_id: int | None = None
    email_id: int | None = None
    action: str
    field_name: str
    previous_value: str | None = None
    new_value: str | None = None
    reason: str | None = None
    created_at: datetime


class TicketDetailResponse(TicketSummaryResponse):
    """Full ticket details including chronological emails, activities, and audit history."""

    emails: list[EmailResponse] = Field(default_factory=list)
    activities: list[ActivityResponse] = Field(default_factory=list)
    audit_logs: list[AuditLogResponse] = Field(default_factory=list)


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
    reason: str | None = Field(default=None, max_length=500)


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
    reason: str | None = Field(default=None, max_length=500)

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


class CustomCategoryRule(BaseModel):
    """Custom classification rule mapped to a baseline PS01 category."""

    key: str | None = None
    label: str = Field(..., min_length=2, max_length=80)
    baseline_category: TicketCategory = "general_inquiry"
    keywords: list[str] = Field(default_factory=list)


class CustomPriorityKeywords(BaseModel):
    """Organization-defined urgency keywords."""

    critical: list[str] = Field(default_factory=list)
    high: list[str] = Field(default_factory=list)


class RoutingRule(BaseModel):
    """Organization routing rule mapping category/urgency to a queue."""

    match_category: str = Field(..., min_length=1, max_length=64)
    match_urgency: str = Field(default="any", max_length=32)
    assign_queue: str = Field(..., min_length=1, max_length=80)


class CustomConfigPayload(BaseModel):
    """Custom rules stored on an Organization profile."""

    custom_categories: list[CustomCategoryRule] = Field(default_factory=list)
    priority_keywords: CustomPriorityKeywords = Field(default_factory=CustomPriorityKeywords)
    routing_rules: list[RoutingRule] = Field(default_factory=list)


class ApplyIndustryRequest(BaseModel):
    """Switch active organization industry and optionally reset SLA presets."""

    industry: IndustryType
    apply_sla_defaults: bool = True


class BulkPreviewRow(BaseModel):
    """Single parsed row from a non-destructive CSV/JSON upload preview."""

    row_index: int
    status: Literal["ready", "duplicate", "invalid"]
    sender_name: str | None = None
    sender_email: str | None = None
    subject: str | None = None
    received_at: str | None = None
    error: str | None = None


class BulkPreviewResponse(BaseModel):
    """Validation and duplicate pre-check summary prior to importing."""

    filename: str
    total_rows: int
    valid_count: int
    duplicate_count: int
    invalid_count: int
    detected_columns: list[str] = Field(default_factory=list)
    resolved_mapping: dict[str, str] = Field(default_factory=dict)
    rows: list[BulkPreviewRow] = Field(default_factory=list)


class GmailStatusResponse(BaseModel):
    """Safe Gmail OAuth connection status (never exposes access or refresh tokens)."""

    status: Literal["disconnected", "connected", "revoked", "error"] = "disconnected"
    google_email: str | None = None
    scopes: list[str] = Field(default_factory=list)
    history_id: str | None = None
    last_synced_at: datetime | None = None
    last_error: str | None = None
    oauth_configured: bool = False
    redirect_uri: str | None = None
    missing_env_vars: list[str] = Field(default_factory=list)


class GmailAuthUrlResponse(BaseModel):
    """Google OAuth 2.0 consent URL generated for the authenticated user."""

    auth_url: str
    state: str
    scopes: list[str] = Field(default_factory=list)


class GmailSyncRequest(BaseModel):
    """Optional parameters controlling manual or paginated Gmail synchronization."""

    max_messages: int = Field(default=20, ge=1, le=100)
    page_token: str | None = None
    force_full: bool = False
    query: str | None = Field(default=None, max_length=255)


class GmailSyncResponse(BaseModel):
    """Result summary returned after running an incremental or initial Gmail sync."""

    status: str
    sync_mode: str
    fetched_count: int
    created_count: int
    followup_count: int
    duplicate_count: int
    skipped_count: int = 0
    next_page_token: str | None = None
    history_id: str | None = None
    last_synced_at: datetime | None = None
    message: str


class GmailDisconnectResponse(BaseModel):
    """Confirmation returned after disconnecting Gmail and clearing OAuth tokens."""

    status: str
    revoked_remotely: bool
    message: str


class EmailReadStateRequest(BaseModel):
    """Manual read/unread update request for an email."""

    is_read: bool


class BulkEmailReadRequest(BaseModel):
    """Bulk mark read/unread request across selected email IDs."""

    email_ids: list[int] = Field(..., min_length=1, max_length=200)
    is_read: bool = True


class EmailFeedResponse(BaseModel):
    """Paginated email feed with unread/opened counts across the matching query."""

    items: list[EmailResponse] = Field(default_factory=list)
    total: int
    unread_count: int
    not_opened_count: int
    page: int
    page_size: int
    total_pages: int


class SLASimulationRequest(BaseModel):
    """Control payload for advancing or resetting the controlled SLA time simulator."""

    advance_hours: int = Field(default=4, ge=0, le=72)
    reset: bool = False


class SLASimulationResponse(BaseModel):
    """Summary of controlled SLA time simulation without mutating stored timestamps."""

    simulation_active: bool
    offset_hours: int
    effective_now_utc: datetime
    effective_now_ist: str
    open_tickets_evaluated: int
    approaching_count: int
    overdue_count: int
    escalated_count: int


class EmailOverrideUpdateRequest(BaseModel):
    """Manual human corrections for email classification, priority, flags, or Needs Review."""

    email_category: EmailIntelligenceCategory | None = None
    category: TicketCategory | None = None
    urgency: TicketUrgency | None = None
    flags: list[EmailFlag] | None = None
    toggle_flag: EmailFlag | None = None
    needs_review: bool | None = None
    reason: str | None = Field(default=None, max_length=500)


ReplyTone = Literal["professional", "friendly", "concise"]
IncidentStatus = Literal["suspected", "under_review", "confirmed", "resolved", "rejected"]


class TicketGenerateReplyRequest(BaseModel):
    """Optional tone configuration for generating a safe reply draft."""

    tone: ReplyTone = "professional"


class TicketSendReplyRequest(BaseModel):
    """Explicitly confirmed Gmail reply transmission request."""

    reply_text: str = Field(..., min_length=1, max_length=20000)
    confirm_send: bool = False
    subject: str | None = Field(default=None, max_length=500)


class TicketSendReplyResponse(BaseModel):
    """Result of explicitly confirmed Gmail reply transmission."""

    sent: bool
    gmail_message_id: str | None = None
    gmail_thread_id: str | None = None
    recipient_email: str
    detail: str
    ticket: TicketDetailResponse


class TicketMergeRequest(BaseModel):
    """Merge another ticket's email conversation into the target ticket."""

    source_ticket_id: int = Field(..., ge=1)
    reason: str | None = Field(default=None, max_length=500)


class TicketSplitRequest(BaseModel):
    """Split selected email(s) out of a ticket into a separate support ticket."""

    email_ids: list[int] = Field(..., min_length=1, max_length=50)
    subject: str | None = Field(default=None, max_length=500)
    reason: str | None = Field(default=None, max_length=500)


class TicketSplitResponse(BaseModel):
    """Returned after splitting selected emails into a new ticket."""

    source_ticket: TicketDetailResponse
    new_ticket: TicketDetailResponse


class IncidentTicketSummary(BaseModel):
    """Lightweight linked ticket metadata displayed in Incident Radar."""

    id: int
    ticket_number: str
    customer_email: str
    customer_name: str | None = None
    subject: str
    category: str
    urgency: str
    status: str
    created_at: str
    created_at_ist: str


class IncidentResponse(BaseModel):
    """Detected cross-customer outage / recurring complaint cluster."""

    id: int
    title: str
    summary: str
    common_keywords: list[str] = Field(default_factory=list)
    affected_customer_count: int
    affected_customers: list[str] = Field(default_factory=list)
    related_ticket_ids: list[int] = Field(default_factory=list)
    related_tickets: list[IncidentTicketSummary] = Field(default_factory=list)
    severity: str
    status: str
    first_detected_at: str
    first_detected_at_ist: str
    latest_detected_at: str
    latest_detected_at_ist: str


class IncidentScanResponse(BaseModel):
    """Result summary after scanning workspace tickets for outage clusters."""

    scanned: bool
    total_incidents: int
    active_incidents: int
    incidents: list[IncidentResponse] = Field(default_factory=list)


class IncidentStatusUpdateRequest(BaseModel):
    """Human confirmation, resolution, or rejection of a suspected incident."""

    status: IncidentStatus
    reason: str | None = Field(default=None, max_length=500)


FeedbackCategory = Literal[
    "User Experience",
    "Design and Interface",
    "Email Management",
    "AI Classification",
    "Customer Support",
    "Performance",
    "Bug Report",
    "Feature Request",
    "Other",
]
FeedbackStatus = Literal["pending", "reviewed", "resolved"]


class FeedbackCreateRequest(BaseModel):
    """Customer review & feedback submitted by an authenticated user."""

    rating: int = Field(..., ge=1, le=5)
    category: FeedbackCategory = "User Experience"
    title: str = Field(..., min_length=3, max_length=200)
    message: str = Field(..., min_length=5, max_length=5000)
    suggestions: str | None = Field(default=None, max_length=3000)

    @field_validator("title", "message")
    @classmethod
    def _non_blank_feedback_fields(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned


class FeedbackResponse(BaseModel):
    """Serialized customer feedback review."""

    id: int
    user_id: int
    user_name: str
    user_email: str
    rating: int
    category: str
    title: str
    message: str
    suggestions: str | None = None
    status: str
    admin_note: str | None = None
    created_at: str
    created_at_ist: str
    resolved_at: str | None = None
    resolved_at_ist: str | None = None


class AdminFeedbackUpdateRequest(BaseModel):
    """Administrator update to review status and internal note."""

    status: FeedbackStatus
    admin_note: str | None = Field(default=None, max_length=2000)


class AdminUserStatusUpdateRequest(BaseModel):
    """Administrator activation or deactivation of a user account."""

    is_active: bool
    reason: str | None = Field(default=None, max_length=500)
