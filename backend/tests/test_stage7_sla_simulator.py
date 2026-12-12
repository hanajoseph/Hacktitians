"""Stage 7 tests: 75% SLA escalation, manual priority lock, original-timestamp SLA clock, Why-This-Priority, and +4h simulator."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import sessionmaker

from app.database import create_db_engine, get_db, init_db
from app.main import app
from app.models import Email, Ticket
from app.services.sla import apply_sla_escalation, compute_sla_state, load_settings_map


@pytest.fixture()
def stage7_client(tmp_path: Path):
    db_path = tmp_path / "test_stage7.db"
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


def _register(client: TestClient, email: str) -> dict[str, str]:
    res = client.post(
        "/api/auth/register",
        json={
            "full_name": "Stage Seven Operator",
            "email": email,
            "password": "Password@123",
            "industry": "ecommerce",
        },
    )
    assert res.status_code == 201
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_75_percent_sla_escalation_and_manual_override_protection(stage7_client) -> None:
    _, SessionLocalFactory = stage7_client
    created = datetime(2026, 12, 12, 0, 0, 0, tzinfo=timezone.utc)
    deadline = created + timedelta(hours=24)

    with SessionLocalFactory() as db:
        s_map = load_settings_map(db)
        ticket = Ticket(
            organization_id=1,
            ticket_number="MP-7501",
            customer_email="sla75@example.com",
            subject="Refund pending",
            normalized_subject="refund pending",
            category="refund_request",
            urgency="medium",
            urgency_score=45.0,
            sentiment="neutral",
            status="new",
            created_at=created,
            updated_at=created,
            sla_deadline=deadline,
        )
        db.add(ticket)
        db.commit()
        db.refresh(ticket)

        # At 17h (70.8% elapsed, 7h remaining > 3h warning_minutes) -> on_track
        before_75 = compute_sla_state(ticket, s_map, now=created + timedelta(hours=17))
        assert before_75.sla_status == "on_track"
        assert before_75.elapsed_percent == pytest.approx(70.8, abs=0.2)
        assert before_75.escalation_triggered is False

        # At 18h (75.0% elapsed, still 6h left > 3h warning_minutes) -> approaching & escalated!
        at_75 = apply_sla_escalation(db, ticket, s_map, now=created + timedelta(hours=18))
        assert at_75.sla_status == "approaching"
        assert at_75.elapsed_percent == 75.0
        assert at_75.escalation_triggered is True
        assert ticket.is_escalated is True
        assert ticket.urgency == "high"

        # Manual priority override locks urgency against further overdue escalation
        ticket.urgency = "low"
        ticket.manual_priority_override = True
        db.commit()
        over_state = apply_sla_escalation(db, ticket, s_map, now=deadline + timedelta(hours=2))
        assert over_state.sla_status == "overdue"
        assert ticket.urgency == "low"


def test_plus_4_hours_simulator_preserves_real_timestamps_and_updates_why_priority(stage7_client) -> None:
    client, SessionLocalFactory = stage7_client
    headers = _register(client, "sim7@stage7.io")

    # Create a critical bug ticket from 1.5 hours ago (4h SLA -> 2.5h left now -> On Track at live time)
    email_time = (datetime.now(timezone.utc) - timedelta(hours=1, minutes=30)).isoformat()
    ingest = client.post(
        "/api/emails/ingest",
        headers=headers,
        json={
            "sender_email": "customer7@example.com",
            "subject": "App crashing during checkout (500 error)",
            "body": "Production down on checkout API for account ACC-77100.",
            "received_at": email_time,
        },
    )
    assert ingest.status_code == 201
    ticket_id = ingest.json()["ticket"]["id"]
    email_id = ingest.json()["email"]["id"]

    with SessionLocalFactory() as db:
        orig_email_ts = db.query(Email).filter(Email.id == email_id).first().received_at
        orig_ticket = db.query(Ticket).filter(Ticket.id == ticket_id).first()
        orig_created_at = orig_ticket.created_at
        orig_deadline = orig_ticket.sla_deadline

    live_detail = client.get(f"/api/tickets/{ticket_id}", headers=headers).json()
    assert live_detail["sla_status"] == "on_track"
    assert live_detail["simulation_active"] is False
    assert len(live_detail["urgency_factors"]) >= 1

    # Advance simulator by +4 Hours -> now 5.5h elapsed > 4h SLA -> becomes Overdue!
    sim_res = client.post("/api/sla/simulate", headers=headers, json={"advance_hours": 4})
    assert sim_res.status_code == 200
    sim_data = sim_res.json()
    assert sim_data["simulation_active"] is True
    assert sim_data["offset_hours"] == 4
    assert sim_data["overdue_count"] == 1
    assert sim_data["escalated_count"] == 1

    sim_detail = client.get(f"/api/tickets/{ticket_id}", headers=headers).json()
    assert sim_detail["sla_status"] == "overdue"
    assert sim_detail["simulation_active"] is True
    assert sim_detail["simulation_offset_hours"] == 4
    assert any("SLA breached" in f["factor"] for f in sim_detail["urgency_factors"])

    sim_ov = client.get("/api/analytics/overview", headers=headers).json()
    assert sim_ov["overdue_tickets"] == 1
    assert sim_ov["simulation_active"] is True

    # Real timestamps in DB MUST remain untouched
    with SessionLocalFactory() as db:
        assert db.query(Email).filter(Email.id == email_id).first().received_at == orig_email_ts
        curr_ticket = db.query(Ticket).filter(Ticket.id == ticket_id).first()
        assert curr_ticket.created_at == orig_created_at
        assert curr_ticket.sla_deadline == orig_deadline

    # Reset simulation restores live state immediately
    reset_res = client.post("/api/sla/simulate", headers=headers, json={"reset": True})
    assert reset_res.status_code == 200
    assert reset_res.json()["simulation_active"] is False
    assert reset_res.json()["offset_hours"] == 0

    restored_detail = client.get(f"/api/tickets/{ticket_id}", headers=headers).json()
    assert restored_detail["sla_status"] == "on_track"
    assert restored_detail["simulation_active"] is False
