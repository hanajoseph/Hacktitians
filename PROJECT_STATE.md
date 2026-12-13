# MailPilot — Current Project State

Last updated: 2026-12-13

## Current phase
Separate Platform Administrator Dashboard & Role-Based Authentication Complete (Running Live on MySQL 8.0)

## Last completed task
`PLATFORM-ADMIN-SEPARATION — Role-Separated Regular User vs. Platform Administration Dashboards, Feedback System, User Management, Analytics, System Health & RBAC`

## Verified working
- **Two Distinct Role Experiences on One `/login` Page:**
  - Regular Users (`personal_user`) land on **My Operations Overview** (`/`) with `USER_NAV_GROUPS` (Overview, Smart Inbox, Action Board, Tickets, Incident Radar, Analytics, Send Feedback, Settings) and are blocked (`403` / route redirect) from all `/api/admin/*` and `/admin*` views.
  - Platform Administrator (`administrator`, `.env`-bootstrapped into `"MailPilot Platform Administration"`) lands directly on **Platform Administration Dashboard** (`/admin`) with dedicated `ADMIN_NAV_GROUPS` (`Admin Dashboard`, `All Users / Active / Inactive`, `Platform Analytics`, `Reviews & Feedback / Feature Requests`, `System Health / Audit & Error Logs`, `Admin Profile & Settings`, `Sign Out`).
- **Database Schema & MySQL 8.0 Live Connection:**
  - Added `User.last_login_at` + `Feedback` model (`feedbacks` table) + `_ensure_mysql_columns` and `_ensure_sqlite_columns` non-destructive migrations.
  - Running live against `MySQL 8.0` (`mailpilot` schema) with `.env`-configured `ADMIN_EMAIL` / `ADMIN_PASSWORD`.
- **Acceptance Tests 1–6 & Full Regression Suite:**
  - `.\.venv\Scripts\python.exe -u -m pytest -q` -> **86 passed, 1 warning in 145.84s** across all 26 test modules (including [test_admin_platform_rbac.py](backend/tests/test_admin_platform_rbac.py) and [test_mysql_and_env_admin.py](backend/tests/test_mysql_and_env_admin.py)).
  - `.\node_modules\.bin\vite.cmd build` -> **Passed (12.75s, zero chunk warnings)**.
  - Live HTTP verification on MySQL 8.0 -> `login: 200 org: MailPilot Platform Administration dash: 200 mysql users: 200 fb: 200 sys: 200 fe: 200`.

## Known issues / blockers
- Live Google Gmail OAuth & real mailbox sync require adding `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in `backend/.env` (Gmail backend & mocked transport tests pass).
- Interactive Chrome DOM verification via `chrome_devtools` MCP was unavailable in this session; verified live endpoints over HTTP and production bundle via Vite.
