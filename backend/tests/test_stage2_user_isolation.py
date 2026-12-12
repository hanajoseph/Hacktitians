"""Stage 2 tests: single-user registration, preferences, schema, and strict user data isolation."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import inspect
from sqlalchemy.orm import sessionmaker

from app.database import create_db_engine, get_db, init_db
from app.main import app


@pytest.fixture()
def client(tmp_path: Path):
    db_path = tmp_path / "test_stage2.db"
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
        yield test_client, engine
    app.dependency_overrides.clear()
    engine.dispose()


def test_stage2_tables_and_columns_initialized(client) -> None:
    _, engine = client
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    assert {"organizations", "users", "user_sessions", "gmail_connections", "incidents", "tickets", "emails", "settings", "activities", "audit_logs"}.issubset(tables)

    email_cols = {c["name"] for c in inspector.get_columns("emails")}
    assert {"user_id", "gmail_message_id", "gmail_thread_id", "email_category", "flags", "needs_review", "is_read", "is_opened"}.issubset(email_cols)

    ticket_cols = {c["name"] for c in inspector.get_columns("tickets")}
    assert {"user_id", "incident_id", "urgency_score", "manual_priority_override", "is_escalated"}.issubset(ticket_cols)


def test_single_user_registration_preferences_and_strict_isolation(client) -> None:
    test_client, _ = client

    # 1. Register User A (Healthcare)
    reg_a = test_client.post(
        "/api/auth/register",
        json={
            "full_name": "Alice Care",
            "email": "alice@clinic.example",
            "password": "Password@123",
            "industry": "healthcare",
            "timezone": "Asia/Kolkata",
        },
    )
    assert reg_a.status_code == 201
    data_a = reg_a.json()
    assert data_a["user"]["industry"] == "healthcare"
    assert data_a["organization"]["is_personal"] is True
    assert data_a["organization"]["owner_user_id"] == data_a["user"]["id"]
    headers_a = {"Authorization": f"Bearer {data_a['access_token']}"}

    # Duplicate email returns 409
    dup_a = test_client.post(
        "/api/auth/register",
        json={
            "full_name": "Alice Clone",
            "email": "alice@clinic.example",
            "password": "Password@123",
            "industry": "personal",
        },
    )
    assert dup_a.status_code == 409

    # 2. Register User B (Personal)
    reg_b = test_client.post(
        "/api/auth/register",
        json={
            "full_name": "Bob Personal",
            "email": "bob@mail.example",
            "password": "Password@456",
            "industry": "personal",
        },
    )
    assert reg_b.status_code == 201
    data_b = reg_b.json()
    headers_b = {"Authorization": f"Bearer {data_b['access_token']}"}

    # 3. User A ingests an email & creates a ticket
    ingest_a = test_client.post(
        "/api/emails/ingest",
        headers=headers_a,
        json={
            "sender_name": "Patient One",
            "sender_email": "patient1@example.com",
            "subject": "Patient portal login error",
            "body": "Cannot access my appointment results on portal for ACC-77123.",
        },
    )
    assert ingest_a.status_code == 201
    email_id_a = ingest_a.json()["email"]["id"]
    ticket_id_a = ingest_a.json()["ticket"]["id"]
    assert ingest_a.json()["email"]["user_id"] == data_a["user"]["id"]
    assert ingest_a.json()["ticket"]["user_id"] == data_a["user"]["id"]

    # 4. User B sees zero emails, zero tickets, and cannot access User A's records or private org
    assert test_client.get("/api/emails", headers=headers_b).json() == []
    assert test_client.get("/api/tickets", headers=headers_b).json() == []
    assert test_client.get(f"/api/emails/{email_id_a}", headers=headers_b).status_code == 404
    assert test_client.get(f"/api/tickets/{ticket_id_a}", headers=headers_b).status_code == 404
    assert test_client.patch(
        f"/api/tickets/{ticket_id_a}", headers=headers_b, json={"urgency": "low"}
    ).status_code == 404

    orgs_b = test_client.get("/api/organizations", headers=headers_b).json()
    assert [o["id"] for o in orgs_b] == [data_b["organization"]["id"]]

    switch_res = test_client.post(
        "/api/organizations/switch",
        headers=headers_b,
        json={"organization_id": data_a["organization"]["id"]},
    )
    assert switch_res.status_code == 403

    # 5. User A updates preferences and industry; persisted across /preferences GET
    pref_patch = test_client.patch(
        "/api/auth/preferences",
        headers=headers_a,
        json={
            "industry": "corporate",
            "auto_create_tickets": False,
            "needs_review_threshold": 72.5,
        },
    )
    assert pref_patch.status_code == 200
    assert pref_patch.json()["user"]["industry"] == "corporate"
    assert pref_patch.json()["organization"]["industry"] == "corporate"
    assert pref_patch.json()["preferences"]["auto_create_tickets"] is False
    assert pref_patch.json()["preferences"]["needs_review_threshold"] == 72.5

    pref_get = test_client.get("/api/auth/preferences", headers=headers_a)
    assert pref_get.status_code == 200
    assert pref_get.json()["industry"] == "corporate"
    assert pref_get.json()["preferences"]["needs_review_threshold"] == 72.5

    # 6. Analytics & Settings isolation between User A and User B
    ov_a = test_client.get("/api/analytics/overview", headers=headers_a).json()
    ov_b = test_client.get("/api/analytics/overview", headers=headers_b).json()
    assert ov_a["total_emails"] == 1
    assert ov_a["total_tickets"] == 1
    assert ov_b["total_emails"] == 0
    assert ov_b["total_tickets"] == 0

    settings_a = test_client.get("/api/settings", headers=headers_a).json()
    refund_row = next(r for r in settings_a if r["category"] == "refund_request")
    upd_a = test_client.put(
        "/api/settings",
        headers=headers_a,
        json={
            "items": [{
                "category": "refund_request",
                "sla_hours": 12,
                "warning_minutes": refund_row["warning_minutes"],
                "thread_similarity_threshold": refund_row["thread_similarity_threshold"],
                "auto_escalate": refund_row["auto_escalate"],
            }]
        },
    )
    assert upd_a.status_code == 200
    settings_b = test_client.get("/api/settings", headers=headers_b).json()
    refund_b = next(r for r in settings_b if r["category"] == "refund_request")
    assert refund_b["sla_hours"] == 24

    # 7. Personal and Other industry profiles resolve directly without falling back to ecommerce
    prof_b = test_client.get("/api/settings/profiles", headers=headers_b)
    assert prof_b.status_code == 200
    assert prof_b.json()["active_industry"] == "personal"

    patch_org_b = test_client.patch(
        "/api/organizations/current",
        headers=headers_b,
        json={"industry": "other"},
    )
    assert patch_org_b.status_code == 200
    assert test_client.get("/api/auth/preferences", headers=headers_b).json()["industry"] == "other"
    assert test_client.get("/api/settings/profiles", headers=headers_b).json()["active_industry"] == "other"
