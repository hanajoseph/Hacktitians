"""Unit and integration tests for information extraction (TASK-07)."""

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.database import create_db_engine, get_db, init_db
from app.main import app
from tests.auth_helper import authenticate_client
from app.services.extractor import extract_email_info


def test_extracts_standard_order_account_and_phone() -> None:
    info = extract_email_info(
        sender_name="Meera Patel",
        sender_email="meera@example.com",
        subject="Refund for ORDER-12345",
        body=(
            "My account is ACC-98765. Please process my refund for ORDER-12345. "
            "You can call me at +91 98765 43210."
        ),
        category="refund_request",
    )
    assert info.sender_name == "Meera Patel"
    assert info.sender_email == "meera@example.com"
    assert info.order_id == "ORDER-12345"
    assert info.account_id == "ACC-98765"
    assert info.phone == "+91 98765 43210"
    assert len(info.summary) > 0
    assert "refund" in info.requested_action.lower()


def test_extracts_alternate_id_formats_and_signature_name() -> None:
    info = extract_email_info(
        sender_name=None,
        sender_email="rohan@example.com",
        subject="Issue with ORD-55432",
        body="Could you check ACCOUNT-77889 for ORD-55432?\n\nRegards,\nRohan Verma",
        category="general_inquiry",
    )
    assert info.order_id == "ORD-55432"
    assert info.account_id == "ACCOUNT-77889"
    assert info.sender_name == "Rohan Verma"
    assert info.phone is None


def test_missing_values_stay_none_without_fabrication() -> None:
    info = extract_email_info(
        sender_name=None,
        sender_email="anon@example.com",
        subject="Dashboard fails with error 500",
        body="The analytics page throws an error 500 when opening reports.",
        category="bug_report",
    )
    assert info.sender_name is None
    assert info.order_id is None
    assert info.account_id is None
    assert info.phone is None
    assert "500" in info.summary
    assert info.requested_action is not None


def test_ingest_persists_extracted_data_in_db(tmp_path: Path) -> None:
    db_path = tmp_path / "test_extract_ingest.db"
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
                "sender_name": "Neha",
                "sender_email": "neha@shopper.in",
                "subject": "Charged twice for ORD-12345",
                "body": "Please reverse the extra charge on ORD-12345 (ACC-22334).",
            },
        )
    app.dependency_overrides.clear()
    engine.dispose()

    assert res.status_code == 201
    extracted = res.json()["email"]["extracted_data"]
    assert extracted["order_id"] == "ORD-12345"
    assert extracted["account_id"] == "ACC-22334"
    assert extracted["phone"] is None
    assert extracted["summary"]
    assert extracted["requested_action"]
