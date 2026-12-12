"""Stage 5 tests: advanced search, combined filtering, sorting, pagination, and read/unread tracking."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import sessionmaker

from app.database import create_db_engine, get_db, init_db
from app.main import app


@pytest.fixture()
def stage5_client(tmp_path: Path):
    db_path = tmp_path / "test_stage5.db"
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
        yield client
    app.dependency_overrides.clear()
    engine.dispose()


def _register_and_headers(client: TestClient, email: str) -> dict[str, str]:
    res = client.post(
        "/api/auth/register",
        json={
            "full_name": "Stage Five Operator",
            "email": email,
            "password": "Password@123",
            "industry": "ecommerce",
        },
    )
    assert res.status_code == 201
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_combined_search_filtering_sorting_pagination_and_read_tracking(stage5_client: TestClient) -> None:
    headers = _register_and_headers(stage5_client, "ops5@stage5.io")

    samples = [
        {
            "sender_name": "Aarav Buyer",
            "sender_email": "aarav@buyer.com",
            "subject": "Order ORD-501 arrived damaged",
            "body": "My package for order ORD-501 arrived broken.",
            "received_at": "2026-12-10T08:00:00+05:30",
        },
        {
            "sender_name": "Priya Ops",
            "sender_email": "priya@client.org",
            "subject": "Production down — total outage",
            "body": "System completely unavailable with 500 error across checkout!",
            "received_at": "2026-12-11T09:00:00+05:30",
        },
        {
            "sender_name": "Newsletter Deals",
            "sender_email": "newsletter@shopbrand.com",
            "subject": "Summer sale — 30% off new collection",
            "body": "Exclusive promo code for subscribers! Unsubscribe anytime.",
            "received_at": "2026-12-12T10:00:00+05:30",
        },
        {
            "sender_name": "Rohan Urgent",
            "sender_email": "rohan@buyer.com",
            "subject": "Charged twice for ORD-992",
            "body": "Urgent refund needed because I was charged twice on ORD-992.",
            "received_at": "2026-12-12T15:00:00+05:30",
        },
    ]

    created_emails = []
    for item in samples:
        res = stage5_client.post("/api/emails/ingest", headers=headers, json=item)
        assert res.status_code == 201
        created_emails.append(res.json()["email"])

    # Star Aarav's email manually for Important/Starred flag testing
    aarav_id = created_emails[0]["id"]
    stage5_client.patch(
        f"/api/emails/{aarav_id}",
        headers=headers,
        json={"toggle_flag": "starred"},
    )

    # 1. Sorting orders
    crit_sorted = stage5_client.get(
        "/api/emails", headers=headers, params={"sort_by": "critical_to_low"}
    ).json()
    assert crit_sorted[0]["urgency"] == "critical"
    assert crit_sorted[-1]["urgency"] == "low"

    low_sorted = stage5_client.get(
        "/api/emails", headers=headers, params={"sort_by": "low_to_high"}
    ).json()
    assert low_sorted[0]["urgency"] == "low"
    assert low_sorted[-1]["urgency"] == "critical"

    oldest_sorted = stage5_client.get(
        "/api/emails", headers=headers, params={"sort_by": "oldest"}
    ).json()
    assert oldest_sorted[0]["id"] == aarav_id

    imp_sorted = stage5_client.get(
        "/api/emails", headers=headers, params={"sort_by": "important_first"}
    ).json()
    assert "important" in (imp_sorted[0]["flags"] or [])

    # 2. Pagination + Unread / Not-opened counters on /feed
    feed_p1 = stage5_client.get(
        "/api/emails/feed", headers=headers, params={"page": 1, "page_size": 2}
    ).json()
    assert feed_p1["total"] == 4
    assert feed_p1["unread_count"] == 4
    assert feed_p1["not_opened_count"] == 4
    assert feed_p1["total_pages"] == 2
    assert len(feed_p1["items"]) == 2

    # 3. Search across full dataset even when paginated on page 1
    feed_search = stage5_client.get(
        "/api/emails/feed",
        headers=headers,
        params={"q": "ORD-501 aarav", "page": 1, "page_size": 2},
    ).json()
    assert feed_search["total"] == 1
    assert feed_search["items"][0]["id"] == aarav_id

    # 4. Date range + Flag filters
    dec12 = stage5_client.get(
        "/api/emails/feed",
        headers=headers,
        params={"date_from": "2026-12-12", "date_to": "2026-12-12"},
    ).json()
    assert dec12["total"] == 2

    starred_only = stage5_client.get(
        "/api/emails", headers=headers, params={"flag": "starred"}
    ).json()
    assert [e["id"] for e in starred_only] == [aarav_id]

    promo_only = stage5_client.get(
        "/api/emails", headers=headers, params={"flag": "promotional"}
    ).json()
    assert len(promo_only) == 1
    assert promo_only[0]["email_category"] == "promotional"

    # 5. WhatsApp-style open & read/unread persistence
    opened = stage5_client.post(f"/api/emails/{aarav_id}/open", headers=headers)
    assert opened.status_code == 200
    assert opened.json()["is_opened"] is True
    assert opened.json()["is_read"] is True
    assert opened.json()["opened_at"] is not None

    read_list = stage5_client.get(
        "/api/emails", headers=headers, params={"read_status": "read"}
    ).json()
    assert [e["id"] for e in read_list] == [aarav_id]

    unread_feed = stage5_client.get(
        "/api/emails/feed", headers=headers, params={"read_status": "unread"}
    ).json()
    assert unread_feed["total"] == 3
    assert unread_feed["unread_count"] == 3
    assert unread_feed["not_opened_count"] == 3

    # Manual mark back to unread (is_opened stays True, is_read becomes False)
    mark_unread = stage5_client.patch(
        f"/api/emails/{aarav_id}/read", headers=headers, json={"is_read": False}
    )
    assert mark_unread.status_code == 200
    assert mark_unread.json()["is_read"] is False
    assert mark_unread.json()["is_opened"] is True

    not_opened_only = stage5_client.get(
        "/api/emails", headers=headers, params={"read_status": "not_opened"}
    ).json()
    assert len(not_opened_only) == 3
    assert aarav_id not in [e["id"] for e in not_opened_only]

    # Bulk mark read
    bulk_res = stage5_client.post(
        "/api/emails/bulk-read",
        headers=headers,
        json={"email_ids": [e["id"] for e in created_emails], "is_read": True},
    )
    assert bulk_res.status_code == 200
    assert bulk_res.json()["updated_count"] == 4
    assert (
        stage5_client.get("/api/emails/feed", headers=headers).json()["unread_count"] == 0
    )

    # 6. Global search & ticket sorting
    g_search = stage5_client.get(
        "/api/emails/search", headers=headers, params={"q": "ORD-992"}
    ).json()
    assert len(g_search["emails"]) == 1
    assert len(g_search["tickets"]) >= 1

    tickets_prio = stage5_client.get(
        "/api/tickets", headers=headers, params={"sort_by": "priority_desc"}
    ).json()
    assert tickets_prio[0]["urgency"] == "critical"
