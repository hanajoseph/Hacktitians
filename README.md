# MailPilot — Smart Email Triage & Action Board

> HackIgnite 1.0 · Problem Statement PS01 · Documentation-first build

MailPilot is a full-stack support operations application that turns incoming customer-support emails into classified, prioritized, trackable tickets. It supports pasted emails, CSV/JSON imports, synthetic sample inboxes, context-aware follow-up threading, duplicate prevention, SLA tracking, editable reply drafts, and an action board.

## The single source of truth

Before changing code, read these documents in order:

1. `PROJECT_CONTEXT.md` — what we are building and the boundaries.
2. `UI_UX_GUIDELINES.md` — visual identity and interaction rules.
3. `AGENTS.md` — mandatory instructions for Antigravity and any coding agent.
4. `IMPLEMENTATION_PLAN.md` — phases, task order, and acceptance gates.
5. `TASK_WORKFLOW.md` — how to work on exactly one task at a time.

If instructions conflict, follow this priority:
1. The official HackIgnite PS01 requirements and safety constraints.
2. `PROJECT_CONTEXT.md` for product scope and data integrity.
3. `AGENTS.md` for agent behaviour.
4. `UI_UX_GUIDELINES.md` for visual decisions.
5. `IMPLEMENTATION_PLAN.md` for sequencing.

## Quick start for the agent

Open the repository root in Antigravity. Paste the bootstrap prompt from the end of this README. The agent must inspect the repository first and must not overwrite unrelated work.

## Suggested stack

- Frontend: React + Vite + JavaScript + React Router
- Styling: Tailwind CSS (or a consistent CSS approach if the repo already has one)
- Charts: Recharts
- Icons: Lucide React
- Backend: Python + FastAPI + Pydantic + SQLAlchemy
- Database: SQLite for the hackathon MVP
- Tests: pytest for backend logic; appropriate frontend checks

Do not introduce additional frameworks or services without explaining why and asking first if the change affects the architecture.

## Core user journey

1. Operator opens Smart Inbox.
2. Operator pastes an email, uploads CSV/JSON, or loads the sample inbox.
3. System validates and processes each message.
4. System classifies category, urgency, and sentiment; extracts supported details.
5. System checks duplicate identity and possible relationship to an existing ticket.
6. A new ticket is created, or a follow-up is appended to the matching ticket.
7. SLA deadline and status are calculated.
8. Operator reviews the ticket, edits a reply draft, changes workflow status, and resolves it.
9. Dashboard and analytics reflect persisted database changes.

## Run instructions

The agent must create and verify exact commands for this repository. Do not assume a `start.bat` works until it has been run successfully.

Expected local development URLs (unless the existing project uses different ports):
- Frontend: `http://localhost:5173`
- Backend: `http://localhost:8000`
- API docs: `http://localhost:8000/docs`

## Bootstrap prompt for Antigravity

Copy this prompt into Antigravity after placing these documentation files in the repository root:

> Read `README.md`, `PROJECT_CONTEXT.md`, `UI_UX_GUIDELINES.md`, `AGENTS.md`, `IMPLEMENTATION_PLAN.md`, and `TASK_WORKFLOW.md` completely. Inspect the existing repository and report what already exists. Do not create or modify application code yet. Do not delete, rename, overwrite, reset, or push anything. Summarize the product, architecture, visual theme, task sequence, and risks in beginner-friendly language. Then identify only the first incomplete task in `IMPLEMENTATION_PLAN.md` and propose its exact files, steps, and acceptance checks. Wait for my approval before implementing that task. Work on one task at a time and stop after its tests pass.
