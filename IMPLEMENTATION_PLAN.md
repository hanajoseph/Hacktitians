# MailPilot Implementation Plan

## How to use this plan

Work from top to bottom. Complete one task only, verify it, report it, and stop for user approval. Do not skip ahead because a later screen looks more exciting.

**Status key:** `NOT STARTED` · `IN PROGRESS` · `BLOCKED` · `DONE`

Update a task's status only when the evidence supports it. Keep a short implementation note under completed tasks.

---

## Phase 0 — Understand and protect the repository

### TASK-00 — Repository audit
**Goal:** Understand the existing workspace before changing anything.

Work:
- Inspect root files, folders, package files, backend files, and git status.
- Identify whether the repository is empty, partially built, or contains an existing application.
- Identify existing stack and running commands.
- Compare current state with these documentation files.

Acceptance:
- Beginner-friendly repository summary produced.
- Existing work and risks identified.
- No application files changed.
- No git history or remote changes.

**Status:** NOT STARTED

## Phase 1 — Project foundation

### TASK-01 — Confirm architecture and setup
**Goal:** Establish frontend/backend structure without building product features.

Work:
- Confirm React/Vite and FastAPI/SQLite architecture against repository reality.
- Create only missing scaffold/configuration files.
- Add `.gitignore`, backend requirements, frontend package scripts, and environment example as needed.
- Add health endpoint and a minimal frontend shell.

Acceptance:
- Backend starts.
- `GET /api/health` returns a healthy response.
- Frontend starts and renders the MailPilot shell.
- Frontend can reach backend health endpoint.
- No unrelated feature work.

**Status:** NOT STARTED

### TASK-02 — Design system and application shell
**Goal:** Implement the approved warm editorial visual system.

Work:
- Define design tokens from `UI_UX_GUIDELINES.md`.
- Build sidebar, topbar, page header, navigation, responsive shell.
- Add loading, empty, error, and toast primitives.

Acceptance:
- No blue or purple theme.
- All navigation destinations render a sensible page shell.
- Desktop and mobile layout checked.
- Shared components are reusable.

**Status:** NOT STARTED

### TASK-03 — Database models and persistence
**Goal:** Create reliable data storage before business logic.

Work:
- Define Email, Ticket, Settings, Activity models and relationships.
- Add indexes and uniqueness constraints where appropriate.
- Initialize database safely.
- Add a test database strategy.

Acceptance:
- Tables initialize.
- Create/read/update operations work.
- Foreign keys and uniqueness rules tested.
- Restarting the backend does not erase persisted records.

**Status:** NOT STARTED

## Phase 2 — Core email processing

### TASK-04 — Email ingestion API
**Goal:** Accept one email safely.

Work:
- Define request schemas and validation.
- Implement pasted-email ingestion.
- Persist original sender, subject, body, and received timestamp.
- Return clear validation and duplicate outcomes.

Acceptance:
- Valid email is stored.
- Invalid email is rejected with useful error.
- Original content is preserved.
- API tests pass.

**Status:** NOT STARTED

### TASK-05 — Classification engine
**Goal:** Classify bug, refund, inquiry, and spam.

Work:
- Build deterministic, explainable category scoring.
- Return confidence and reasoning tags.
- Add unit tests for clear and ambiguous cases.

Acceptance:
- All four categories supported.
- Confidence is within 0–100.
- Reasoning tags are returned.
- Ambiguous cases have documented fallback behaviour.
- Tests pass.

**Status:** NOT STARTED

### TASK-06 — Urgency and sentiment engine
**Goal:** Score urgency and sentiment.

Work:
- Implement Critical/High/Medium/Low urgency.
- Implement Negative/Neutral/Positive sentiment.
- Use severity, context, and follow-up cues.
- Return reasoning tags.

Acceptance:
- All levels supported.
- Rules are explainable and tested.
- Follow-up escalation can be applied without losing history.

**Status:** NOT STARTED

### TASK-07 — Information extraction
**Goal:** Extract only information present in the email.

Work:
- Extract sender details, order/account IDs, concise summary, requested action.
- Add pattern tests and missing-data tests.

Acceptance:
- Known ID formats are recognized.
- Missing values remain null.
- No fabricated details.
- Summary and requested action are understandable.

**Status:** NOT STARTED

### TASK-08 — Ticket creation and duplicate prevention
**Goal:** Create one ticket per issue and suppress exact re-imports.

Work:
- Create ticket from a new valid issue.
- Add stable message identity/body fingerprint logic.
- Enforce duplicate behaviour in the service and database.
- Record activity.

Acceptance:
- Re-importing same message does not create another email/ticket or increment follow-up count.
- Duplicate response is visible to the user.
- Tests pass.

**Status:** NOT STARTED

### TASK-09 — Context-aware threading
**Goal:** Attach genuine follow-ups to existing issue tickets.

Work:
- Normalize sender and subject prefixes (Re:, Fwd:, FW:).
- Compare sender, subject, IDs, and contextual text similarity.
- Use conservative configurable threshold.
- Keep different customers separated.
- Append message to conversation and update follow-up count.

Acceptance:
- Same-customer follow-up joins existing ticket.
- Different customers with similar subjects remain separate.
- Exact duplicate is not treated as a follow-up.
- Uncertain match does not silently merge; it follows a safe review/new-ticket policy.
- Unseen-style test cases pass.

**Status:** NOT STARTED

## Phase 3 — SLA and ticket workflow

### TASK-10 — SLA engine and settings
**Goal:** Calculate deadlines and escalation reliably.

Work:
- Add configurable SLA durations.
- Use timezone-aware timestamps.
- Calculate countdown dynamically.
- Identify approaching and overdue tickets.
- Stop active countdown for resolved tickets.

Acceptance:
- Default policy is documented.
- Settings persist.
- Boundary tests cover just-before, at, and after deadline.
- Asia/Kolkata display is correct.
- No static countdown strings stored as truth.

**Status:** NOT STARTED

### TASK-11 — Ticket workflow APIs
**Goal:** Support New, Draft Ready, Ticket Created, Resolved.

Work:
- Implement status updates, edit ticket fields, resolve, and reopen.
- Record activity history.
- Validate allowed state changes.

Acceptance:
- Status changes persist.
- Invalid values are rejected.
- Resolved ticket stops active SLA.
- Reopened ticket behaviour is documented and tested.

**Status:** NOT STARTED

### TASK-12 — Reply draft generation
**Goal:** Generate safe editable replies.

Work:
- Draft from category, sentiment, requested action, and conversation context.
- Never invent order status or unauthorized refund commitments.
- Save editable draft.

Acceptance:
- Draft is editable and persists.
- Draft is grounded in available content.
- Safety tests cover refund and order-status claims.

**Status:** NOT STARTED

## Phase 4 — Frontend experiences

### TASK-13 — Smart Inbox UI
**Goal:** Connect paste, upload, and sample inbox to real APIs.

Acceptance:
- Pasted email submission works.
- CSV and JSON upload work with validation feedback.
- Sample inbox loads.
- Search and filters work.
- Duplicate and partial-failure outcomes are clear.

**Status:** NOT STARTED

### TASK-14 — Ticket details and conversation UI
**Goal:** Display the full issue context.

Acceptance:
- Original emails appear in chronological order.
- Extracted data, classification reasoning, urgency, and SLA appear.
- Reply draft can be edited and saved.
- Status and resolution controls work.

**Status:** NOT STARTED

### TASK-15 — Action Board UI
**Goal:** Make the workflow operational.

Acceptance:
- Four workflow columns show backend tickets.
- Status changes persist through APIs.
- Filters/sorting work.
- SLA and urgency are clearly labelled.
- Responsive layout is usable.

**Status:** NOT STARTED

### TASK-16 — Overview dashboard
**Goal:** Show accurate operational metrics.

Acceptance:
- All metrics come from backend.
- Charts use real API data.
- Metrics update after ticket/email changes.
- Empty/loading/error states work.

**Status:** NOT STARTED

### TASK-17 — Analytics and Settings UI
**Goal:** Expose analytics and configurable rules.

Acceptance:
- Charts reflect stored data.
- SLA and threading settings can be edited.
- Settings persist and affect backend behaviour.
- Validation and feedback are clear.

**Status:** NOT STARTED

## Phase 5 — Integration and judging readiness

### TASK-18 — Bulk sample dataset and demo reset
**Goal:** Provide a reliable repeatable demo.

Acceptance:
- Synthetic dataset covers all required scenarios.
- Loading it repeatedly does not multiply records.
- Demo data can be reset only through a clearly labelled, confirmed action if reset is implemented.
- Dataset includes follow-ups, duplicate messages, different customers with similar subjects, and SLA edge cases.

**Status:** NOT STARTED

### TASK-19 — End-to-end tests and bug fixing
**Goal:** Verify the complete user journey.

Acceptance:
- Ingest → classify → extract → ticket → follow-up merge → duplicate suppression → SLA → draft → resolve works.
- Backend tests pass.
- Frontend build passes.
- Known limitations are documented.
- No fake UI actions remain.

**Status:** NOT STARTED

### TASK-20 — Startup, README, and final demo rehearsal
**Goal:** Make the project easy to run and present.

Acceptance:
- Windows startup script is tested.
- Manual frontend/backend commands are documented.
- Fresh-start instructions are accurate.
- API docs work.
- 3–5 minute demo sequence is documented.
- No secrets are committed.
- User explicitly approves any git push/deployment.

**Status:** NOT STARTED

---

## Final hackathon priority

Do not sacrifice correctness for visual extras. The judging rubric gives substantial weight to end-to-end functionality and SLA correctness, alongside classification accuracy and UI/UX. Complete the core pipeline before optional extensions.
