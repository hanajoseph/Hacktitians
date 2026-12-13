"""FastAPI entry point for the MailPilot backend."""

from contextlib import asynccontextmanager
from datetime import datetime
import os
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import get_db, init_db
from app.routes.admin import router as admin_router
from app.routes.analytics import router as analytics_router
from app.routes.auth import router as auth_router
from app.routes.emails import router as emails_router
from app.routes.feedback import router as feedback_router
from app.routes.gmail import router as gmail_router
from app.routes.incidents import router as incidents_router
from app.routes.organizations import router as organizations_router
from app.routes.settings import router as settings_router
from app.routes.sla import router as sla_router
from app.routes.tickets import router as tickets_router

IST = ZoneInfo("Asia/Kolkata")


def get_cors_origins() -> list[str]:
    """Read allowed CORS origins from environment or use local Vite defaults."""
    raw = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize tables and default policy/user rows on live server startup (skipped under pytest overrides)."""
    if os.getenv("PYTEST_CURRENT_TEST") is None and not _app.dependency_overrides:
        init_db()
    yield


app = FastAPI(
    title="MailPilot API",
    description="Smart Email Triage & Action Board backend API",
    version="0.2.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(organizations_router)
app.include_router(emails_router)
app.include_router(gmail_router)
app.include_router(tickets_router)
app.include_router(settings_router)
app.include_router(sla_router)
app.include_router(incidents_router)
app.include_router(feedback_router)
app.include_router(admin_router)
app.include_router(analytics_router)


@app.get("/api/health", tags=["Health"])
def health_check(db: Session = Depends(get_db)) -> dict[str, str]:
    """Return service health, database connectivity, and current Asia/Kolkata timestamp."""
    db.execute(text("SELECT 1"))
    return {
        "status": "ok",
        "service": "MailPilot API",
        "version": "0.2.0",
        "database": "ok",
        "timezone": "Asia/Kolkata",
        "timestamp": datetime.now(IST).isoformat(),
    }
