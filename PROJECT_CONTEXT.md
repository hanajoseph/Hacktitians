# Project Context — MailPilot

## 1. Product identity

**Name:** MailPilot  
**Product:** Smart Email Triage & Action Board System  
**Event:** HackIgnite 1.0  
**Problem statement:** PS01  
**Primary users:** Support and operations staff handling customer emails.

## 2. Problem being solved

Support teams receive mixed inbound emails. Urgent refund requests and critical bug reports can be buried under routine questions and spam. Manual sorting, follow-up tracking, and reply drafting create delays and missed service-level agreement (SLA) targets.

MailPilot converts incoming email messages into structured support tickets and helps operators decide what needs attention first.

## 3. Mandatory scope from PS01

The MVP must support all seven required capabilities:

1. **Email ingestion:** pasted email text, bulk CSV/JSON upload, and one-click sample inbox.
2. **Email classification:** Bug Reports, Refund Requests, General Inquiries, and Spam, with confidence scores or reasoning tags.
3. **Urgency and sentiment:** Critical, High, Medium, Low urgency and detected customer sentiment.
4. **Information extraction:** sender details, order/account IDs, concise issue summary, and requested action.
5. **Context-aware threading and duplicate prevention:** identify follow-ups using sender, subject, and contextual cues; append follow-ups to the existing issue and avoid duplicate tickets.
6. **SLA priority management:** configurable deadlines, countdowns, overdue flags, and escalation as a breach approaches.
7. **Action board and dashboard:** New, Draft Ready, Ticket Created, Resolved states, editable reply drafts, and live metrics.

## 4. Optional extensions — only after the MVP

- Context-aware reply drafts grounded in the full conversation, category, and sentiment.
- Configurable routing and escalation rules.
- Cross-customer clustering for recurring issues or emerging outages.

Reply drafting must never invent order status, claim a refund has been processed, or promise an unauthorized financial action.

## 5. Demo expectations

The end-to-end demo should show:
- An email entering the system.
- Classification and urgency scoring.
- Extracted customer/order information.
- A follow-up email joining an existing ticket.
- Duplicate import suppression.
- An approaching or overdue SLA.
- A ticket moving through the workflow to resolution.
- Dashboard metrics changing based on persisted records.

Judges may test unseen follow-up sequences. Do not hardcode only the sample email subjects or senders.

## 6. Architecture boundaries

Recommended MVP architecture:
- React frontend calls FastAPI REST endpoints.
- FastAPI owns business rules and validation.
- SQLAlchemy persists data in SQLite.
- NLP services are separate Python modules with testable functions.
- Frontend must not independently invent classifications, ticket states, SLA deadlines, or dashboard totals.

No live Gmail or Outlook integration is required. No paid external API is required. Synthetic sample data is allowed and should be clearly identified as synthetic.

## 7. Important domain rules

### Categories
- `bug_report`
- `refund_request`
- `general_inquiry`
- `spam`

Use consistent internal values and human-readable labels in the UI.

### Urgency
- `critical`
- `high`
- `medium`
- `low`

### Sentiment
Use a documented finite set, such as:
- `negative`
- `neutral`
- `positive`

### Ticket workflow
- `new`
- `draft_ready`
- `ticket_created`
- `resolved`

### SLA
PS01 gives examples: Critical Bug 4 hours, Refund 24 hours, Inquiry 48 hours. These are examples, not a complete universal policy. Implement configurable defaults and document the exact default mapping. Spam should not receive an active SLA unless the product owner explicitly chooses otherwise.

Use timezone-aware timestamps. Store timestamps consistently (prefer UTC in the database) and display them in Asia/Kolkata. Countdown values must be calculated from the current time, not stored as static strings. Resolved tickets stop having an active countdown.

### Duplicate email vs related follow-up
These are different cases:
- **Duplicate email:** the same message was imported again. Do not create another message record or increment follow-up count.
- **Follow-up:** a new message from the same customer about the same issue. Preserve it as a new email message in the existing ticket conversation and increment follow-up count.

Never merge different customers merely because their subjects look alike. Matching must be explainable and conservative.

### Data integrity
- Never invent missing sender, order, account, or phone information.
- Store missing extracted values as null.
- Keep original email content and timestamps.
- Keep an audit/activity record for important ticket status changes.
- Make sample data loading repeatable without creating duplicate records.

## 8. Non-goals for the first MVP

- Live mailbox OAuth/IMAP connection.
- Real refunds, payments, or financial transactions.
- Sending emails to real customers.
- Real emergency dispatch or external messaging.
- Paid LLM dependency.
- Complex multi-tenant enterprise permissions.

## 9. Definition of a successful MVP

A fresh local setup can start both services; a user can load or ingest emails; backend logic produces persisted and explainable results; follow-ups and duplicates are handled differently; SLA state is correct; ticket workflow changes persist; analytics reflect database data; and the main journey can be demonstrated without external credentials.
