"""Smoke tests for the MailPilot backend health endpoint."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_endpoint_returns_ok() -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "MailPilot API"
    assert payload["timezone"] == "Asia/Kolkata"
    assert "timestamp" in payload
