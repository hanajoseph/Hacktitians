"""Shared authentication helper for MailPilot backend tests."""

from fastapi.testclient import TestClient


def authenticate_client(
    client: TestClient,
    email: str = "admin@mailpilot.demo",
    password: str = "Admin@123",
) -> dict:
    """Sign in via /api/auth/login and attach Bearer token to client headers."""
    res = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    )
    assert res.status_code == 200, f"Login failed: {res.text}"
    data = res.json()
    client.headers.update({"Authorization": f"Bearer {data['access_token']}"})
    return data
