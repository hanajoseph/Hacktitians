"""Stage 4 tests: 10-category ML+rules classifier, promo vs spam, negation, flags, overrides, and industry re-evaluation."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import sessionmaker

from app.database import create_db_engine, get_db, init_db
from app.main import app
from app.models import AuditLog
from app.services.email_intelligence import (
    EMAIL_INTELLIGENCE_CATEGORIES,
    classify_email_intelligence,
)
from app.services.sentiment import analyze_urgency_and_sentiment


@pytest.fixture()
def stage4_client(tmp_path: Path):
    db_path = tmp_path / "test_stage4.db"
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
    engine.dispose()


def _register(client: TestClient, email: str, industry: str = "personal") -> dict:
    res = client.post(
        "/api/auth/register",
        json={
            "full_name": "Stage Four User",
            "email": email,
            "password": "Password@123",
            "industry": industry,
        },
    )
    assert res.status_code == 201
    return res.json()


def test_ten_category_classifier_and_promo_vs_spam_distinction() -> None:
    samples = [
        ("friend@gmail.com", "Dinner this weekend", "Hey! Let's catch up with family and grab coffee tomorrow.", "personal"),
        ("lead@acme-ops.com", "Sprint deployment and 500 error", "Our API deployment hit a 500 error in production.", "professional_work"),
        ("receipts@cloudbill.io", "Payment confirmation receipt", "Your invoice #9812 payment confirmation and transaction ID TXN-55 is attached.", "transactional"),
        ("newsletter@retailbrand.com", "Summer sale - 30% off new collection", "Exclusive seasonal sale discount code for subscribers! Unsubscribe anytime.", "promotional"),
        ("buyer@gmail.com", "Order #7781 arrived damaged", "My shopping order tracking #7781 package arrived damaged and wrong item.", "shopping"),
        ("alert@bankshield.com", "Unauthorized charge billing dispute", "Detected a double charge and unauthorized charge on my account requiring payment reversal.", "financial_security"),
        ("care@cityclinic.org", "Reschedule clinic appointment", "Need to reschedule my doctor consultation and view lab results on patient portal.", "healthcare"),
        ("noreply@github.com", "Automated notification: weekly digest", "Automated system notification: your weekly summary reminder.", "notifications"),
        ("winner@prize-claim.xyz", "Congratulations! Claim your prize now", "Verify your password immediately at http://bit.ly/win-cash to claim lottery.", "spam"),
        ("someone@domain.org", "Checking in", "Please let me know.", "other"),
    ]
    seen_categories = set()
    for sender, subj, body, expected in samples:
        res = classify_email_intelligence(
            sender_email=sender,
            subject=subj,
            body=body,
            industry="ecommerce" if expected == "shopping" else "personal",
        )
        assert res.email_category == expected, f"Expected {expected} for {subj!r}, got {res.email_category}"
        seen_categories.add(res.email_category)

    assert seen_categories == set(EMAIL_INTELLIGENCE_CATEGORIES)


def test_contextual_negation_prevents_false_urgent_escalation() -> None:
    negated = analyze_urgency_and_sentiment(
        "Follow-up — this is not urgent",
        "This is not urgent at all, and there is no security breach. Whenever you have time is fine.",
        category="general_inquiry",
        email_category="other",
    )
    assert negated.negation_detected is True
    assert negated.urgency == "low"
    assert any("negation_ignored:" in t for t in negated.urgency_tags)

    genuine = analyze_urgency_and_sentiment(
        "Production down — urgent outage",
        "System completely unavailable for all users!",
        category="bug_report",
        email_category="professional_work",
    )
    assert genuine.negation_detected is False
    assert genuine.urgency == "critical"
    assert genuine.urgency_score >= 85.0
    assert len(genuine.urgency_factors) >= 1


def test_low_confidence_routes_to_needs_review_and_manual_overrides_survive_industry_switch(
    stage4_client,
) -> None:
    client, SessionLocalFactory = stage4_client
    auth = _register(client, "operator@stage4.io", industry="personal")
    headers = {"Authorization": f"Bearer {auth['access_token']}"}

    # 1. Vague low-confidence email triggers Needs Review
    vague_res = client.post(
        "/api/emails/ingest",
        headers=headers,
        json={
            "sender_email": "mysterious@example.org",
            "subject": "Note",
            "body": "Please check.",
        },
    )
    assert vague_res.status_code == 201
    vague_email = vague_res.json()["email"]
    assert vague_email["email_category"] == "other"
    assert vague_email["needs_review"] is True

    # 2. Negated non-urgent email gets Low urgency & automatic flags
    neg_res = client.post(
        "/api/emails/ingest",
        headers=headers,
        json={
            "sender_email": "calm@example.org",
            "subject": "This is not urgent — billing query",
            "body": "Just a quick question when convenient; this is not urgent and not a critical issue.",
        },
    )
    assert neg_res.status_code == 201
    neg_email = neg_res.json()["email"]
    assert neg_email["urgency"] == "low"

    # 3. Domain email that stays non-overridden to observe industry re-evaluation
    clinic_res = client.post(
        "/api/emails/ingest",
        headers=headers,
        json={
            "sender_email": "patient@example.org",
            "subject": "Clinic appointment and lab results",
            "body": "Need an appointment reschedule and medical report access.",
        },
    )
    assert clinic_res.status_code == 201
    clinic_email = clinic_res.json()["email"]

    # 4. Manually override vague_email category, priority, star flag, and clear Needs Review
    patch_res = client.patch(
        f"/api/emails/{vague_email['id']}",
        headers=headers,
        json={
            "email_category": "professional_work",
            "urgency": "high",
            "toggle_flag": "starred",
            "needs_review": False,
            "reason": "VIP vendor contract note",
        },
    )
    assert patch_res.status_code == 200
    patched = patch_res.json()
    assert patched["email_category"] == "professional_work"
    assert patched["urgency"] == "high"
    assert "starred" in patched["flags"]
    assert patched["needs_review"] is False
    assert patched["manual_category_override"] is True
    assert patched["manual_priority_override"] is True
    assert patched["manual_flag_override"] is True

    with SessionLocalFactory() as db:
        audits = (
            db.query(AuditLog)
            .filter(AuditLog.email_id == vague_email["id"])
            .all()
        )
        assert len(audits) >= 3
        assert any(a.reason == "VIP vendor contract note" for a in audits)

    # 5. Switch industry -> healthcare: triggers automatic re-evaluation while keeping manual overrides
    pref_res = client.patch(
        "/api/auth/preferences",
        headers=headers,
        json={"industry": "healthcare"},
    )
    assert pref_res.status_code == 200
    assert pref_res.json()["reevaluation"]["reevaluated_count"] == 3
    assert pref_res.json()["reevaluation"]["preserved_override_count"] == 1

    vague_after = client.get(f"/api/emails/{vague_email['id']}", headers=headers).json()
    assert vague_after["email_category"] == "professional_work"
    assert vague_after["urgency"] == "high"
    assert "starred" in vague_after["flags"]
    assert vague_after["needs_review"] is False

    clinic_after = client.get(f"/api/emails/{clinic_email['id']}", headers=headers).json()
    assert clinic_after["email_category"] == "healthcare"

    # 6. Query filters for 10-category email_category and needs_review plus List-Unsubscribe safeguard
    filtered_work = client.get("/api/emails", headers=headers, params={"email_category": "professional_work"}).json()
    assert len(filtered_work) == 1
    assert filtered_work[0]["id"] == vague_email["id"]

    promo_intel = classify_email_intelligence(
        sender_email="digest@brand.io",
        subject="Weekly Product Updates",
        body="Check out our latest seasonal collection now.",
        headers_json={"list-unsubscribe": "<mailto:unsub@brand.io>"},
    )
    assert promo_intel.email_category == "promotional"
    assert "header:list_unsubscribe" in promo_intel.reasoning_tags

    reeval_res = client.post("/api/emails/re-evaluate", headers=headers)
    assert reeval_res.status_code == 200
    assert reeval_res.json()["reevaluated_count"] == 3
    assert reeval_res.json()["preserved_override_count"] == 1
