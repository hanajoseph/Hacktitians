# MailPilot — AI-Powered Email Intelligence & Customer Support Triage

> HackIgnite 1.0 · Problem Statement PS01 · Production-style Full-Stack SaaS

MailPilot combines two interconnected operational systems in one persistent SQLite-backed FastAPI + React platform:
1. **Intelligent Email Management:** Private workspace accounts & organization profiles, optional Google OAuth 2.0 + incremental `historyId` Gmail sync, 10-category Email Intelligence classification (`Personal`, `Professional / Work`, `Transactional`, `Promotional`, `Shopping`, `Financial / Security`, `Healthcare`, `Notifications`, `Spam`, `Other`) with confidence & `Needs Review`, contextual negation handling, flags (`Starred`, `Important`, `Urgent`, `Critical`, `Spam`, `Promotional`), WhatsApp-style read/unread tracking, and combined backend search, filtering, sorting, and pagination.
2. **Customer Support Triage & MailPilot Pulse:** Selective support ticket creation, quote/signature-cleaned duplicate prevention, strict Rule A/B/C TF-IDF email threading, dynamic urgency scoring + **"Why This Priority?"** evidence panel, original-timestamp SLA engine with 75%-elapsed escalation and a non-destructive **`+4 Hours`** hackathon simulator, **MailPilot Pulse** outage clustering (`3+` distinct customers within 1 hour), tone-selectable safe reply drafts + explicitly confirmed Gmail sending, ticket merge/split, and structured human-override `AuditLog` history.

---

## Tech stack

- **Frontend:** React 18, Vite 6, React Router 7, Tailwind CSS 3, Recharts, Lucide React (`#101B2D` Deep Navy / `#F7F8FA` Clean Off-White / `#20B8C0` Teal Cyan)
- **Backend:** Python 3.11+, FastAPI, SQLAlchemy 2, Pydantic 2, custom deterministic + Naive Bayes + TF-IDF NLP services (`Asia/Kolkata` display, UTC storage)
- **Database:** Persistent local SQLite (`backend/mailpilot.db`)
- **Security:** `scrypt` salted password hashing, SHA-256 session tokens, Fernet encrypted OAuth tokens, HMAC-signed OAuth CSRF state, HTML XSS sanitization

---

## Project structure

```text
Hacktitans/
├── backend/
│   ├── app/
│   │   ├── routes/         # auth, organizations, emails, gmail, tickets, sla, incidents, analytics, settings
│   │   ├── services/       # classifier, email_intelligence, sentiment, extractor, duplicate, threading,
│   │   │                   # sla, reply_generator, outage_detector, gmail_service, gmail_crypto, html_sanitizer
│   │   ├── database.py     # SQLite engine, migration-safe init & demo seeding
│   │   ├── models.py       # Organization, User, GmailConnection, Incident, Ticket, Email, Settings, Activity, AuditLog
│   │   └── schemas.py      # Pydantic v2 validation schemas
│   ├── tests/              # 23 pytest test modules (78 unit, security & integration tests)
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   └── src/
│       ├── components/     # Sidebar, Topbar, StatCard, EmailCard, TicketCard, SLATimer, SimulationBanner, Charts, GmailConnectionCard
│       ├── pages/          # Dashboard, Inbox, TicketBoard, Tickets, TicketDetails, IncidentRadar, Analytics, Team, Settings, Login
│       └── services/api.js
├── sample_data/            # Synthetic multi-industry datasets (JSON & CSV)
├── start.bat               # Windows one-click backend + frontend launcher
└── README.md
```

---

## Setup & run instructions

### Option A — Windows launcher (`start.bat`)
Double-click `start.bat` or run from the repository root:
```bat
start.bat
```
It verifies Python and Node.js, initializes `backend\.venv` if missing, installs dependencies, starts FastAPI (`127.0.0.1:8000`) and Vite (`localhost:5173`), and opens your browser.

### Option B — Manual startup
**Backend:**
```powershell
cd backend
..\backend\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -u -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**Frontend:**
```powershell
cd frontend
npm install
npm run dev
```

**Local URLs:**
- Frontend: `http://localhost:5173`
- Backend Health: `http://127.0.0.1:8000/api/health`
- Interactive Swagger API Docs: `http://127.0.0.1:8000/docs`

---

## Environment variables (`backend/.env`)

Copy `backend/.env.example` to `backend/.env` before enabling live Google Gmail OAuth:
- `DATABASE_URL` — defaults to `sqlite:///./mailpilot.db`
- `CORS_ORIGINS` — allowed frontend origins (`http://localhost:5173,http://127.0.0.1:5173`)
- `FRONTEND_URL` — redirect base URL after OAuth callback (`http://localhost:5173`)
- `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI` — required only for live Google Gmail OAuth 2.0 sync and sending (`http://127.0.0.1:8000/api/gmail/callback`)
- `GMAIL_TOKEN_ENCRYPTION_KEY`, `OAUTH_STATE_SECRET` — Fernet encryption key and CSRF state signing secret

All core ingestion, classification, threading, SLA simulation, reply drafting, and Pulse clustering workflows work offline with synthetic data without external API keys.

---

## Demo login credentials

- **Administrator:** `admin@mailpilot.demo` / `Admin@123` (full workspace settings, team, demo reset, organization switch)
- **Manager:** `manager@mailpilot.demo` / `Manager@123` (team tickets, escalations, analytics)
- **Support Agent:** `agent@mailpilot.demo` / `Agent@123` (process emails, drafts, status updates, internal notes)

You can also register a private isolated single-user workspace directly from `/login` (**Create Organization / Personal Workspace**).

---

## Testing commands

**Backend test suite (78 tests):**
```powershell
cd backend
.\.venv\Scripts\python.exe -u -m pytest -v
```

**Frontend production bundle check:**
```powershell
cd frontend
npm run build
```

---

## Source documentation hierarchy

Core project rules and context remain in [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md), [UI_UX_GUIDELINES.md](UI_UX_GUIDELINES.md), [AGENTS.md](AGENTS.md), [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md), and [TASK_WORKFLOW.md](TASK_WORKFLOW.md).
