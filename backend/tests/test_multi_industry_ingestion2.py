"""Tests for multi-industry profiles, custom config, per-org settings, and Ingestion 2.0 (MP2-03)."""

import io
from pathlib import Path
import sqlite3

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import sessionmaker

from app.database import create_db_engine, get_db, init_db
from app.main import app
from app.services.extractor import extract_email_info
from tests.auth_helper import authenticate_client


@pytest.fixture()
def client(tmp_path: Path):
    db_path = tmp_path / "test_mp2_03.db"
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
    with TestClient(app) as test_client:
        authenticate_client(test_client)
        yield test_client
    app.dependency_overrides.clear()
    engine.dispose()


def test_per_org_industry_settings_isolation_and_rbac(client: TestClient) -> None:
    # Default demo org uses ecommerce preset (4h critical bug)
    default_settings = {row["category"]: row for row in client.get("/api/settings").json()}
    assert default_settings["bug_report_critical"]["sla_hours"] == 4

    # Onboard a new healthcare workspace — gets 2h critical SLA without colliding with default org
    onboard_res = client.post(
        "/api/auth/onboard",
        json={
            "organization_name": "Sunrise Clinic Ops",
            "industry": "healthcare",
            "org_type": "Hospital Desk",
            "timezone": "Asia/Kolkata",
            "size": "51-200",
            "full_name": "Dr Admin",
            "email": "clinic-admin@sunrise.example",
            "password": "ClinicUser!123",
        },
    )
    assert onboard_res.status_code == 201
    clinic_token = onboard_res.json()["access_token"]
    clinic_headers = {"Authorization": f"Bearer {clinic_token}"}

    hc_settings = {
        row["category"]: row
        for row in client.get("/api/settings", headers=clinic_headers).json()
    }
    assert hc_settings["bug_report_critical"]["sla_hours"] == 2

    # Non-admin in default org cannot switch industry profile
    authenticate_client(client, "agent@mailpilot.demo", "Agent@123")
    forbidden = client.post(
        "/api/settings/apply-industry",
        json={"industry": "it", "apply_sla_defaults": True},
    )
    assert forbidden.status_code == 403

    # Default org settings remain untouched at 4h
    still_default = {row["category"]: row for row in client.get("/api/settings").json()}
    assert still_default["bug_report_critical"]["sla_hours"] == 4


def test_custom_config_affects_classification_priority_and_routing(client: TestClient) -> None:
    cfg_res = client.put(
        "/api/settings/custom-config",
        json={
            "custom_categories": [
                {
                    "label": "VIP Account Issue",
                    "baseline_category": "bug_report",
                    "keywords": ["enterprise outage", "platinum tier"],
                }
            ],
            "priority_keywords": {
                "critical": ["platinum tier", "sev-0"],
                "high": ["sla breach"],
            },
            "routing_rules": [
                {
                    "match_category": "bug_report",
                    "match_urgency": "critical",
                    "assign_queue": "Tier-3 Incident Response",
                }
            ],
        },
    )
    assert cfg_res.status_code == 200
    assert cfg_res.json()["custom_config"]["custom_categories"][0]["key"] == "vip_account_issue"

    ingest_res = client.post(
        "/api/emails/ingest",
        json={
            "sender_name": "Elena",
            "sender_email": "elena@vip.example",
            "subject": "Platinum tier issue on portal",
            "body": "Our platinum tier account needs help immediately.",
        },
    )
    assert ingest_res.status_code == 201
    data = ingest_res.json()
    assert data["ticket"]["category"] == "bug_report"
    assert data["ticket"]["urgency"] == "critical"
    assert "custom_priority:critical:platinum tier" in data["email"]["reasoning_tags"]["urgency"]

    ticket_detail = client.get(f"/api/tickets/{data['ticket']['id']}").json()
    activity_types = [a["activity_type"] for a in ticket_detail["activities"]]
    assert "routing_applied" in activity_types


def test_industry_extraction_without_fabrication() -> None:
    hc = extract_email_info(
        sender_name="Neha",
        sender_email="neha@example.com",
        subject="Appointment APT-4410 in Cardiology",
        body="Please reschedule APT-4410 for Cardiology next week.",
        category="general_inquiry",
        industry="healthcare",
    ).to_dict()
    assert hc["industry_fields"]["appointment_ref"] == "APT-4410"
    assert hc["industry_fields"]["department"] == "Cardiology"

    edu = extract_email_info(
        sender_name="Kabir",
        sender_email="kabir@campus.example",
        subject="Transcript for STU-2026-309",
        body="Student ID STU-2026-309, Course: Computer Science.",
        category="general_inquiry",
        industry="education",
    ).to_dict()
    assert edu["industry_fields"]["student_id"] == "STU-2026-309"
    assert "Computer Science" in edu["industry_fields"]["course"]

    missing = extract_email_info(
        sender_name=None,
        sender_email="x@example.com",
        subject="Quick question",
        body="What are your working hours?",
        category="general_inquiry",
        industry="it",
    ).to_dict()
    assert "industry_fields" not in missing


def test_ingestion_preview_mapping_and_industry_samples(client: TestClient) -> None:
    # Preview custom-header CSV with invalid row + intra-batch duplicate
    csv_text = (
        "from_email,email_subject,message\n"
        "alice@example.com,Order delay,Where is my package ORD-991?\n"
        "alice@example.com,Order delay,Where is my package ORD-991?\n"
        "not-an-email,Bad row,Missing valid sender address\n"
    )
    preview_res = client.post(
        "/api/emails/preview",
        files={"file": ("custom.csv", io.BytesIO(csv_text.encode("utf-8")), "text/csv")},
    )
    assert preview_res.status_code == 200
    preview = preview_res.json()
    assert preview["total_rows"] == 3
    assert preview["valid_count"] == 1
    assert preview["duplicate_count"] == 1
    assert preview["invalid_count"] == 1
    assert preview["resolved_mapping"]["sender_email"] == "from_email"
    # Confirm preview did NOT mutate database
    assert client.get("/api/emails").json() == []

    # Upload same file cleanly
    upload_res = client.post(
        "/api/emails/upload",
        files={"file": ("custom.csv", io.BytesIO(csv_text.encode("utf-8")), "text/csv")},
    )
    assert upload_res.status_code == 200
    batch = upload_res.json()
    assert batch["created_count"] == 1
    assert batch["duplicate_count"] == 1
    assert batch["failed_count"] == 1

    # Switch org to healthcare + load active_industry samples twice cleanly
    apply_res = client.post(
        "/api/settings/apply-industry",
        json={"industry": "healthcare", "apply_sla_defaults": True},
    )
    assert apply_res.status_code == 200
    first_hc = client.post("/api/emails/load-samples?dataset=active_industry").json()
    assert first_hc["total_rows"] == 8
    assert first_hc["created_count"] == 7
    assert first_hc["followup_count"] == 1

    second_hc = client.post("/api/emails/load-samples?dataset=active_industry").json()
    assert second_hc["created_count"] == 0
    assert second_hc["duplicate_count"] == 8


def test_migrates_legacy_settings_single_unique_index(tmp_path: Path) -> None:
    legacy_db = tmp_path / "legacy_settings.db"
    conn = sqlite3.connect(legacy_db)
    conn.execute(
        """
        CREATE TABLE settings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            organization_id INTEGER,
            category VARCHAR(64) NOT NULL UNIQUE,
            sla_hours INTEGER NOT NULL DEFAULT 24,
            warning_minutes INTEGER NOT NULL DEFAULT 120,
            thread_similarity_threshold FLOAT NOT NULL DEFAULT 0.45,
            auto_escalate BOOLEAN NOT NULL DEFAULT 1
        )
        """
    )
    conn.execute(
        "INSERT INTO settings (organization_id, category, sla_hours) VALUES (NULL, 'bug_report_critical', 6)"
    )
    conn.commit()
    conn.close()

    engine = create_db_engine(f"sqlite:///{legacy_db.as_posix()}")
    init_db(engine)
    SessionFactory = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)

    # Confirm second org can insert its own 'bug_report_critical' row while first keeps 6h
    with SessionFactory() as db:
        from app.database import seed_default_settings
        from app.models import Organization, Settings

        first = db.query(Settings).filter(Settings.category == "bug_report_critical").first()
        assert first is not None and first.sla_hours == 6
        org2 = Organization(name="Second Org", industry="it")
        db.add(org2)
        db.flush()
        seed_default_settings(db, organization_id=org2.id, industry="it")
        rows_crit = db.query(Settings).filter(Settings.category == "bug_report_critical").all()
        assert len(rows_crit) == 2
    engine.dispose()
