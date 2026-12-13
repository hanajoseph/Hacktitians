"""Phase 9 Acceptance Tests A-E: Registration, Login, Logout, Restart Persistence & User Isolation."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import sessionmaker

from app.database import create_db_engine, get_db, init_db
from app.main import app
from app.models import GmailConnection, User, UserSession
from app.services.gmail_crypto import encrypt_secret


def _make_client_for_db(db_url: str):
    engine = create_db_engine(db_url)
    init_db(engine)
    SessionLocalFactory = sessionmaker(
        autocommit=False, autoflush=False, bind=engine, future=True
    )

    def override_get_db():
        db = SessionLocalFactory()
        try:
            yield db
        finally:
            db.close()

    return engine, SessionLocalFactory, override_get_db


@pytest.fixture()
def phase9_env(tmp_path: Path):
    db_path = tmp_path / "phase9_persist.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    engine, SessionLocalFactory, override_fn = _make_client_for_db(db_url)
    app.dependency_overrides[get_db] = override_fn
    with TestClient(app) as client:
        yield client, SessionLocalFactory, db_url
    app.dependency_overrides.clear()
    engine.dispose()


def test_a_new_user_registration_db_hash_and_duplicate_rejection(phase9_env) -> None:
    client, SessionLocalFactory, _ = phase9_env

    # Mismatched confirm_password must reject
    bad_reg = client.post(
        "/api/auth/register",
        json={
            "full_name": "Ananya Nair",
            "email": "ananya@example.com",
            "password": "Password@123",
            "confirm_password": "DifferentPassword",
            "industry": "healthcare",
        },
    )
    assert bad_reg.status_code == 422

    # Valid registration persists hashed password in SQLite
    good_reg = client.post(
        "/api/auth/register",
        json={
            "full_name": "Ananya Nair",
            "email": "ananya@example.com",
            "password": "Password@123",
            "confirm_password": "Password@123",
            "industry": "healthcare",
        },
    )
    assert good_reg.status_code == 201
    user_id = good_reg.json()["user"]["id"]

    with SessionLocalFactory() as db:
        row = db.query(User).filter(User.id == user_id).first()
        assert row is not None
        assert row.email == "ananya@example.com"
        assert row.industry == "healthcare"
        assert row.password_hash.startswith("scrypt$")
        assert "Password@123" not in row.password_hash

    # Duplicate email registration must reject cleanly
    dup = client.post(
        "/api/auth/register",
        json={
            "full_name": "Duplicate Ananya",
            "email": "ANANYA@example.com",
            "password": "Password@456",
            "confirm_password": "Password@456",
            "industry": "ecommerce",
        },
    )
    assert dup.status_code == 409


def test_b_login_protected_routes_wrong_password_and_change_password(phase9_env) -> None:
    client, _, _ = phase9_env
    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": "Rohan Kapoor",
            "email": "rohan@example.com",
            "password": "Secret@123",
            "confirm_password": "Secret@123",
            "industry": "ecommerce",
        },
    )
    assert reg.status_code == 201

    # Unauthenticated protected requests rejected
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/analytics/overview").status_code == 401

    # Wrong password rejected
    bad_login = client.post(
        "/api/auth/login",
        json={"email": "rohan@example.com", "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401

    # Valid login authenticates and opens protected routes
    ok_login = client.post(
        "/api/auth/login",
        json={"email": "rohan@example.com", "password": "Secret@123"},
    )
    assert ok_login.status_code == 200
    headers = {"Authorization": f"Bearer {ok_login.json()['access_token']}"}
    assert client.get("/api/auth/me", headers=headers).status_code == 200
    assert client.get("/api/analytics/overview", headers=headers).status_code == 200

    # Wrong current password on change-password fails with 400 without dropping session
    bad_pw = client.post(
        "/api/auth/change-password",
        headers=headers,
        json={
            "current_password": "WrongCurrent",
            "new_password": "NewSecret@456",
            "confirm_new_password": "NewSecret@456",
        },
    )
    assert bad_pw.status_code == 400
    assert client.get("/api/auth/me", headers=headers).status_code == 200

    # Valid password change succeeds and authenticates new password only
    good_pw = client.post(
        "/api/auth/change-password",
        headers=headers,
        json={
            "current_password": "Secret@123",
            "new_password": "NewSecret@456",
            "confirm_new_password": "NewSecret@456",
        },
    )
    assert good_pw.status_code == 200
    assert (
        client.post(
            "/api/auth/login",
            json={"email": "rohan@example.com", "password": "Secret@123"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/auth/login",
            json={"email": "rohan@example.com", "password": "NewSecret@456"},
        ).status_code
        == 200
    )


def test_c_logout_invalidates_server_session(phase9_env) -> None:
    client, SessionLocalFactory, _ = phase9_env
    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": "Session Tester",
            "email": "session@example.com",
            "password": "Password@123",
            "confirm_password": "Password@123",
            "industry": "corporate",
        },
    )
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/analytics/overview", headers=headers).status_code == 200

    out = client.post("/api/auth/logout", headers=headers)
    assert out.status_code == 200
    assert out.json()["status"] == "signed_out"

    with SessionLocalFactory() as db:
        assert db.query(UserSession).count() == 0

    # Invalidated token must fail on protected routes
    assert client.get("/api/auth/me", headers=headers).status_code == 401
    assert client.get("/api/analytics/overview", headers=headers).status_code == 401


def test_d_persistent_data_survives_backend_restart(tmp_path: Path) -> None:
    db_path = tmp_path / "restart_persist.db"
    db_url = f"sqlite:///{db_path.as_posix()}"

    # Session 1: register, ingest email, mutate ticket priority/status & profile
    e1, _, ov1 = _make_client_for_db(db_url)
    app.dependency_overrides[get_db] = ov1
    with TestClient(app) as c1:
        reg = c1.post(
            "/api/auth/register",
            json={
                "full_name": "Persist User",
                "email": "persist@example.com",
                "password": "Password@123",
                "confirm_password": "Password@123",
                "industry": "ecommerce",
            },
        )
        assert reg.status_code == 201
        h1 = {"Authorization": f"Bearer {reg.json()['access_token']}"}
        ing = c1.post(
            "/api/emails/ingest",
            headers=h1,
            json={
                "sender_name": "Deepa",
                "sender_email": "deepa@buyer.com",
                "subject": "Order ORD-990 damaged screen",
                "body": "My order ORD-990 arrived with a cracked screen. Need replacement.",
            },
        )
        assert ing.status_code == 201
        tid = ing.json()["ticket"]["id"]
        upd = c1.patch(
            f"/api/tickets/{tid}",
            headers=h1,
            json={"urgency": "critical", "status": "ticket_created", "reason": "Escalated before restart"},
        )
        assert upd.status_code == 200
    app.dependency_overrides.clear()
    e1.dispose()

    # Session 2: fresh SQLAlchemy engine + init_db simulating full backend restart
    e2, _, ov2 = _make_client_for_db(db_url)
    app.dependency_overrides[get_db] = ov2
    try:
        with TestClient(app) as c2:
            login_res = c2.post(
                "/api/auth/login",
                json={"email": "persist@example.com", "password": "Password@123"},
            )
            assert login_res.status_code == 200
            h2 = {"Authorization": f"Bearer {login_res.json()['access_token']}"}
            tickets = c2.get("/api/tickets", headers=h2).json()
            assert len(tickets) == 1
            assert tickets[0]["urgency"] == "critical"
            assert tickets[0]["status"] == "ticket_created"
            detail = c2.get(f"/api/tickets/{tickets[0]['id']}", headers=h2).json()
            assert any(a["reason"] == "Escalated before restart" for a in detail["audit_logs"])
            ov = c2.get("/api/analytics/overview", headers=h2).json()
            assert ov["total_emails"] == 1
            assert ov["total_tickets"] == 1
    finally:
        app.dependency_overrides.clear()
        e2.dispose()


def test_e_strict_account_a_vs_account_b_user_isolation(phase9_env) -> None:
    client, SessionLocalFactory, _ = phase9_env

    # Account A registers & populates private data (email, ticket, audit log, settings, Gmail connection)
    reg_a = client.post(
        "/api/auth/register",
        json={
            "full_name": "Account A",
            "email": "account.a@example.com",
            "password": "Password@123",
            "confirm_password": "Password@123",
            "industry": "ecommerce",
        },
    ).json()
    h_a = {"Authorization": f"Bearer {reg_a['access_token']}"}
    user_a_id = reg_a["user"]["id"]
    org_a_id = reg_a["organization"]["id"]

    ing_a = client.post(
        "/api/emails/ingest",
        headers=h_a,
        json={
            "sender_email": "private.customer@client.com",
            "subject": "Private refund ORD-777",
            "body": "Confidential refund for ORD-777.",
        },
    ).json()
    email_a_id = ing_a["email"]["id"]
    ticket_a_id = ing_a["ticket"]["id"]
    client.patch(
        f"/api/tickets/{ticket_a_id}",
        headers=h_a,
        json={"urgency": "critical", "reason": "Account A private override"},
    )
    client.put(
        "/api/settings",
        headers=h_a,
        json={
            "items": [
                {
                    "category": "refund_request",
                    "sla_hours": 6,
                    "warning_minutes": 45,
                    "thread_similarity_threshold": 0.45,
                    "auto_escalate": True,
                }
            ]
        },
    )
    with SessionLocalFactory() as db:
        db.add(
            GmailConnection(
                user_id=user_a_id,
                organization_id=org_a_id,
                google_email="account.a.gmail@gmail.com",
                access_token_enc=encrypt_secret("secret-token-a"),
                status="connected",
            )
        )
        db.commit()

    # Account A logs out; Account B registers
    assert client.post("/api/auth/logout", headers=h_a).status_code == 200
    reg_b = client.post(
        "/api/auth/register",
        json={
            "full_name": "Account B",
            "email": "account.b@example.com",
            "password": "Password@123",
            "confirm_password": "Password@123",
            "industry": "healthcare",
        },
    ).json()
    h_b = {"Authorization": f"Bearer {reg_b['access_token']}"}

    # Account B sees zero records from Account A
    assert client.get("/api/emails", headers=h_b).json() == []
    assert client.get("/api/tickets", headers=h_b).json() == []
    assert client.get("/api/audit-logs", headers=h_b).json() == []
    assert client.get("/api/gmail/status", headers=h_b).json()["status"] == "disconnected"
    assert client.get("/api/analytics/overview", headers=h_b).json()["total_emails"] == 0

    # Account B cannot read or mutate Account A's email/ticket/workspace
    assert client.get(f"/api/emails/{email_a_id}", headers=h_b).status_code == 404
    assert client.get(f"/api/tickets/{ticket_a_id}", headers=h_b).status_code == 404
    assert (
        client.patch(
            f"/api/tickets/{ticket_a_id}",
            headers=h_b,
            json={"urgency": "low"},
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/organizations/switch",
            headers=h_b,
            json={"organization_id": org_a_id},
        ).status_code
        == 403
    )

    # Account B's settings remain independent from Account A's SLA edit
    b_settings = {s["category"]: s for s in client.get("/api/settings", headers=h_b).json()}
    assert b_settings["refund_request"]["sla_hours"] != 6
