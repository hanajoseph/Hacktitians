"""Unit and integration tests for email category classification (TASK-05)."""

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.database import create_db_engine, get_db, init_db
from app.main import app
from tests.auth_helper import authenticate_client
from app.services.classifier import VALID_CATEGORIES, classify_email


def test_classifies_bug_report() -> None:
    result = classify_email(
        "Login failure and application crashing",
        "Our team sees a 500 error whenever trying to log in. Production down!",
    )
    assert result.category == "bug_report"
    assert 0.0 <= result.confidence <= 100.0
    assert result.confidence >= 70.0
    assert any("bug" in tag or "crash" in tag or "login" in tag for tag in result.reasoning_tags)


def test_classifies_refund_request() -> None:
    result = classify_email(
        "Charged twice — need money back",
        "I noticed a duplicate charge on order ORD-12345. Please process a refund.",
    )
    assert result.category == "refund_request"
    assert 0.0 <= result.confidence <= 100.0
    assert result.confidence >= 70.0
    assert any("refund" in tag or "billing" in tag for tag in result.reasoning_tags)


def test_classifies_general_inquiry() -> None:
    result = classify_email(
        "Question about team plan options",
        "Could you explain how to upgrade our workspace and share pricing details?",
    )
    assert result.category == "general_inquiry"
    assert 0.0 <= result.confidence <= 100.0
    assert len(result.reasoning_tags) >= 1


def test_classifies_spam() -> None:
    result = classify_email(
        "Congratulations! Claim your prize now",
        "Limited time offer! Verify your password immediately at http://bit.ly/free-cash",
    )
    assert result.category == "spam"
    assert 0.0 <= result.confidence <= 100.0
    assert result.confidence >= 70.0
    assert any("spam" in tag or "prize" in tag or "phishing" in tag or "link" in tag for tag in result.reasoning_tags)


def test_ambiguous_or_low_signal_fallback() -> None:
    # No strong keywords -> documented fallback to general_inquiry
    vague = classify_email("Hello", "Checking in about yesterday.")
    assert vague.category == "general_inquiry"
    assert 0.0 <= vague.confidence <= 100.0
    assert "fallback:insufficient_category_signal" in vague.reasoning_tags

    # Mixed bug + refund cues -> resolves deterministically inside valid categories
    mixed = classify_email(
        "Order issue",
        "The app is not working during checkout and I was charged twice so I want a refund.",
    )
    assert mixed.category in VALID_CATEGORIES
    assert 0.0 <= mixed.confidence <= 100.0
    assert len(mixed.reasoning_tags) >= 1


def test_ingest_persists_classification_results(tmp_path: Path) -> None:
    db_path = tmp_path / "test_classify_ingest.db"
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
        authenticate_client(client)
        res = client.post(
            "/api/emails/ingest",
            json={
                "sender_email": "ops@client.io",
                "subject": "App crash with 500 error",
                "body": "The application crashing error happens on every login failure.",
            },
        )
    app.dependency_overrides.clear()
    engine.dispose()

    assert res.status_code == 201
    email = res.json()["email"]
    assert email["category"] == "bug_report"
    assert email["confidence"] > 0
    assert "category" in email["reasoning_tags"]
