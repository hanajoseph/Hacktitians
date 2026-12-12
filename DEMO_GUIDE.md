# MailPilot — Setup, Startup & Live Demo Guide

> Kept separate from `README.md` so your original repository documentation files remain unmodified.

## 1. Prerequisites

- **Python 3.11+** (`python --version`)
- **Node.js LTS + npm** (`node --version`, `npm --version`)

---

## 2. One-Click Windows Startup (`start.bat`)

From the repository root, double-click `start.bat` or run it from Command Prompt:

```cmd
start.bat
```

What `start.bat` does automatically:
1. Verifies Python and Node.js availability.
2. Creates `backend\.venv` if missing.
3. Installs `backend\requirements.txt` if `uvicorn` is not installed.
4. Installs `frontend\node_modules` if missing.
5. Starts **FastAPI** (`http://127.0.0.1:8000`) and **Vite** (`http://localhost:5173`) in separate terminal windows.
6. Opens `http://localhost:5173` in your default browser.

- **Frontend:** `http://localhost:5173`
- **Backend Health:** `http://127.0.0.1:8000/api/health`
- **Swagger API Docs:** `http://127.0.0.1:8000/docs`

---

## 3. Manual Startup Commands (Fresh Setup)

### Backend (`backend/`)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### Frontend (`frontend/`)

```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

*(In Command Prompt `cmd.exe`, use `npm install` and `npm run dev`.)*

---

## 4. Running Automated Tests & Production Build

### Backend unit, integration & E2E tests (49 tests)

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

### Frontend production bundle check

```powershell
cd frontend
npm.cmd run build
```

---

## 5. 3–5 Minute HackIgnite Demo Sequence

1. **Start clean:** Open **Smart Inbox** → **Sample Inbox** tab. If old demo data is present, click **Reset Demo Data** and confirm.
2. **Overview empty state:** Show **Overview** (`/`), confirming metrics start at `0` with no hardcoded numbers.
3. **One-click sample load:** Return to **Smart Inbox** → **Sample Inbox** → click **Load Sample Inbox (24 Synthetic Emails)**. Point out the batch summary: **20 new tickets created**, **3 follow-ups merged**, **1 duplicate blocked**, **0 failures**.
4. **Live paste, duplicate suppression & follow-up threading:**
   - Switch to **Paste Email** and submit an unseen email (e.g., `customer@demo.in`, subject `"Refund for ORD-99900"`, body `"Charged twice for ORD-99900."`). Show ticket creation + extracted `ORD-99900`.
   - Submit the exact same email again → show **Duplicate email detected; existing record preserved** (follow-up count unchanged).
   - Submit a follow-up from the same customer (`"Re: Refund for ORD-99900"`, `"Still waiting on my refund."`) → show **Follow-up attached to existing ticket** (`followup_count` increments).
   - Submit the same subject from a **different** customer (`other@demo.in`) → show a separate ticket is created (never merged cross-customer).
5. **Action Board & SLA Priority (`/board`):** Show tickets sorted by SLA risk (`Overdue` in rose, `Approaching Deadline` in amber, `On Track` in teal, `Resolved` stopped). Move a card between columns using the status selector or drag-and-drop.
6. **Ticket Details & Safe Reply Draft (`/tickets/:id`):** Open a ticket, inspect chronological emails, extracted IDs, reasoning tags, and `Asia/Kolkata` SLA deadline. Click **Generate Draft** (grounded without fabricating order status or promising refunds), edit it, click **Save Draft**, then click **Resolve Ticket** to stop the active SLA countdown.
7. **Analytics & Settings (`/analytics`, `/settings`):** Show updated counts and Recharts visuals on **Analytics** and **Overview**, then show live SLA/threading rules on **Settings**.
