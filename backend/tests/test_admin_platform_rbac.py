"""Acceptance Tests 1-6: Separate Regular User vs Platform Admin Dashboards, Feedback, Analytics & RBAC."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import sessionmaker

from app.database import create_db_engine, get_db, init_db
from app.main import app


@pytest.fixture()
def platform_env(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("ADMIN_EMAIL", "root.admin@mailpilot.local")
    monkeypatch.setenv("ADMIN_PASSWORD", "PlatformAdmin#2026")
    monkeypatch.setenv("ADMIN_FULL_NAME", "Platform Administrator")

    db_path = tmp_path / "test_admin_platform.db"
    engine = create_db_engine(f"sqlite:///{db_path.as_posix()}")
    init_db(engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
    engine.dispose()


def test_1_to_6_separate_admin_platform_feedback_rbac_and_logout(platform_env: TestClient) -> None:
    client = platform_env

    # Test 3 (unauthenticated): Admin endpoints require auth (401)
    assert client.get("/api/admin/dashboard").status_code == 401
    assert client.get("/api/admin/users").status_code == 401
    assert client.get("/api/admin/feedback").status_code == 401

    # Register two regular users on the shared signup/login flow
    u1_reg = client.post(
        "/api/auth/register",
        json={
            "full_name": "Priya Menon",
            "email": "priya.user@example.com",
            "password": "UserPass@123",
            "confirm_password": "UserPass@123",
            "industry": "ecommerce",
        },
    )
    assert u1_reg.status_code == 201
    u1_id = u1_reg.json()["user"]["id"]
    u1_headers = {"Authorization": f"Bearer {u1_reg.json()['access_token']}"}

    u2_reg = client.post(
        "/api/auth/register",
        json={
            "full_name": "Arjun Verma",
            "email": "arjun.user@example.com",
            "password": "UserPass@456",
            "confirm_password": "UserPass@456",
            "industry": "healthcare",
        },
    )
    assert u2_reg.status_code == 201
    u2_id = u2_reg.json()["user"]["id"]
    u2_headers = {"Authorization": f"Bearer {u2_reg.json()['access_token']}"}

    # Test 1: Regular user login returns personal_user & personal dashboard metrics
    u1_login = client.post(
        "/api/auth/login",
        json={"email": "priya.user@example.com", "password": "UserPass@123"},
    )
    assert u1_login.status_code == 200
    assert u1_login.json()["user"]["role"] == "personal_user"
    u1_headers = {"Authorization": f"Bearer {u1_login.json()['access_token']}"}

    # Create real email & support ticket + feedback for Priya
    ing1 = client.post(
        "/api/emails/ingest",
        headers=u1_headers,
        json={
            "sender_email": "buyer@shop.com",
            "subject": "Order ORD-111 broken item",
            "body": "My order ORD-111 arrived damaged. Requesting refund.",
        },
    )
    assert ing1.status_code == 201
    assert client.get("/api/analytics/overview", headers=u1_headers).json()["total_emails"] == 1

    # Test 5 (submit): Users submit real feedback (no fake reviews)
    fb1 = client.post(
        "/api/feedback",
        headers=u1_headers,
        json={
            "rating": 5,
            "category": "AI Classification",
            "title": "Accurate auto triage",
            "message": "Detected my refund inquiry and order ID immediately.",
            "suggestions": "Keep adding more healthcare presets.",
        },
    )
    assert fb1.status_code == 201
    fb1_id = fb1.json()["id"]

    fb2 = client.post(
        "/api/feedback",
        headers=u2_headers,
        json={
            "rating": 3,
            "category": "Feature Request",
            "title": "Need dark chart labels",
            "message": "Charts look great; slightly larger labels would help.",
        },
    )
    assert fb2.status_code == 201

    # Test 3 (RBAC + privilege escalation prevention): Regular user denied on ALL /api/admin/*
    for admin_path in (
        "/api/admin/dashboard",
        "/api/admin/users",
        f"/api/admin/users/{u2_id}",
        "/api/admin/feedback",
        "/api/admin/analytics",
        "/api/admin/system",
    ):
        assert client.get(admin_path, headers=u1_headers).status_code == 403
    assert (
        client.patch(
            f"/api/admin/users/{u2_id}/status",
            headers=u1_headers,
            json={"is_active": False},
        ).status_code
        == 403
    )
    # Attempt to escalate own role via profile preferences update has no effect
    client.patch(
        "/api/auth/preferences",
        headers=u1_headers,
        json={"full_name": "Priya Menon", "role": "administrator"},
    )
    assert client.get("/api/auth/me", headers=u1_headers).json()["user"]["role"] == "personal_user"

    # Test 2: Platform Admin logs in on the SAME /api/auth/login endpoint
    admin_login = client.post(
        "/api/auth/login",
        json={"email": "root.admin@mailpilot.local", "password": "PlatformAdmin#2026"},
    )
    assert admin_login.status_code == 200
    assert admin_login.json()["user"]["role"] == "administrator"
    admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

    # Test 4: Verify exact database-backed Platform Statistics
    dash = client.get("/api/admin/dashboard", headers=admin_headers).json()
    st = dash["stats"]
    # 3 seeded demo users + 1 .env admin + 2 registered test users = 6
    assert st["total_users"] == 6
    assert st["active_users"] == 6
    assert st["inactive_users"] == 0
    assert st["total_emails_processed"] == 1
    assert st["total_tickets_created"] == 1
    assert st["total_ai_classifications"] == 1
    assert st["total_feedback"] == 2
    assert st["average_platform_rating"] == 4.0
    assert dash["system_health"]["database"]["status"] == "ok"

    # Admin Analytics & System Health
    an = client.get("/api/admin/analytics", headers=admin_headers, params={"range": "30d"}).json()
    assert an["totals"]["emails"] == 1
    assert an["totals"]["feedback_count"] == 2
    sys_h = client.get("/api/admin/system", headers=admin_headers).json()
    assert sys_h["database"]["status"] == "ok"
    assert any(l["activity_type"] == "feedback_submitted" for l in sys_h["recent_activities"])

    # Admin User Management: view profile & deactivate Arjun (revokes Arjun's active session)
    u2_detail = client.get(f"/api/admin/users/{u2_id}", headers=admin_headers)
    assert u2_detail.status_code == 200
    assert "password_hash" not in str(u2_detail.json())

    deact = client.patch(
        f"/api/admin/users/{u2_id}/status",
        headers=admin_headers,
        json={"is_active": False, "reason": "Test deactivation"},
    )
    assert deact.status_code == 200
    assert deact.json()["is_active"] is False

    # Deactivated account session is rejected immediately and login fails with 403
    assert client.get("/api/auth/me", headers=u2_headers).status_code == 401
    assert (
        client.post(
            "/api/auth/login",
            json={"email": "arjun.user@example.com", "password": "UserPass@456"},
        ).status_code
        == 403
    )

    dash_after = client.get("/api/admin/dashboard", headers=admin_headers).json()
    assert dash_after["stats"]["active_users"] == 5
    assert dash_after["stats"]["inactive_users"] == 1

    # Test 5 (admin review): Update feedback status + note and verify persistence
    fb_res = client.get("/api/admin/feedback", headers=admin_headers).json()
    assert fb_res["summary"]["total_reviews"] == 2
    assert fb_res["summary"]["five_star"] == 1
    assert fb_res["summary"]["three_star"] == 1

    upd_fb = client.patch(
        f"/api/admin/feedback/{fb1_id}",
        headers=admin_headers,
        json={"status": "resolved", "admin_note": "Added extra healthcare docs."},
    )
    assert upd_fb.status_code == 200
    assert upd_fb.json()["status"] == "resolved"
    assert client.get("/api/feedback/mine", headers=u1_headers).json()[0]["admin_note"] == "Added extra healthcare docs."

    # Test 6: Regular User and Admin logout both invalidate their server sessions cleanly
    assert client.post("/api/auth/logout", headers=u1_headers).status_code == 200
    assert client.get("/api/auth/me", headers=u1_headers).status_code == 401

    assert client.post("/api/auth/logout", headers=admin_headers).status_code == 200
    assert client.get("/api/admin/dashboard", headers=admin_headers).status_code == 401
