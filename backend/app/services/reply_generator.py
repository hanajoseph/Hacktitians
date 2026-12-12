"""Safe, grounded, context-aware reply draft generator for MailPilot (Stage 8).

Strict safety guarantees:
- Analyzes the full chronological ticket conversation, not just the latest email.
- Highlights missing required information explicitly instead of guessing.
- Never fabricates order status, delivery info, appointment confirmation, or policy terms.
- Never claims a refund has been processed or promises unauthorized financial actions.
"""

from app.models import Email, Organization, Ticket


def _collect_conversation_signals(ticket: Ticket, emails: list[Email] | None) -> dict:
    """Gather factual evidence across all chronological emails in the ticket."""
    ordered = sorted(
        list(emails if emails is not None else (ticket.emails or [])),
        key=lambda e: e.received_at,
    )
    msg_count = len(ordered)
    combined_text = " ".join(
        f"{e.subject or ''} {e.cleaned_body or e.body or ''}".lower() for e in ordered
    )
    latest_snippet = ""
    if ordered:
        raw_latest = (ordered[-1].cleaned_body or ordered[-1].body or "").strip()
        first_line = raw_latest.splitlines()[0].strip() if raw_latest else ""
        latest_snippet = first_line[:160]

    extracted_all: dict = {}
    for e in ordered:
        if isinstance(e.extracted_data, dict):
            for k, v in e.extracted_data.items():
                if v and k not in extracted_all:
                    extracted_all[k] = v

    missing_fields: list[str] = []
    if ticket.category == "refund_request" and not ticket.order_id:
        missing_fields.append("Order or invoice reference ID (needed to verify transaction eligibility)")
    if ticket.category == "bug_report" and not (
        "error" in combined_text or "step" in combined_text or "screenshot" in combined_text
    ):
        missing_fields.append("Specific error message, device/browser, or reproduction steps")
    if not ticket.account_id and any(
        w in combined_text for w in ("account", "login", "access", "portal", "billing")
    ):
        missing_fields.append("Account ID or registered username")

    return {
        "message_count": msg_count,
        "latest_snippet": latest_snippet,
        "missing_fields": missing_fields,
        "mentions_damaged": any(w in combined_text for w in ("damaged", "broken", "defective")),
        "mentions_payment": any(w in combined_text for w in ("payment", "charged", "billing", "invoice")),
        "mentions_outage": any(w in combined_text for w in ("outage", "down", "unavailable", "500")),
        "incident_ref": extracted_all.get("incident_ref"),
        "appointment_ref": extracted_all.get("appointment_ref"),
        "student_id": extracted_all.get("student_id"),
    }


def generate_reply_draft(
    ticket: Ticket,
    *,
    emails: list[Email] | None = None,
    organization: Organization | None = None,
    tone: str = "professional",
) -> str:
    """Generate an editable, evidence-grounded reply draft over the full conversation."""
    if ticket.category == "spam":
        return "Flagged as spam — no customer reply recommended."

    signals = _collect_conversation_signals(ticket, emails)
    industry = (organization.industry if organization else "ecommerce") or "ecommerce"
    team_name = f"{organization.name} Support" if organization and organization.name else "MailPilot Support Team"

    if tone == "concise":
        greeting = f"{ticket.customer_name}," if ticket.customer_name else "Hello,"
    else:
        greeting = f"Hi {ticket.customer_name}," if ticket.customer_name else "Hello,"

    subject_ref = f'"{ticket.subject}"'
    order_clause = f" for order {ticket.order_id}" if ticket.order_id else ""
    account_clause = f" on account {ticket.account_id}" if ticket.account_id else ""
    history_note = (
        f" across your {signals['message_count']} messages"
        if signals["message_count"] > 1
        else ""
    )

    empathy_line = ""
    if ticket.followup_count >= 1:
        empathy_line = (
            "Thank you for following up, and we apologize for the wait while we review your case."
            if tone != "concise"
            else "Thank you for following up — we apologize for the delay."
        )
    elif ticket.sentiment == "negative":
        empathy_line = (
            "We understand how frustrating this has been and appreciate your patience."
            if tone == "friendly"
            else "We appreciate your patience while we look into this carefully."
        )

    if ticket.category == "refund_request":
        opening = (
            f"Thank you for reaching out{history_note} regarding your refund inquiry{order_clause} "
            f"({subject_ref})."
        )
        damage_note = (
            " We have noted your report regarding a damaged/defective item."
            if signals["mentions_damaged"]
            else ""
        )
        middle = (
            f"Our billing and support team will verify your account and transaction details before "
            f"confirming any refund eligibility or next steps.{damage_note}"
        )
        closing_ask = (
            "Please share your order or invoice reference ID so we can verify this request."
            if not ticket.order_id
            else "We have your reference on file and will follow up as soon as verification is complete (please note no refund action is finalized until verification concludes)."
        )
    elif ticket.category == "bug_report":
        urgency_note = (
            " We have prioritized this issue for prompt investigation."
            if ticket.urgency in ("critical", "high")
            else ""
        )
        opening = (
            f"Thank you for reporting the technical issue{history_note}{account_clause}{order_clause} "
            f"regarding {subject_ref}.{urgency_note}"
        )
        middle = (
            "Our engineering support team is reviewing the details you shared to confirm the root cause."
        )
        closing_ask = (
            "If available, please reply with any exact error message, approximate timestamp, or reproduction steps."
            if tone != "concise"
            else "Please share any exact error text or steps to reproduce if not already sent."
        )
    else:
        context_tag = ""
        if industry == "healthcare" and signals["appointment_ref"]:
            context_tag = f" (reference {signals['appointment_ref']})"
        elif industry == "education" and signals["student_id"]:
            context_tag = f" (student ID {signals['student_id']})"
        opening = (
            f"Thank you for contacting us{history_note} regarding {subject_ref}"
            f"{account_clause}{context_tag}."
        )
        if ticket.requested_action:
            middle = (
                f"We have noted your request ({ticket.requested_action}) and are reviewing the "
                "accurate details before responding."
            )
        else:
            middle = "Our team is reviewing your inquiry and will confirm verified next steps shortly."
        closing_ask = "Please reply if there is any additional context you would like us to verify."

    paragraphs = [greeting]
    if tone == "concise":
        first_body = f"{opening} {empathy_line}".strip()
        paragraphs.append(first_body)
        paragraphs.append(f"{middle} {closing_ask}".strip())
    else:
        paragraphs.append(f"{opening} {empathy_line}".strip())
        paragraphs.append(f"{middle} {closing_ask}".strip())

    if signals["missing_fields"]:
        missing_lines = "\n".join(f"- {item}" for item in signals["missing_fields"])
        paragraphs.append(
            f"[Information needed before confirming action — verify with customer or internal records]\n{missing_lines}"
        )

    signoff = "Warm regards," if tone == "friendly" else "Best regards,"
    paragraphs.append(f"{signoff}\n{team_name}")
    return "\n\n".join(paragraphs)
