"""Safe, grounded, rule-based reply draft generator for MailPilot (TASK-12).

Drafts never fabricate order status, claim refunds have been processed, or
promise unauthorized financial actions.
"""

from app.models import Ticket


def generate_reply_draft(ticket: Ticket) -> str:
    """Generate an editable, context-aware customer support reply draft."""
    if ticket.category == "spam":
        return "Flagged as spam — no customer reply recommended."

    greeting = f"Hi {ticket.customer_name}," if ticket.customer_name else "Hello,"
    subject_ref = f'"{ticket.subject}"'
    order_clause = f" for order {ticket.order_id}" if ticket.order_id else ""
    account_clause = f" on account {ticket.account_id}" if ticket.account_id else ""

    empathy_line = ""
    if ticket.followup_count >= 1:
        empathy_line = (
            "Thank you for following up, and we apologize for the delay in getting back to you."
        )
    elif ticket.sentiment == "negative":
        empathy_line = (
            "We understand how frustrating this situation is and appreciate your patience."
        )

    if ticket.category == "refund_request":
        opening = (
            f"Thank you for contacting us regarding your refund inquiry{order_clause} "
            f"({subject_ref})."
        )
        middle = (
            "Our support and billing team needs to review the transaction details and "
            "verify eligibility before confirming any refund next steps."
        )
        if not ticket.order_id:
            closing_ask = (
                "If you have an order or invoice reference number available, please reply "
                "with it so we can verify your request faster."
            )
        else:
            closing_ask = (
                "We will update you once our verification is complete."
            )
    elif ticket.category == "bug_report":
        urgency_note = (
            " We have prioritized this issue for prompt review."
            if ticket.urgency in ("critical", "high")
            else ""
        )
        opening = (
            f"Thank you for reporting the technical issue{account_clause}{order_clause} "
            f"regarding {subject_ref}.{urgency_note}"
        )
        middle = (
            "Our engineering support team is reviewing the behaviour you described."
        )
        closing_ask = (
            "If possible, please share any error message, approximate timestamp, or "
            "steps to reproduce so our team can investigate more effectively."
        )
    else:
        # general_inquiry
        opening = f"Thank you for reaching out regarding {subject_ref}{account_clause}."
        if ticket.requested_action:
            middle = (
                f"We have noted your request ({ticket.requested_action}) and our team is "
                "reviewing the relevant details for you."
            )
        else:
            middle = (
                "Our support team is reviewing your question and will share accurate "
                "information shortly."
            )
        closing_ask = "Please let us know if there are any additional details you would like us to check."

    paragraphs = [greeting]
    if empathy_line:
        paragraphs.append(f"{opening} {empathy_line}")
    else:
        paragraphs.append(opening)
    paragraphs.append(f"{middle} {closing_ask}".strip())
    paragraphs.append("Best regards,\nMailPilot Support Team")
    return "\n\n".join(paragraphs)
