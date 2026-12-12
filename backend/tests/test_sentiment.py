"""Unit and API tests for urgency and sentiment scoring (TASK-06)."""

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.database import create_db_engine, get_db, init_db
from app.main import app
from tests.auth_helper import authenticate_client
from app.services.sentiment import analyze_urgency_and_sentiment, max_urgency


def test_critical_urgency_and_negative_sentiment() -> None:
    res = analyze_urgency_and_sentiment(
        "Production down — system completely unavailable",
        "This is unacceptable! Our team cannot access essential services right now!!",
        category="bug_report",
    )
    assert res.urgency == "critical"
    assert res.sentiment == "negative"
    assert any("critical:" in t for t in res.urgency_tags)
    assert any("sentiment:" in t for t in res.sentiment_tags)


def test_high_urgency_for_payment_or_repeated_failure() -> None:
    res = analyze_urgency_and_sentiment(
        "Charged twice for order ORD-4411",
        "I was charged twice and need an urgent refund.",
        category="refund_request",
    )
    assert res.urgency == "high"
    assert res.sentiment == "negative"


def test_medium_and_low_urgency_plus_positive_and_neutral_sentiment() -> None:
    medium = analyze_urgency_and_sentiment(
        "Order refund status",
        "Please process a refund for order ORD-2210.",
        category="refund_request",
    )
    assert medium.urgency == "medium"
    assert medium.sentiment == "neutral"

    low_pos = analyze_urgency_and_sentiment(
        "Feature suggestion for exports",
        "Thank you! Love the product and have a helpful feature suggestion.",
        category="general_inquiry",
    )
    assert low_pos.urgency == "low"
    assert low_pos.sentiment == "positive"

    spam = analyze_urgency_and_sentiment(
        "Claim your prize now!",
        "Urgent! Verify your password immediately!",
        category="spam",
    )
    assert spam.urgency == "low"


def test_followup_escalation_preserves_higher_priority() -> None:
    escalated = analyze_urgency_and_sentiment(
        "Re: Order refund status",
        "I am following up. Still waiting on this refund.",
        category="refund_request",
        followup_count=1,
    )
    assert escalated.urgency == "high"
    assert "escalated:customer_followup" in escalated.urgency_tags

    # Repeated follow-ups escalate high -> critical, and max_urgency never downgrades
    twice = analyze_urgency_and_sentiment(
        "Re: Urgent refund",
        "Still waiting for my urgent refund!",
        category="refund_request",
        followup_count=2,
    )
    assert twice.urgency == "critical"
    assert max_urgency("critical", "low") == "critical"


def test_ingest_persists_urgency_and_sentiment(tmp_path: Path) -> None:
    db_path = tmp_path / "test_sentiment_ingest.db"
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
                "sender_email": "lead@acme.com",
                "subject": "Production down across EU region",
                "body": "System completely unavailable! Customers are furious.",
            },
        )
    app.dependency_overrides.clear()
    engine.dispose()

    assert res.status_code == 201
    email = res.json()["email"]
    assert email["urgency"] == "critical"
    assert email["sentiment"] == "negative"
    assert "urgency" in email["reasoning_tags"]
    assert "sentiment" in email["reasoning_tags"]
