# MailPilot — AI-Powered Email Intelligence & Customer Support Triage

> HackIgnite 1.0 · Problem Statement PS01 · Full-Stack SaaS Platform

MailPilot combines two interconnected operational systems in one persistent **MySQL / SQLite-backed** FastAPI + React platform, with role-based workspaces for individual users and platform administrators:

1. **Intelligent Email Management:** Isolated personal/industry workspaces (`Personal`, `Healthcare`, `E-commerce`, `Industrial / Corporate`, `Education`, `IT`, `Other`), optional Google OAuth 2.0 + incremental `historyId` Gmail sync, 10-category Email Intelligence classification (`Personal`, `Professional / Work`, `Transactional`, `Promotional`, `Shopping`, `Financial / Security`, `Healthcare`, `Notifications`, `Spam`, `Other`) with confidence scoring & `Needs Review`, contextual negation handling, smart flags (`Starred`, `Important`, `Urgent`, `Critical`, `Spam`, `Promotional`), WhatsApp-style read/unread tracking, and backend-driven search, filtering, sorting, and pagination.
2. **Customer Support Triage & MailPilot Pulse:** Selective support ticket creation, quote/signature-cleaned duplicate prevention, strict Rule A/B/C TF-IDF email threading, dynamic urgency scoring + **"Why This Priority?"** evidence panel, original-timestamp SLA engine with 75%-elapsed escalation and a non-destructive **`+4 Hours`** hackathon simulator, **MailPilot Pulse** outage clustering (`3+` distinct customers within 1 hour), tone-selectable safe reply drafts + explicitly confirmed Gmail sending, ticket merge/split, and structured human-override `AuditLog` history.
3. **Role-Based Platform Administration (`/admin`):** Environment-bootstrapped Platform Administrator (`ADMIN_EMAIL` / `ADMIN_PASSWORD`) with a dedicated Admin Dashboard, User Management (activate/deactivate accounts without exposing private email bodies or OAuth tokens), Platform Analytics, Customer Reviews & Feedback management, and live System Health monitoring.

---

## Tech stack

- **Frontend:** React 18, Vite 6, React Router 7, Tailwind CSS 3, Recharts, Lucide React (`#101B2D` Deep Navy / `#F7F8FA` Clean Off-White / `#20B8C0` Teal Cyan)
- **Backend:** Python 3.11+, FastAPI, SQLAlchemy 2, Pydantic 2, custom deterministic + Naive Bayes + TF-IDF NLP services (`Asia/Kolkata` display, UTC storage)
- **Database:** MySQL 8.0+ via PyMySQL (`mysql+pymysql://...`) or local SQLite (`sqlite:///./mailpilot.db`)
- **Security:** `scrypt` salted password hashing, SHA-256 session tokens, Fernet encrypted OAuth tokens, HMAC-signed OAuth CSRF state, HTML XSS sanitization, backend-enforced RBAC (`personal_user` vs `administrator`)

---

## Project structure

```text
Hacktitans/
├── backend/
│   ├── app/
│   │   ├── routes/         # admin, analytics, auth, emails, feedback, gmail, incidents, organizations, settings, sla, tickets
│   │   ├── services/       # auth, classifier, duplicate, email_intelligence, extractor, gmail_crypto, gmail_service,
│   │   │                   # html_sanitizer, industry_profiles, outage_detector, reevaluate, reply_generator,
│   │   │                   # seed_demo, sentiment, sla, threading
│   │   ├── database.py     # SQLAlchemy MySQL/SQLite engine, safe schema migrations & .env Admin sync
│   │   ├── models.py       # Organization, User, UserSession, GmailConnection, Incident, Ticket, Email, Settings, Activity, AuditLog, Feedback
│   │   └── schemas.py      # Pydantic v2 validation schemas
│   ├── tests/              # 27 pytest test modules (87 unit, security, RBAC & integration tests)
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   └── src/
│       ├── components/     # Charts, EmailCard, Feedback, GmailConnectionCard, PriorityBadge, Sidebar, SimulationBanner, SLATimer, StatCard, TicketCard, Topbar
│       ├── pages/          # AdminAnalytics, AdminDashboard, AdminFeedback, AdminSystem, AdminUsers, Analytics, Dashboard, FeedbackSubmit, Inbox, IncidentRadar, Login, Settings, Team, TicketBoard, TicketDetails, Tickets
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
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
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

Copy `backend/.env.example` to `backend/.env` and configure:
- `DATABASE_URL` — MySQL connection string (`mysql+pymysql://root:your-mysql-password@127.0.0.1:3306/mailpilot`) or `sqlite:///./mailpilot.db`
- `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `ADMIN_FULL_NAME` — Platform Administrator account credentials synced on startup (stored hashed in DB)
- `DEMO_USER_PASSWORD` — optional shared local password for seeded industry demo accounts (never commit real passwords)
- `CORS_ORIGINS` — allowed frontend origins (`http://localhost:5173,http://127.0.0.1:5173`)
- `FRONTEND_URL` — redirect base URL after OAuth callback (`http://localhost:5173`)
- `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI` — required only for live Google Gmail OAuth 2.0 sync and sending (`http://127.0.0.1:8000/api/gmail/callback`)
- `GMAIL_TOKEN_ENCRYPTION_KEY`, `OAUTH_STATE_SECRET` — Fernet encryption key and CSRF state signing secret

All core ingestion, classification, threading, SLA simulation, reply drafting, and Pulse clustering workflows work offline with synthetic data without external API keys.

---

## Seeded industry demo workspaces

To populate four realistic regular user accounts (`Personal`, `Healthcare`, `E-commerce`, `Industrial / Corporate`) and 25 classified synthetic emails idempotently into your configured database:

```powershell
cd backend
.\.venv\Scripts\python.exe -u -m app.services.seed_demo
```

- Pass `--recreate` to safely reset only the `@demo.mailpilot.test` accounts and their isolated workspaces without touching genuine registered accounts or Platform Admin records.
- Generated local passwords for the demo accounts are printed by the CLI and stored in gitignored `backend/.env.demo` (never hardcoded in frontend JS or committed to source control).
- Regular users can also register private workspaces directly from `/login` (**Create Account**).

---

## Testing & build commands

**Backend test suite (87 tests across 27 modules):**
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q
```

**Frontend production bundle check:**
```powershell
cd frontend
npm run build
```

---

## Source documentation hierarchy

Core project rules and context remain in [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md), [UI_UX_GUIDELINES.md](UI_UX_GUIDELINES.md), [AGENTS.md](AGENTS.md), [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md), and [TASK_WORKFLOW.md](TASK_WORKFLOW.md).
