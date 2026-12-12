# MAILPILOT — ANTIGRAVITY PROJECT OPERATING GUIDE

> **Purpose:** This file is the persistent source of truth for Antigravity agents working on the existing MailPilot repository. Read it before every task. It is designed to prevent context drift, unnecessary rewrites, parallel task execution, token waste, and accidental damage.

---

## 0. START HERE — NON-NEGOTIABLE RULES

You are working on an **existing project**. Your job is to inspect, continue, repair, and improve it—not replace it.

1. **Do not rebuild from scratch.** Preserve the existing architecture, working features, folder structure, and conventions unless a documented technical reason requires a change.
2. **One task per agent run.** Never implement multiple tasks in one run. Do not start another task automatically.
3. **Do not guess.** Inspect the relevant code and documentation before making decisions.
4. **Do not overwrite blindly.** Read a file before editing it. Make the smallest safe change.
5. **Do not fabricate functionality.** No fake metrics, fake AI analysis, fake persistence, decorative controls, or success messages for actions that did not happen.
6. **Do not change the stack, database, authentication model, or major architecture without explaining the reason and receiving approval.**
7. **Do not add dependencies unless necessary.** Explain why a dependency is needed before adding it.
8. **Do not remove existing features or data.** Ask before destructive changes, migrations that may lose data, file deletion, or broad refactoring.
9. **Do not expose secrets.** Never commit `.env`, credentials, tokens, private user data, or API keys. Use environment variables and update `.env.example` with placeholders only.
10. **Test the change you make.** Do not claim a feature works unless you ran an appropriate check.
11. **Keep documentation and project state current.** Update `PROJECT_STATE.md` at the end of every completed task.
12. **Stop after reporting.** Wait for the user to explicitly authorize the next task.

If instructions conflict, prioritize: (1) user’s latest explicit instruction, (2) this file, (3) existing project documentation, (4) established codebase conventions.

---

## 1. PRODUCT DEFINITION

### Product name
**MailPilot**

### Product description
MailPilot is an AI-assisted email triage and workflow management platform. It ingests incoming messages, understands their intent, identifies urgency and sentiment, extracts useful information, groups legitimate follow-ups, prevents duplicate tickets, tracks service deadlines, and helps teams take action.

MailPilot is **not limited to shopping or e-commerce**. It is intended to support different organizations through configurable industry profiles and workflow rules.

Examples:
- **Healthcare administration:** appointment requests, billing queries, report requests, administrative support.
- **E-commerce:** refund requests, delivery issues, payment failures, order queries, product complaints.
- **Education:** admission questions, fee queries, examination issues, certificate requests.
- **IT/software:** bug reports, access problems, technical support, incident reports.
- **General business:** vendor queries, internal requests, employee support, document requests.
- **Custom organization:** organization-defined categories, fields, routing, and SLA policies.

The underlying processing engine should be reusable. Industry profiles configure categories, extraction fields, priorities, routing, and SLA rules. Do not create separate applications for each industry.

### Safety boundary
For healthcare and other sensitive sectors, MailPilot handles administrative email triage only. It must not diagnose, provide clinical decisions, or independently determine medical emergencies. Use synthetic data in demonstrations. Treat personal and sensitive information carefully.

---

## 2. HACKATHON REQUIREMENTS — PRESERVE THESE

The project is based on **HackIgnite PS01: Smart Email Triage & Action Board System**.

The following are mandatory baseline capabilities:

1. Email ingestion through pasted email text, bulk CSV/JSON upload, and a one-click sample inbox.
2. Classification into:
   - Bug Reports
   - Refund Requests
   - General Inquiries
   - Spam
3. Urgency and sentiment analysis:
   - Urgency: Critical, High, Medium, Low
   - Sentiment: Negative, Neutral, Positive
4. Information extraction:
   - Sender details
   - Order/account identifiers when present
   - Concise issue summary
   - Requested action
5. Context-aware follow-up threading and duplicate prevention.
6. Configurable SLA deadlines, countdowns, overdue flags, and escalation.
7. Action board with workflow states:
   - New
   - Draft Ready
   - Ticket Created
   - Resolved
8. Editable reply drafts and live dashboard metrics.

Important competition constraints:
- Live Gmail or Outlook integration is **not required**.
- Paid APIs and live payment gateways are **not required**.
- Judges may test unseen follow-up sequences.
- Demonstrate a complete flow from ingestion to resolution.
- Optional extensions include context-aware replies, configurable routing/escalation, and cross-customer issue clustering.

Do not weaken or remove the mandatory baseline while adding multi-industry capabilities.

---

## 3. PRODUCT DECISIONS

Use these decisions unless the existing implementation has a working, documented alternative. If it does, report the difference and ask before changing it.

### MailPilot login vs mailbox login
- The login page is for signing into **MailPilot**, not signing into Gmail or Outlook.
- A demo/local authentication flow is sufficient for the hackathon if secure production authentication is not already implemented.
- Do not add Google OAuth merely to make the login page work.
- Mailbox provider connections are a separate, optional future integration.

### Sending email
- The MVP must generate, edit, save, and copy reply drafts.
- Actual email delivery is not mandatory.
- A simulated send action may be used only if clearly labelled as a demo simulation.
- Never claim that an email was sent if no real sending integration exists.

### Industry profiles
- Support a general/default profile and configurable industry profiles.
- Keep PS01 categories available as the baseline.
- Industry-specific categories may extend or map to the baseline.
- Apply organization-specific extraction fields, routing, priorities, and SLAs.
- Do not overbuild a complex multi-tenant SaaS platform before the core hackathon workflow is reliable.

### Signature differentiator
**MailPilot Pulse — Emerging Issue & Incident Radar**

Detect recurring complaints across different customers, cluster related emails, show affected customer counts and supporting tickets, identify rising complaint volume, and recommend human review.

Rules:
- A suspected incident is not automatically a confirmed outage.
- Show evidence and related ticket IDs.
- Do not merge different customers’ tickets.
- Require a human to confirm or reject an incident.
- Calculate results from actual imported data; do not hardcode incidents.

---

## 4. TECHNOLOGY AND ARCHITECTURE

First inspect the repository and record the actual stack. The previously documented target stack is:

- Frontend: React + Vite + JavaScript
- Backend: Python + FastAPI
- Database: SQLite for the hackathon MVP
- ORM: SQLAlchemy
- Validation: Pydantic

These are **expected/documented choices, not permission to replace the current stack**. Verify the actual implementation first.

Architecture principles:
- Frontend communicates with backend through API endpoints.
- Business logic belongs in backend services, not UI components.
- NLP/classification logic should be isolated and testable.
- Database persistence must be real.
- Use clear separation between routes, services, models, schemas, and configuration where consistent with the existing structure.
- Use UTC for stored timestamps and the organization’s configured timezone for display.
- Keep provider integrations optional and separate from the core ingestion pipeline.

Do not introduce a new framework, database, queue, vector database, or external AI service without a concrete need and user approval.

---

## 5. DESIGN SYSTEM

The chosen visual direction is a **premium, warm, minimal, editorial-style enterprise SaaS dashboard**.

Use the existing design system if it already follows this direction. Otherwise, improve it progressively, page by page.

### Palette
| Purpose | Color |
|---|---|
| Main background | `#F4EFE5` |
| Card/surface | `#FFFEFA` |
| Secondary surface | `#EAE4D8` |
| Primary text | `#292B26` |
| Secondary text | `#77766D` |
| Primary green | `#526B52` |
| Dark green | `#3E5540` |
| Soft sage | `#DCE4D5` |
| Terracotta | `#C56B4A` |
| Soft terracotta | `#F3DED4` |
| Gold | `#D6A84F` |
| Borders | `#DED8CC` |

Use Inter or Geist if already available or easily supported by the current setup.

### Visual principles
- Consistent spacing, typography, border radius, and icon style.
- Clear information hierarchy and readable tables.
- Restrained shadows and subtle transitions.
- Responsive desktop, tablet, and mobile layouts.
- Accessible contrast, focus states, and keyboard navigation.
- Useful loading, empty, error, and success states.
- No excessive gradients, neon colors, glassmorphism, oversized cards, or unnecessary animation.
- Never redesign every page in one uncontrolled operation.

### Urgency colors
Use only these three urgency colors consistently:
- Critical/High: red
- Medium: yellow
- Low: green

Do not confuse urgency colors with the brand palette. Use accessible shades and labels/icons so status is not communicated by color alone.

---

## 6. REQUIRED USER EXPERIENCE

### Main application navigation
Use the existing route structure where possible. The intended modules are:

- Overview
- Smart Inbox
- Action Board
- Tickets / Ticket History
- Incident Radar (MailPilot Pulse)
- Analytics
- Team (if roles/team features exist)
- Settings
- Help

### User-friendly global search
Search should support relevant fields across the full dataset:
- Customer name
- Sender email
- Subject
- Email body text
- Ticket ID
- Order/account ID
- Incident ID
- Assigned employee, if available

Requirements:
- Case-insensitive and partial matching.
- Debounced input where appropriate.
- Clear-search action.
- Loading, error, and no-results states.
- Do not search only the current visible page.
- Preserve active filters when the query changes.
- Avoid a full page reload for each query.
- Do not claim semantic/AI search unless it is actually implemented.

### Filtering
Provide appropriate filters for:
- Category
- Urgency
- Sentiment
- Ticket status
- SLA status
- Assigned employee
- Received/updated date
- Industry/profile, where relevant
- Incident association, where relevant

Show active filters and provide a clear-all action. Filters must combine correctly.

### Sorting
Provide useful sorting choices:
- Highest priority first
- Lowest priority first
- Nearest SLA deadline
- Oldest received
- Most recently received
- Most recently updated
- Most negative sentiment
- Most follow-ups
- Customer A–Z / Z–A

Filtering determines which records appear; sorting determines their order. Keep these behaviours independent.

### Saved views
If feasible after core search/filter/sort works, allow users to save views such as:
- Critical Emails
- Overdue Tickets
- My Assigned Tickets
- Unassigned Tickets
- Negative Feedback
- Pending Refund Requests

Do not implement saved views before basic search, filters, and sorting are reliable.

---

## 7. FUNCTIONAL MODULES

Implement in dependency order and only one task at a time.

### A. Authentication and organization context
- MailPilot login, not Gmail login.
- Demo/local accounts for hackathon use.
- Organization profile and industry selection.
- Roles only if the existing architecture supports them cleanly.
- Enforce permissions in backend when role-based access is implemented.
- Do not pretend frontend-only route hiding is security.

### B. Email ingestion
- Paste email form with sender, subject, body, and timestamp.
- CSV and JSON upload.
- Drag-and-drop if supported cleanly.
- Preview and validate before import.
- Report successful, invalid, and duplicate rows.
- Load Sample Inbox.
- Repeated sample loading must not multiply records.

### C. Classification
Baseline categories: Bug Reports, Refund Requests, General Inquiries, Spam.
- Return category, confidence, evidence/reasoning, and processing status.
- Use explainable, deterministic rules first if no reliable ML model exists.
- Do not invent confidence scores.
- Handle ambiguous cases safely.
- Industry profiles can extend categories without removing baseline categories.

### D. Urgency and sentiment
- Urgency: Critical, High, Medium, Low.
- Sentiment: Negative, Neutral, Positive.
- Consider context and severity, not isolated keywords only.
- Return an explanation.
- Repeated unresolved follow-ups may increase priority when justified.
- Keep rules testable and configurable.

### E. Information extraction
Extract only information present in the email:
- Customer/sender details
- Order/account/reference IDs
- Phone number if present and needed
- Issue summary
- Requested action
- Relevant dates
- Industry-specific fields when configured

Missing information remains null/unknown. Never fabricate values.

### F. Duplicate prevention
- Use stable message IDs when available.
- Use normalized content fingerprints as a fallback.
- Do not create duplicate messages or tickets for exact duplicate imports.
- Distinguish exact duplicates from legitimate follow-ups.
- Report duplicate handling clearly.

### G. Context-aware threading
Consider:
- Sender identity
- Normalized subject (`Re:`, `Fwd:`, `FW:`)
- Message/reference headers if available
- Order/account IDs
- Contextual similarity

Do not merge different customers merely because their subjects match. If a match is uncertain, show a suggested relationship for human review. Preserve chronological message history.

### H. SLA engine
- Use PS01 example values as initial defaults: Critical Bug 4 hours, Refund 24 hours, General Inquiry 48 hours.
- Make category/urgency mappings configurable.
- Do not apply an active SLA to Spam by default.
- Calculate deadlines from stored timestamps and policy.
- Display countdowns dynamically.
- Flag approaching and overdue deadlines.
- Escalate according to configured rules.
- Resolved tickets stop having an active countdown.
- Store timestamps in UTC and display in the configured timezone.

### I. Action Board
Workflow states:
- New
- Draft Ready
- Ticket Created
- Resolved

Support:
- Kanban and/or table view, depending on current implementation.
- Search, filters, sorting, assignment if available.
- Ticket opening and status changes.
- Resolve/reopen.
- Database persistence for all changes.

### J. Ticket details and reply drafts
Show:
- Ticket/customer details
- Full chronological email thread
- Category, urgency, sentiment, and reasoning
- Extracted information
- SLA status
- Assignment
- Internal notes if implemented
- Activity history
- Editable reply draft

Reply assistant:
- Use the available email/thread context.
- Offer professional, friendly, or concise tone if feasible.
- Allow edit, regenerate, save, and copy.
- Clearly label generated text as a draft.
- Never invent order status, refund completion, appointment confirmation, or other unverified actions.

### K. Dashboard and analytics
Use real backend/database data for:
- Total emails
- Open tickets
- Critical/high-priority tickets
- Overdue tickets
- Resolved tickets
- SLA compliance
- Average resolution time
- Duplicate messages prevented
- Follow-ups merged
- Category/urgency/sentiment distribution
- Email and resolution trends

Use useful date filters. Show empty states when there is no data. Never hardcode production-looking numbers.

### L. MailPilot Pulse — Incident Radar
- Cluster recurring complaints across different customers.
- Show affected customer count and related tickets.
- Show evidence and a concise summary.
- Detect increasing complaint volume if sufficient timestamped data exists.
- Statuses: Suspected, Under Review, Confirmed, Resolved, Rejected.
- Human confirmation/rejection required.
- Never merge different customers’ tickets.
- Never label a suspected issue as a confirmed outage.
- Use actual imported emails, not hardcoded incidents.

### M. Settings
Only expose settings that genuinely affect application behaviour:
- Organization profile and timezone
- Categories and industry profile
- SLA policies and warning thresholds
- Routing/escalation rules
- Classification/threading thresholds
- User preferences where implemented

---

## 8. DATA, PRIVACY, AND SECURITY

- Use synthetic sample data for demos.
- Do not commit real personal or patient data.
- Validate and sanitize imported data.
- Enforce file type and size limits.
- Protect against malformed CSV/JSON input.
- Do not render untrusted email HTML unsafely.
- Keep secrets out of source control.
- Hash passwords if password authentication exists.
- Validate authorization on the backend.
- Avoid logging full sensitive email bodies unnecessarily.
- Do not send emails or trigger external actions without explicit authorization.
- Ask before destructive database operations or migrations.

---

## 9. TESTING AND ACCEPTANCE

Test each task at the smallest relevant level.

### Core acceptance scenarios
1. A valid new email is ingested.
2. A refund request is classified appropriately.
3. A bug report receives an explainable priority.
4. Spam is categorized.
5. Missing fields are not fabricated.
6. An exact duplicate is suppressed.
7. A legitimate follow-up joins the correct thread.
8. A different customer is not incorrectly merged.
9. SLA deadline and countdown are correct.
10. An approaching/overdue ticket is flagged correctly.
11. A resolved ticket stops its active countdown.
12. A draft can be edited and saved.
13. Search finds records beyond the current page.
14. Filters combine correctly.
15. Sorting works after filtering.
16. Dashboard metrics reflect database changes.
17. Incident Radar shows evidence for detected clusters.
18. Sample data can be loaded repeatedly without duplication.

### Checks
Use the commands already defined in the project. Inspect `package.json`, Python dependency files, and existing test configuration before choosing commands.

As relevant:
- Backend unit tests
- API tests
- Frontend production build
- Lint/type checks if configured
- Browser/manual UI checks
- Database persistence checks

If a check cannot be run, state exactly why. Never report an unrun test as passed.

---

## 10. TASK EXECUTION PROTOCOL

Every agent run must do exactly one task.

### Before coding
1. Read this file.
2. Read `PROJECT_STATE.md` if it exists.
3. Read the relevant existing implementation-plan entry.
4. Inspect only the files needed for the current task.
5. Identify dependencies and risks.
6. Present a concise task plan.
7. Wait for approval if the user has not already approved that exact task.

### During coding
- Keep the change focused.
- Follow existing code conventions.
- Avoid unrelated cleanup.
- Do not edit unrelated modules.
- Do not silently change APIs or database schemas.
- If a blocker requires scope expansion, stop and explain it.

### After coding
1. Run relevant tests/checks.
2. Fix regressions caused by this task.
3. Inspect the diff.
4. Confirm no secrets or unrelated files were added.
5. Update `PROJECT_STATE.md`.
6. Update the implementation plan only for the task actually completed.
7. Report results and stop.

### Required completion report
Use this exact structure:

**Task:** [ID and name]  
**Status:** Completed / Partially completed / Blocked  
**What changed:** [short bullets]  
**Files changed:** [file paths and purpose]  
**Tests run:** [commands/checks]  
**Results:** [pass/fail with evidence]  
**Known limitations:** [if any]  
**Next task suggestion:** [one task only — do not start it]

Then stop and wait for the user.

---

## 11. CONTEXT AND TOKEN-EFFICIENCY RULES

The user frequently reaches agent usage/context limits. Work efficiently.

- Do not repeatedly print the entire repository tree.
- Do not reread every project file for every small task.
- Read this guide and `PROJECT_STATE.md`, then inspect only the relevant files.
- Use concise plans and reports.
- Do not restate the entire product vision in every response.
- Do not generate long explanations when a short, clear explanation is enough.
- Do not create multiple alternative implementations unless asked.
- Do not run broad scans or full test suites after every tiny change unless risk requires them.
- Run focused tests first; run broader regression tests at integration milestones.
- Do not repeatedly ask questions already answered in this guide or project state.
- If context is running low, stop at a safe point, update `PROJECT_STATE.md`, and provide a short handoff.
- Never guess the next task after a context reset. Read `PROJECT_STATE.md` and verify the actual repository state.

---

## 12. PROJECT STATE FILE — REQUIRED HANDOFF

Maintain a separate file named `PROJECT_STATE.md` at the repository root.

Update it after every completed task. Keep it short and factual.

Use this template:

```md
# MailPilot — Current Project State

Last updated: YYYY-MM-DD

## Current phase
[Phase name]

## Last completed task
[Task ID and short description]

## Verified working
- [Only features actually tested]

## In progress
- [Task ID and exact status, or None]

## Known issues / blockers
- [Issue and relevant file, or None]

## Important implementation decisions
- [Only decisions that affect future work]

## Next approved task
[One task only, or "Awaiting user approval"]

## Verification
- [Tests/checks run and results]
```

Do not mark a feature as working merely because code exists. It must have been verified.

If `PROJECT_STATE.md` already exists, preserve its useful history and update it rather than replacing it carelessly.

---

## 13. FIRST ACTION

If this is the first run using this guide:

**TASK-00 — AUDIT THE EXISTING PROJECT**

- Inspect the repository and local workspace.
- Read existing project instructions and plans.
- Verify the actual stack and folder structure.
- Identify working, incomplete, broken, and missing functionality.
- Review UI, backend, database, ingestion, classification, threading, SLA, search, filtering, and sorting.
- Compare the implementation with the mandatory PS01 requirements.
- Recommend a prioritized sequence of small tasks.

Do not modify application code during TASK-00.

You may create `PROJECT_STATE.md` only if it does not exist and only after reporting the audit findings; do not overwrite existing project state.

Present the audit and recommend **one first implementation task**. Wait for the user’s approval.

---

## FINAL RULE

**Inspect → Plan → Wait for approval → Implement one task → Test → Update PROJECT_STATE.md → Report → Stop.**

The objective is a genuinely working, reliable, polished MailPilot application—not a large code dump, not a visual-only prototype, and not an uncontrolled rewrite.