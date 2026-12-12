"""Unit, safety, and API tests for reply draft generation (TASK-12)."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import sessionmaker

from app.database import create_db_engine, get_db, init_db
from app.main import app
from app.models import Ticket
from app.services.reply_generator import generate_reply_draft
from tests.auth_helper import authenticate_client


@pytest.fixture()
def client(tmp_path: Path):
    db_path = tmp_path / "test_reply.db"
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
        authenticate_client(test_client)
        yield test_client
    app.dependency_overrides.clear()
    engine.dispose()


def test_refund_draft_never_promises_refund_or_invents_order_status() -> None:
    ticket = Ticket(
        ticket_number="MP-5001",
        customer_email="buyer@example.com",
        customer_name="Sanya",
        subject="Refund not received",
        normalized_subject="refund not received",
        category="refund_request",
        urgency="high",
        sentiment="negative",
        order_id="ORD-55110",
        followup_count=1,
    )
    draft = generate_reply_draft(ticket)
    lower = draft.lower()
    assert "hi sanya," in lower
    assert "ord-55110" in lower
    assert "verify" in lower or "review" in lower
    assert "following up" in lower

    forbidden_claims = (
        "has been processed",
        "refund has been issued",
        "refund approved",
        "credited to your account",
        "order has shipped",
        "has been delivered",
        "we guarantee",
    )
    for phrase in forbidden_claims:
        assert phrase not in lower


def test_bug_inquiry_and_spam_drafts_grounded_without_fabrication() -> None:
    bug_ticket = Ticket(
        ticket_number="MP-5002",
        customer_email="dev@example.com",
        customer_name=None,
        subject="500 error on export",
        normalized_subject="500 error on export",
        category="bug_report",
        urgency="critical",
        sentiment="negative",
        order_id=None,
        account_id=None,
        followup_count=0,
    )
    bug_draft = generate_reply_draft(bug_ticket)
    assert bug_draft.startswith("Hello,")
    assert "ORD-" not in bug_draft
    assert "ACC-" not in bug_draft
    assert "prioritized" in bug_draft.lower()

    inquiry_ticket = Ticket(
        ticket_number="MP-5003",
        customer_email="lead@example.com",
        customer_name="Vikram",
        subject="Plan upgrade question",
        normalized_subject="plan upgrade question",
        category="general_inquiry",
        urgency="low",
        sentiment="neutral",
        requested_action="Share pricing for 25 seats",
        followup_count=0,
    )
    inq_draft = generate_reply_draft(inquiry_ticket)
    assert "Hi Vikram," in inq_draft
    assert "Share pricing for 25 seats" in inq_draft

    spam_ticket = Ticket(
        ticket_number="MP-5004",
        customer_email="spam@bad.xyz",
        subject="Free prize",
        normalized_subject="free prize",
        category="spam",
        urgency="low",
        sentiment="neutral",
    )
    assert "spam" in generate_reply_draft(spam_ticket).lower()


def test_generate_and_edit_reply_draft_via_api(client: TestClient) -> None:
    ingest = client.post(
        "/api/emails/ingest",
        json={
            "sender_name": "Riya",
            "sender_email": "riya@example.com",
            "subject": "Charged twice on order ORD-77889",
            "body": "Please check my double charge for ORD-77889.",
        },
    )
    assert ingest.status_code == 201
    ticket_id = ingest.json()["ticket"]["id"]

    gen = client.post(f"/api/tickets/{ticket_id}/generate-reply")
    assert gen.status_code == 200
    gen_data = gen.json()
    assert gen_data["status"] == "draft_ready"
    assert "ORD-77889" in gen_data["reply_draft"]
    assert any(a["activity_type"] == "reply_generated" for a in gen_data["activities"])

    custom_draft = "Hi Riya, we are verifying transaction details for ORD-77889."
    edit = client.patch(f"/api/tickets/{ticket_id}", json={"reply_draft": custom_draft})
    assert edit.status_code == 200
    assert edit.json()["reply_draft"] == custom_draft

    # Regenerating overwrites with a fresh grounded draft
    regen = client.post(f"/api/tickets/{ticket_id}/generate-reply")
    assert regen.status_code == 200
    assert regen.json()["reply_draft"] != custom_draft
    assert "ORD-77889" in regen.json()["reply_draft"]
