"""Tests for authentication, password hashing, onboarding, org isolation, and RBAC (MP2-02)."""

from pathlib import Path
import sqlite3

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import sessionmaker

from app.database import create_db_engine, get_db, init_db
from app.main import app
from app.services.auth import hash_password, verify_password
from tests.auth_helper import authenticate_client


@pytest.fixture()
def client(tmp_path: Path):
    db_path = tmp_path / "test_auth.db"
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
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    engine.dispose()


def test_password_hashing_and_verification() -> None:
    hashed = hash_password("Secret#2026")
    assert hashed.startswith("scrypt$")
    assert verify_password("Secret#2026", hashed) is True
    assert verify_password("wrong", hashed) is False


def test_unauthenticated_requests_rejected_and_logout_revokes_token(client: TestClient) -> None:
    assert client.get("/api/tickets").status_code == 401
    assert client.get("/api/auth/me").status_code == 401

    bad_login = client.post(
        "/api/auth/login",
        json={"email": "admin@mailpilot.demo", "password": "wrong-password"},
    )
    assert bad_login.status_code == 401

    login_data = authenticate_client(client, "admin@mailpilot.demo", "Admin@123")
    assert login_data["user"]["role"] == "administrator"
    assert client.get("/api/auth/me").status_code == 200

    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/auth/me").status_code == 401


def test_rbac_enforcement_across_roles(client: TestClient) -> None:
    # Support Agent cannot change settings, reset demo, view team, or switch orgs
    authenticate_client(client, "agent@mailpilot.demo", "Agent@123")
    assert client.get("/api/tickets").status_code == 200
    assert client.get("/api/users").status_code == 403
    assert client.put("/api/settings", json={"items": []}).status_code == 403
    assert client.post("/api/emails/reset-demo", json={"confirm": True}).status_code == 403
    assert client.post("/api/organizations/switch", json={"organization_id": 1}).status_code == 403

    # Manager can view team users, still blocked from Admin-only settings/reset
    authenticate_client(client, "manager@mailpilot.demo", "Manager@123")
    users_res = client.get("/api/users")
    assert users_res.status_code == 200
    assert len(users_res.json()) == 3
    assert client.put("/api/settings", json={"items": []}).status_code == 403
    assert client.post("/api/emails/reset-demo", json={"confirm": True}).status_code == 403

    # Administrator succeeds on admin actions
    authenticate_client(client, "admin@mailpilot.demo", "Admin@123")
    assert client.post("/api/emails/reset-demo", json={"confirm": True}).status_code == 200


def test_organization_onboarding_and_workspace_isolation(client: TestClient) -> None:
    onboard = client.post(
        "/api/auth/onboard",
        json={
            "organization_name": "CarePlus Hospital",
            "industry": "healthcare",
            "org_type": "Hospital Support",
            "timezone": "Asia/Kolkata",
            "size": "50-200",
            "full_name": "Dr. Meera Iyer",
            "email": "meera@careplus.org",
            "password": "CarePlus#123",
        },
    )
    assert onboard.status_code == 201
    token = onboard.json()["access_token"]
    org_id = onboard.json()["organization"]["id"]
    assert onboard.json()["organization"]["industry"] == "healthcare"

    # Duplicate email onboarding returns 409
    dup = client.post(
        "/api/auth/onboard",
        json={
            "organization_name": "Another Org",
            "industry": "it",
            "full_name": "Dup",
            "email": "meera@careplus.org",
            "password": "Password123",
        },
    )
    assert dup.status_code == 409

    # Ingest ticket inside CarePlus Hospital
    client.headers.update({"Authorization": f"Bearer {token}"})
    r = client.post(
        "/api/emails/ingest",
        json={
            "sender_email": "patient@example.com",
            "subject": "Appointment question",
            "body": "Need help rescheduling my appointment.",
        },
    )
    assert r.status_code == 201
    assert len(client.get("/api/tickets").json()) == 1

    # Switch to Demo Org (id=1) -> CarePlus ticket is isolated away
    sw = client.post("/api/organizations/switch", json={"organization_id": 1})
    assert sw.status_code == 200
    assert sw.json()["id"] == 1
    assert len(client.get("/api/tickets").json()) == 0

    # Switch back -> ticket is visible again
    client.post("/api/organizations/switch", json={"organization_id": org_id})
    assert len(client.get("/api/tickets").json()) == 1


def test_migrates_legacy_sqlite_tables_safely(tmp_path: Path) -> None:
    db_path = tmp_path / "legacy_v1.db"
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        CREATE TABLE tickets (
            id INTEGER PRIMARY KEY,
            ticket_number VARCHAR(32) UNIQUE NOT NULL,
            customer_email VARCHAR(255) NOT NULL,
            customer_name VARCHAR(255),
            subject VARCHAR(500) NOT NULL,
            normalized_subject VARCHAR(500) NOT NULL,
            category VARCHAR(64) NOT NULL,
            urgency VARCHAR(32) NOT NULL,
            sentiment VARCHAR(32) NOT NULL,
            summary TEXT,
            requested_action TEXT,
            order_id VARCHAR(100),
            account_id VARCHAR(100),
            phone VARCHAR(50),
            status VARCHAR(32) NOT NULL DEFAULT 'new',
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL,
            sla_deadline DATETIME,
            resolved_at DATETIME,
            followup_count INTEGER NOT NULL DEFAULT 0,
            reply_draft TEXT,
            internal_notes TEXT
        )
        """
    )
    conn.execute(
        """
        INSERT INTO tickets (
            ticket_number, customer_email, subject, normalized_subject,
            category, urgency, sentiment, status, created_at, updated_at
        ) VALUES (
            'MP-1001', 'legacy@example.com', 'Old bug', 'old bug',
            'bug_report', 'medium', 'negative', 'new', '2026-12-12 00:00:00', '2026-12-12 00:00:00'
        )
        """
    )
    conn.commit()
    conn.close()

    engine = create_db_engine(f"sqlite:///{db_path.as_posix()}")
    init_db(engine)
    engine.dispose()

    conn2 = sqlite3.connect(db_path)
    cols = {row[1] for row in conn2.execute("PRAGMA table_info(tickets)").fetchall()}
    org_id = conn2.execute("SELECT organization_id FROM tickets WHERE ticket_number='MP-1001'").fetchone()[0]
    conn2.close()
    assert "organization_id" in cols
    assert "assigned_to_id" in cols
    assert org_id == 1
