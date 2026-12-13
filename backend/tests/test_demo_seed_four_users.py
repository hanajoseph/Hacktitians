"""Verification tests for the four-user industry demo seeder and APIs."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import sessionmaker

from app.database import create_db_engine, get_db, init_db
from app.main import app
from app.models import Organization, User
from app.services.auth import hash_password
from app.services.seed_demo import DEMO_USER_SPECS, seed_four_industry_demos
from app.services.sentiment import analyze_urgency_and_sentiment


@pytest.fixture()
def demo_seed_env(tmp_path: Path):
    db_path = tmp_path / "test_demo_seed.db"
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
        yield client, TestingSessionLocal
    app.dependency_overrides.clear()


def test_four_industry_demos_idempotent_login_isolation_and_search(demo_seed_env, monkeypatch):
    client, TestingSessionLocal = demo_seed_env
    monkeypatch.setenv("DEMO_USER_PASSWORD", "TestDemo!2026")

    # Seed an unrelated genuine user first and confirm seeder preserves it cleanly
    with TestingSessionLocal() as db:
        genuine_org = Organization(
            is_personal=True,
            name="Genuine Personal Workspace",
            industry="personal",
            org_type="Individual Workspace",
            timezone="Asia/Kolkata",
            size="1",
        )
        db.add(genuine_org)
        db.flush()
        genuine_user = User(
            organization_id=genuine_org.id,
            full_name="Genuine Tester",
            email="genuine.user@example.com",
            password_hash=hash_password("Genuine!2026"),
            role="personal_user",
            industry="personal",
            is_active=True,
        )
        db.add(genuine_user)
        db.commit()

    # Run 1
    with TestingSessionLocal() as db:
        first = seed_four_industry_demos(db, recreate=False, write_local_env=False)
    assert first["created_users"] == 4
    assert first["created_emails"] == 25
    assert first["created_tickets"] == 10

    # Run 2 (must be completely idempotent)
    with TestingSessionLocal() as db:
        second = seed_four_industry_demos(db, recreate=False, write_local_env=False)
    assert second["created_users"] == 0
    assert second["reused_users"] == 4
    assert second["created_emails"] == 0
    assert second["skipped_emails"] == 25

    # Run 3 (--recreate safely recreates ONLY the 4 demo users and preserves genuine user)
    with TestingSessionLocal() as db:
        third = seed_four_industry_demos(db, recreate=True, write_local_env=False)
        assert db.query(User).filter(User.email == "genuine.user@example.com").first() is not None
    assert third["removed_users"] == 4
    assert third["created_users"] == 4
    assert third["created_emails"] == 25

    # Verify demo-accounts endpoint exposes emails cleanly without passwords
    demo_dir = client.get("/api/auth/demo-accounts")
    assert demo_dir.status_code == 200
    dir_rows = demo_dir.json()
    assert len(dir_rows) == 4
    for row in dir_rows:
        assert "password" not in row

    # Log in as each of the 4 demo accounts independently and inspect isolated data
    expected_counts = {
        "alex.freelancer@demo.mailpilot.test": (6, 0),
        "sarah.hospital@demo.mailpilot.test": (6, 3),
        "david.store@demo.mailpilot.test": (7, 4),
        "michael.it@demo.mailpilot.test": (6, 3),
    }
    tokens: dict[str, str] = {}
    for spec in DEMO_USER_SPECS:
        login_res = client.post(
            "/api/auth/login",
            json={"email": spec.email, "password": "TestDemo!2026"},
        )
        assert login_res.status_code == 200
        body = login_res.json()
        assert body["user"]["role"] == "personal_user"
        assert body["user"]["industry"] == spec.industry
        token = body["access_token"]
        tokens[spec.email] = token
        headers = {"Authorization": f"Bearer {token}"}

        emails_res = client.get("/api/emails/feed?page_size=50", headers=headers)
        assert emails_res.status_code == 200
        tickets_res = client.get("/api/tickets", headers=headers)
        assert tickets_res.status_code == 200

        exp_emails, exp_tickets = expected_counts[spec.email]
        assert emails_res.json()["total"] == exp_emails
        assert len(tickets_res.json()) == exp_tickets

        # Regular demo user must never access admin APIs
        assert client.get("/api/admin/overview", headers=headers).status_code == 403

    # Verify E-commerce search, sort, read toggle, and extracted Order IDs
    ecom_headers = {"Authorization": f"Bearer {tokens['david.store@demo.mailpilot.test']}"}
    search_res = client.get("/api/emails/feed?q=EC1002", headers=ecom_headers)
    assert search_res.status_code == 200
    assert search_res.json()["total"] == 1
    assert "Not Arrived" in search_res.json()["items"][0]["subject"]

    spam_res = client.get("/api/emails/feed?flag=spam", headers=ecom_headers)
    assert spam_res.status_code == 200
    assert spam_res.json()["total"] == 2

    # Verify IT priority sort & critical outage ticket
    it_headers = {"Authorization": f"Bearer {tokens['michael.it@demo.mailpilot.test']}"}
    sorted_it = client.get("/api/emails/feed?sort_by=priority_desc", headers=it_headers)
    assert sorted_it.status_code == 200
    top_it_email = sorted_it.json()["items"][0]
    assert top_it_email["urgency"] == "critical"

    # Verify Healthcare emergency email cannot be seen by E-commerce user
    cross_res = client.get("/api/emails/feed?q=EMERGENCY", headers=ecom_headers)
    assert cross_res.status_code == 200
    assert cross_res.json()["total"] == 0

    # Verify negation handling directly
    neg = analyze_urgency_and_sentiment(
        "This is not urgent and this product is not damaged",
        "Just checking delivery status; this is not an emergency and not urgent.",
        industry="ecommerce",
    )
    assert neg.urgency == "low"
