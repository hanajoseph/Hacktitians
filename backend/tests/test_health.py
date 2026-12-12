"""Smoke tests for the MailPilot backend health endpoint."""

from fastapi.testclient import TestClient

from app.main import app


def test_health_endpoint_returns_ok() -> None:
    with TestClient(app) as client:
        response = client.get("/api/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "MailPilot API"
    assert payload["database"] == "ok"
    assert payload["timezone"] == "Asia/Kolkata"
    assert "timestamp" in payload
