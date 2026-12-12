"""FastAPI entry point for the MailPilot backend (TASK-01 foundation)."""

from datetime import datetime
import os
from zoneinfo import ZoneInfo

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

IST = ZoneInfo("Asia/Kolkata")


def get_cors_origins() -> list[str]:
    """Read allowed CORS origins from environment or use local Vite defaults."""
    raw = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


app = FastAPI(
    title="MailPilot API",
    description="Smart Email Triage & Action Board backend API",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health", tags=["Health"])
def health_check() -> dict[str, str]:
    """Return service health status and current Asia/Kolkata timestamp."""
    return {
        "status": "ok",
        "service": "MailPilot API",
        "version": "0.1.0",
        "timezone": "Asia/Kolkata",
        "timestamp": datetime.now(IST).isoformat(),
    }
