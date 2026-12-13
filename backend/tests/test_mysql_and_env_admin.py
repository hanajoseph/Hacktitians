"""Tests for MySQL engine support, personal_user role separation, and .env Admin Console access."""

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.database import _enable_sqlite_foreign_keys, create_db_engine, get_db, init_db
from app.main import app


def test_mysql_engine_dialect_and_connect_hook_safety() -> None:
    mysql_engine = create_db_engine(
        "mysql+pymysql://root:example@127.0.0.1:3306/mailpilot"
    )
    try:
        assert mysql_engine.dialect.name == "mysql"
        assert mysql_engine.dialect.driver == "pymysql"
    finally:
        mysql_engine.dispose()

    # Non-sqlite DBAPI connection must skip PRAGMA foreign_keys=ON cleanly
    executed = []

    class DummyCursor:
        def execute(self, sql: str) -> None:
            executed.append(sql)

        def close(self) -> None:
            pass

    class DummyMySQLConn:
        __module__ = "pymysql.connections"

        def cursor(self) -> DummyCursor:
            return DummyCursor()

    _enable_sqlite_foreign_keys(DummyMySQLConn(), None)
    assert executed == []


def test_personal_user_role_vs_env_admin_console_and_isolation(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("ADMIN_EMAIL", "super.admin@mailpilot.local")
    monkeypatch.setenv("ADMIN_PASSWORD", "OwnerAdmin#2026")
    monkeypatch.setenv("ADMIN_FULL_NAME", "Owner Admin")

    db_path = tmp_path / "test_env_admin.db"
    engine = create_db_engine(f"sqlite:///{db_path.as_posix()}")
    init_db(engine)
    TestingSessionLocal = sessionmaker(
        autocommit=False, autoflush=False, bind=engine, future=True
    )

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            # 1. Self-registered personal account gets 'personal_user', NOT 'administrator'
            reg = client.post(
                "/api/auth/register",
                json={
                    "full_name": "Hana Local",
                    "email": "hana.personal@example.com",
                    "password": "Password@123",
                    "confirm_password": "Password@123",
                    "industry": "personal",
                },
            )
            assert reg.status_code == 201
            reg_body = reg.json()
            assert reg_body["user"]["role"] == "personal_user"
            personal_headers = {"Authorization": f"Bearer {reg_body['access_token']}"}

            # Personal user can manage their OWN personal settings & ingest emails
            assert (
                client.post(
                    "/api/settings/apply-industry",
                    headers=personal_headers,
                    json={"industry": "ecommerce", "apply_sla_defaults": True},
                ).status_code
                == 200
            )
            ingest = client.post(
                "/api/emails/ingest",
                headers=personal_headers,
                json={
                    "sender_email": "customer@shop.com",
                    "subject": "Order ORD-404 status",
                    "body": "Need update on ORD-404.",
                },
            )
            assert ingest.status_code == 201

            # Personal user CANNOT access platform-wide Admin overview or team directory
            assert client.get("/api/admin/overview", headers=personal_headers).status_code == 403
            assert client.get("/api/users", headers=personal_headers).status_code == 403

            # 2. .env Admin logs in from the same /api/auth/login route
            admin_login = client.post(
                "/api/auth/login",
                json={
                    "email": "super.admin@mailpilot.local",
                    "password": "OwnerAdmin#2026",
                },
            )
            assert admin_login.status_code == 200
            admin_body = admin_login.json()
            assert admin_body["user"]["role"] == "administrator"
            assert admin_body["user"]["full_name"] == "Owner Admin"
            admin_headers = {"Authorization": f"Bearer {admin_body['access_token']}"}

            # 3. Admin accesses /api/admin/overview and sees all users, workspaces & stats
            ov_res = client.get("/api/admin/overview", headers=admin_headers)
            assert ov_res.status_code == 200
            ov = ov_res.json()
            assert ov["database_dialect"] == "sqlite"
            emails_listed = {u["email"]: u for u in ov["users"]}
            assert "hana.personal@example.com" in emails_listed
            assert emails_listed["hana.personal@example.com"]["role"] == "personal_user"
            assert emails_listed["hana.personal@example.com"]["email_count"] == 1
            assert emails_listed["hana.personal@example.com"]["ticket_count"] == 1
            assert "password_hash" not in str(ov)
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
