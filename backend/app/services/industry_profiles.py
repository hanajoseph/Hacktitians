"""Industry profiles, domain-intent rules, and custom workspace configuration."""

from dataclasses import dataclass
import re
from typing import Any


@dataclass(frozen=True)
class IndustryProfileSpec:
    """Default SLA presets, categories, and domain labels for an industry."""

    key: str
    label: str
    description: str
    sample_dataset: str
    domain_categories: tuple[dict[str, str], ...]
    extraction_fields: tuple[dict[str, str], ...]
    sla_defaults: dict[str, dict[str, Any]]


INDUSTRY_PROFILES: dict[str, IndustryProfileSpec] = {
    "ecommerce": IndustryProfileSpec(
        key="ecommerce",
        label="E-Commerce & Retail",
        description="Orders, refunds, payment disputes, delivery delays, and store bugs.",
        sample_dataset="ecommerce",
        domain_categories=(
            {"key": "bug_report", "label": "Bug Reports / Storefront Errors", "baseline": "bug_report"},
            {"key": "refund_request", "label": "Refunds & Payment Reversals", "baseline": "refund_request"},
            {"key": "delivery_complaint", "label": "Delivery & Shipment Delays", "baseline": "refund_request"},
            {"key": "general_inquiry", "label": "Order & Account Inquiries", "baseline": "general_inquiry"},
            {"key": "spam", "label": "Promotional & Phishing Spam", "baseline": "spam"},
        ),
        extraction_fields=(
            {"key": "order_id", "label": "Order ID (ORD-...)"},
            {"key": "account_id", "label": "Account ID (ACC-...)"},
            {"key": "payment_ref", "label": "Payment Reference"},
            {"key": "phone", "label": "Phone Number"},
        ),
        sla_defaults={
            "bug_report_critical": {"sla_hours": 4, "warning_minutes": 60, "auto_escalate": True},
            "bug_report_high": {"sla_hours": 8, "warning_minutes": 90, "auto_escalate": True},
            "bug_report": {"sla_hours": 24, "warning_minutes": 180, "auto_escalate": True},
            "refund_request": {"sla_hours": 24, "warning_minutes": 180, "auto_escalate": True},
            "general_inquiry": {"sla_hours": 48, "warning_minutes": 240, "auto_escalate": True},
            "spam": {"sla_hours": 0, "warning_minutes": 0, "auto_escalate": False},
        },
    ),
    "healthcare": IndustryProfileSpec(
        key="healthcare",
        label="Healthcare Operations",
        description="Synthetic patient scheduling, billing queries, portal issues, and report coordination.",
        sample_dataset="healthcare",
        domain_categories=(
            {"key": "bug_report", "label": "Patient Portal / System Issues", "baseline": "bug_report"},
            {"key": "refund_request", "label": "Billing Adjustments & Fee Refunds", "baseline": "refund_request"},
            {"key": "appointment_request", "label": "Appointment Scheduling & Changes", "baseline": "general_inquiry"},
            {"key": "general_inquiry", "label": "Administrative & Report Requests", "baseline": "general_inquiry"},
            {"key": "spam", "label": "Unsolicited Solicitations & Spam", "baseline": "spam"},
        ),
        extraction_fields=(
            {"key": "appointment_ref", "label": "Appointment Ref (APT-...)"},
            {"key": "department", "label": "Department / Desk"},
            {"key": "account_id", "label": "Patient Portal ID (ACC-...)"},
            {"key": "phone", "label": "Phone Number"},
        ),
        sla_defaults={
            "bug_report_critical": {"sla_hours": 2, "warning_minutes": 30, "auto_escalate": True},
            "bug_report_high": {"sla_hours": 4, "warning_minutes": 60, "auto_escalate": True},
            "bug_report": {"sla_hours": 12, "warning_minutes": 120, "auto_escalate": True},
            "refund_request": {"sla_hours": 24, "warning_minutes": 180, "auto_escalate": True},
            "general_inquiry": {"sla_hours": 24, "warning_minutes": 180, "auto_escalate": True},
            "spam": {"sla_hours": 0, "warning_minutes": 0, "auto_escalate": False},
        },
    ),
    "education": IndustryProfileSpec(
        key="education",
        label="Education & Campus Desk",
        description="Admissions, student fee refunds, exam portal errors, and certificate requests.",
        sample_dataset="education",
        domain_categories=(
            {"key": "bug_report", "label": "LMS & Exam Portal Errors", "baseline": "bug_report"},
            {"key": "refund_request", "label": "Tuition & Fee Refunds", "baseline": "refund_request"},
            {"key": "admissions", "label": "Admissions & Certificate Queries", "baseline": "general_inquiry"},
            {"key": "general_inquiry", "label": "Academic & Attendance Inquiries", "baseline": "general_inquiry"},
            {"key": "spam", "label": "Spam & Unverified Ads", "baseline": "spam"},
        ),
        extraction_fields=(
            {"key": "student_id", "label": "Student ID (STU-...)"},
            {"key": "course", "label": "Course / Program"},
            {"key": "account_id", "label": "Portal Account ID"},
            {"key": "phone", "label": "Phone Number"},
        ),
        sla_defaults={
            "bug_report_critical": {"sla_hours": 3, "warning_minutes": 45, "auto_escalate": True},
            "bug_report_high": {"sla_hours": 6, "warning_minutes": 90, "auto_escalate": True},
            "bug_report": {"sla_hours": 24, "warning_minutes": 180, "auto_escalate": True},
            "refund_request": {"sla_hours": 36, "warning_minutes": 240, "auto_escalate": True},
            "general_inquiry": {"sla_hours": 48, "warning_minutes": 240, "auto_escalate": True},
            "spam": {"sla_hours": 0, "warning_minutes": 0, "auto_escalate": False},
        },
    ),
    "it": IndustryProfileSpec(
        key="it",
        label="IT & Software SaaS",
        description="Production incidents, SSO access issues, billing reversals, and feature questions.",
        sample_dataset="it",
        domain_categories=(
            {"key": "bug_report", "label": "Outages, Bugs & Access Failures", "baseline": "bug_report"},
            {"key": "refund_request", "label": "Subscription Billing & Credit Reversals", "baseline": "refund_request"},
            {"key": "general_inquiry", "label": "Onboarding, API & Feature Inquiries", "baseline": "general_inquiry"},
            {"key": "spam", "label": "Phishing & Cold Outreach Spam", "baseline": "spam"},
        ),
        extraction_fields=(
            {"key": "incident_ref", "label": "Incident Ref (INC-...)"},
            {"key": "environment", "label": "Environment (prod/staging)"},
            {"key": "account_id", "label": "Tenant / Account ID"},
            {"key": "phone", "label": "On-call Phone"},
        ),
        sla_defaults={
            "bug_report_critical": {"sla_hours": 2, "warning_minutes": 30, "auto_escalate": True},
            "bug_report_high": {"sla_hours": 6, "warning_minutes": 60, "auto_escalate": True},
            "bug_report": {"sla_hours": 16, "warning_minutes": 120, "auto_escalate": True},
            "refund_request": {"sla_hours": 24, "warning_minutes": 180, "auto_escalate": True},
            "general_inquiry": {"sla_hours": 36, "warning_minutes": 240, "auto_escalate": True},
            "spam": {"sla_hours": 0, "warning_minutes": 0, "auto_escalate": False},
        },
    ),
    "corporate": IndustryProfileSpec(
        key="corporate",
        label="Corporate & Business Ops",
        description="Internal IT/facilities tickets, vendor invoice disputes, and general operations.",
        sample_dataset="corporate",
        domain_categories=(
            {"key": "bug_report", "label": "Workplace Tool & Facility Faults", "baseline": "bug_report"},
            {"key": "refund_request", "label": "Expense & Vendor Invoice Reversals", "baseline": "refund_request"},
            {"key": "general_inquiry", "label": "Vendor, HR & Meeting Inquiries", "baseline": "general_inquiry"},
            {"key": "spam", "label": "Unsolicited Marketing & Spam", "baseline": "spam"},
        ),
        extraction_fields=(
            {"key": "account_id", "label": "Vendor / Employee ID"},
            {"key": "order_id", "label": "PO / Invoice Ref"},
            {"key": "phone", "label": "Extension / Phone"},
        ),
        sla_defaults={
            "bug_report_critical": {"sla_hours": 4, "warning_minutes": 60, "auto_escalate": True},
            "bug_report_high": {"sla_hours": 8, "warning_minutes": 90, "auto_escalate": True},
            "bug_report": {"sla_hours": 24, "warning_minutes": 180, "auto_escalate": True},
            "refund_request": {"sla_hours": 24, "warning_minutes": 180, "auto_escalate": True},
            "general_inquiry": {"sla_hours": 48, "warning_minutes": 240, "auto_escalate": True},
            "spam": {"sla_hours": 0, "warning_minutes": 0, "auto_escalate": False},
        },
    ),
    "custom": IndustryProfileSpec(
        key="custom",
        label="Custom Organization",
        description="Configurable categories, custom priority terms, and tailored SLA thresholds.",
        sample_dataset="ecommerce",
        domain_categories=(
            {"key": "bug_report", "label": "Technical / Bug Reports", "baseline": "bug_report"},
            {"key": "refund_request", "label": "Refund / Billing Disputes", "baseline": "refund_request"},
            {"key": "general_inquiry", "label": "General Inquiries", "baseline": "general_inquiry"},
            {"key": "spam", "label": "Spam", "baseline": "spam"},
        ),
        extraction_fields=(
            {"key": "order_id", "label": "Reference / Order ID"},
            {"key": "account_id", "label": "Account / Member ID"},
            {"key": "phone", "label": "Phone Number"},
        ),
        sla_defaults={
            "bug_report_critical": {"sla_hours": 4, "warning_minutes": 60, "auto_escalate": True},
            "bug_report_high": {"sla_hours": 8, "warning_minutes": 90, "auto_escalate": True},
            "bug_report": {"sla_hours": 24, "warning_minutes": 180, "auto_escalate": True},
            "refund_request": {"sla_hours": 24, "warning_minutes": 180, "auto_escalate": True},
            "general_inquiry": {"sla_hours": 48, "warning_minutes": 240, "auto_escalate": True},
            "spam": {"sla_hours": 0, "warning_minutes": 0, "auto_escalate": False},
        },
    ),
    "personal": IndustryProfileSpec(
        key="personal",
        label="Personal & Individual Inbox",
        description="Personal inbox intelligence, security alerts, bills, shopping orders, and support follow-ups.",
        sample_dataset="ecommerce",
        domain_categories=(
            {"key": "personal", "label": "Personal Correspondence", "baseline": "general_inquiry"},
            {"key": "financial_security", "label": "Financial & Security Alerts", "baseline": "bug_report"},
            {"key": "shopping", "label": "Shopping & Receipts", "baseline": "refund_request"},
            {"key": "promotional", "label": "Promotional & Newsletters", "baseline": "spam"},
            {"key": "spam", "label": "Spam & Phishing", "baseline": "spam"},
        ),
        extraction_fields=(
            {"key": "order_id", "label": "Order / Reference ID"},
            {"key": "account_id", "label": "Account ID"},
            {"key": "phone", "label": "Phone Number"},
        ),
        sla_defaults={
            "bug_report_critical": {"sla_hours": 4, "warning_minutes": 60, "auto_escalate": True},
            "bug_report_high": {"sla_hours": 12, "warning_minutes": 120, "auto_escalate": True},
            "bug_report": {"sla_hours": 24, "warning_minutes": 180, "auto_escalate": True},
            "refund_request": {"sla_hours": 24, "warning_minutes": 180, "auto_escalate": True},
            "general_inquiry": {"sla_hours": 48, "warning_minutes": 240, "auto_escalate": True},
            "spam": {"sla_hours": 0, "warning_minutes": 0, "auto_escalate": False},
        },
    ),
    "other": IndustryProfileSpec(
        key="other",
        label="Other / General Operations",
        description="Balanced email classification, support triage, and configurable SLA rules for general teams.",
        sample_dataset="ecommerce",
        domain_categories=(
            {"key": "bug_report", "label": "Technical Issues & Errors", "baseline": "bug_report"},
            {"key": "refund_request", "label": "Billing & Refund Requests", "baseline": "refund_request"},
            {"key": "general_inquiry", "label": "General Inquiries", "baseline": "general_inquiry"},
            {"key": "spam", "label": "Spam & Unsolicited", "baseline": "spam"},
        ),
        extraction_fields=(
            {"key": "order_id", "label": "Reference / Order ID"},
            {"key": "account_id", "label": "Account ID"},
            {"key": "phone", "label": "Phone Number"},
        ),
        sla_defaults={
            "bug_report_critical": {"sla_hours": 4, "warning_minutes": 60, "auto_escalate": True},
            "bug_report_high": {"sla_hours": 8, "warning_minutes": 90, "auto_escalate": True},
            "bug_report": {"sla_hours": 24, "warning_minutes": 180, "auto_escalate": True},
            "refund_request": {"sla_hours": 24, "warning_minutes": 180, "auto_escalate": True},
            "general_inquiry": {"sla_hours": 48, "warning_minutes": 240, "auto_escalate": True},
            "spam": {"sla_hours": 0, "warning_minutes": 0, "auto_escalate": False},
        },
    ),
    "personal": IndustryProfileSpec(
        key="personal",
        label="Personal Inbox",
        description="Personal correspondence, household bills, online shopping receipts, and security alerts.",
        sample_dataset="ecommerce",
        domain_categories=(
            {"key": "bug_report", "label": "App & Service Issues", "baseline": "bug_report"},
            {"key": "refund_request", "label": "Order Refunds & Billing Disputes", "baseline": "refund_request"},
            {"key": "general_inquiry", "label": "Personal & General Inquiries", "baseline": "general_inquiry"},
            {"key": "spam", "label": "Promotional & Phishing Spam", "baseline": "spam"},
        ),
        extraction_fields=(
            {"key": "order_id", "label": "Order / Reference ID"},
            {"key": "account_id", "label": "Account ID"},
            {"key": "phone", "label": "Phone Number"},
        ),
        sla_defaults={
            "bug_report_critical": {"sla_hours": 6, "warning_minutes": 60, "auto_escalate": True},
            "bug_report_high": {"sla_hours": 12, "warning_minutes": 120, "auto_escalate": True},
            "bug_report": {"sla_hours": 24, "warning_minutes": 180, "auto_escalate": True},
            "refund_request": {"sla_hours": 24, "warning_minutes": 180, "auto_escalate": True},
            "general_inquiry": {"sla_hours": 48, "warning_minutes": 240, "auto_escalate": True},
            "spam": {"sla_hours": 0, "warning_minutes": 0, "auto_escalate": False},
        },
    ),
    "other": IndustryProfileSpec(
        key="other",
        label="Other Organization",
        description="Flexible triage defaults for general teams and independent email operators.",
        sample_dataset="ecommerce",
        domain_categories=(
            {"key": "bug_report", "label": "Technical / Service Issues", "baseline": "bug_report"},
            {"key": "refund_request", "label": "Billing & Refund Disputes", "baseline": "refund_request"},
            {"key": "general_inquiry", "label": "General Inquiries", "baseline": "general_inquiry"},
            {"key": "spam", "label": "Spam", "baseline": "spam"},
        ),
        extraction_fields=(
            {"key": "order_id", "label": "Reference / Order ID"},
            {"key": "account_id", "label": "Account ID"},
            {"key": "phone", "label": "Phone Number"},
        ),
        sla_defaults={
            "bug_report_critical": {"sla_hours": 4, "warning_minutes": 60, "auto_escalate": True},
            "bug_report_high": {"sla_hours": 8, "warning_minutes": 90, "auto_escalate": True},
            "bug_report": {"sla_hours": 24, "warning_minutes": 180, "auto_escalate": True},
            "refund_request": {"sla_hours": 24, "warning_minutes": 180, "auto_escalate": True},
            "general_inquiry": {"sla_hours": 48, "warning_minutes": 240, "auto_escalate": True},
            "spam": {"sla_hours": 0, "warning_minutes": 0, "auto_escalate": False},
        },
    ),
}

# Domain intent regex rules mapped back to baseline PS01 category + explicit tag
INDUSTRY_DOMAIN_SIGNALS: dict[str, list[tuple[re.Pattern[str], str, float, str]]] = {
    "healthcare": [
        (re.compile(r"\b(?:appointment|reschedule|clinic\s+visit|slot\s+booking|follow-?up\s+visit)\b", re.I), "general_inquiry", 2.6, "healthcare:appointment_request"),
        (re.compile(r"\b(?:medical\s+report|lab\s+results|discharge\s+summary|insurance\s+claim)\b", re.I), "general_inquiry", 2.2, "healthcare:administrative_request"),
        (re.compile(r"\b(?:patient\s+portal|ehr|telehealth|booking\s+portal)\s+(?:down|error|crash|unavailable|broken)\b", re.I), "bug_report", 3.1, "healthcare:portal_failure"),
        (re.compile(r"\b(?:copay\s+refund|billed\s+twice|hospital\s+bill\s+refund|insurance\s+overcharge)\b", re.I), "refund_request", 2.9, "healthcare:billing_refund"),
    ],
    "education": [
        (re.compile(r"\b(?:admission|enrollment|transcript|bonafide|migration\s+certificate|hall\s+ticket)\b", re.I), "general_inquiry", 2.5, "education:admissions_or_certificate"),
        (re.compile(r"\b(?:exam\s+portal|lms|assignment\s+upload|student\s+portal)\s+(?:down|crash|error|not\s+loading|frozen)\b", re.I), "bug_report", 3.1, "education:exam_or_lms_error"),
        (re.compile(r"\b(?:tuition\s+refund|hostel\s+fee\s+refund|exam\s+fee\s+charged\s+twice|scholarship\s+reversal)\b", re.I), "refund_request", 3.0, "education:fee_refund"),
    ],
    "it": [
        (re.compile(r"\b(?:sso|oauth|api\s+gateway|webhook|deployment|kubernetes|database)\s+(?:down|failing|timeout|500|broken)\b", re.I), "bug_report", 3.2, "it:infrastructure_or_sso_failure"),
        (re.compile(r"\b(?:seat\s+license|subscription\s+credit|overage\s+refund|prorated\s+refund|invoice\s+credit)\b", re.I), "refund_request", 2.9, "it:saas_billing_refund"),
        (re.compile(r"\b(?:api\s+docs|rbac\s+setup|feature\s+roadmap|sso\s+configuration)\b", re.I), "general_inquiry", 2.2, "it:onboarding_inquiry"),
    ],
    "corporate": [
        (re.compile(r"\b(?:vpn|badge\s+access|conference\s+room|av\s+system|erp)\s+(?:broken|offline|failing|not\s+working)\b", re.I), "bug_report", 2.8, "corporate:facility_or_it_fault"),
        (re.compile(r"\b(?:vendor\s+refund|duplicate\s+po|reimbursement|expense\s+reversal)\b", re.I), "refund_request", 2.8, "corporate:finance_or_expense_reversal"),
        (re.compile(r"\b(?:nda|vendor\s+onboarding|townhall|policy\s+document|meeting\s+room)\b", re.I), "general_inquiry", 2.2, "corporate:internal_or_vendor_inquiry"),
    ],
}


def get_industry_profile(industry: str | None) -> IndustryProfileSpec:
    """Return the matching IndustryProfileSpec, falling back cleanly to ecommerce."""
    key = (industry or "ecommerce").strip().lower()
    return INDUSTRY_PROFILES.get(key, INDUSTRY_PROFILES["ecommerce"])


def get_sla_defaults_for_industry(industry: str | None) -> list[dict[str, Any]]:
    """Build ordered SLA settings list seeded for an organization's industry."""
    spec = get_industry_profile(industry)
    ordered_keys = (
        "bug_report_critical",
        "bug_report_high",
        "bug_report",
        "refund_request",
        "general_inquiry",
        "spam",
    )
    rows: list[dict[str, Any]] = []
    for cat in ordered_keys:
        vals = spec.sla_defaults[cat]
        rows.append(
            {
                "category": cat,
                "sla_hours": int(vals["sla_hours"]),
                "warning_minutes": int(vals["warning_minutes"]),
                "thread_similarity_threshold": 0.45,
                "auto_escalate": bool(vals["auto_escalate"]),
            }
        )
    return rows


def normalize_custom_config(raw: dict[str, Any] | None) -> dict[str, Any]:
    """Return a clean, safe normalized custom configuration payload."""
    data = raw if isinstance(raw, dict) else {}

    raw_categories = data.get("custom_categories") or []
    custom_categories: list[dict[str, Any]] = []
    for entry in raw_categories:
        if not isinstance(entry, dict):
            continue
        label = str(entry.get("label") or "").strip()
        baseline = str(entry.get("baseline_category") or "general_inquiry").strip()
        if baseline not in {"bug_report", "refund_request", "general_inquiry", "spam"}:
            baseline = "general_inquiry"
        keywords = [
            str(k).strip().lower()
            for k in (entry.get("keywords") or [])
            if str(k).strip()
        ]
        if label:
            key = re.sub(r"[^a-z0-9_]+", "_", label.lower()).strip("_") or "custom_rule"
            custom_categories.append(
                {
                    "key": key,
                    "label": label[:80],
                    "baseline_category": baseline,
                    "keywords": keywords[:15],
                }
            )

    raw_priority = data.get("priority_keywords") or {}
    priority_keywords = {
        "critical": [
            str(w).strip().lower()
            for w in (raw_priority.get("critical") or [])
            if str(w).strip()
        ][:15],
        "high": [
            str(w).strip().lower()
            for w in (raw_priority.get("high") or [])
            if str(w).strip()
        ][:15],
    }

    raw_routing = data.get("routing_rules") or []
    routing_rules: list[dict[str, str]] = []
    for r in raw_routing:
        if not isinstance(r, dict):
            continue
        cat = str(r.get("match_category") or "").strip()
        queue_label = str(r.get("assign_queue") or "").strip()
        if cat and queue_label:
            routing_rules.append(
                {
                    "match_category": cat[:64],
                    "match_urgency": str(r.get("match_urgency") or "any").strip()[:32],
                    "assign_queue": queue_label[:80],
                }
            )

    return {
        "custom_categories": custom_categories,
        "priority_keywords": priority_keywords,
        "routing_rules": routing_rules[:20],
    }


def list_all_industry_profiles() -> list[dict[str, Any]]:
    """Serialize all built-in industry profiles for settings/UI selectors."""
    items: list[dict[str, Any]] = []
    for spec in INDUSTRY_PROFILES.values():
        items.append(
            {
                "key": spec.key,
                "label": spec.label,
                "description": spec.description,
                "sample_dataset": spec.sample_dataset,
                "domain_categories": list(spec.domain_categories),
                "extraction_fields": list(spec.extraction_fields),
                "sla_defaults": get_sla_defaults_for_industry(spec.key),
            }
        )
    return items
