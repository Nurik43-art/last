"""Version 4 features: photos, favorites, availability, chat, notifications,
statistics, public profiles, sorting/pagination, overdue flags, login rate limiting."""
import base64
from datetime import date, timedelta

from app.models import Booking
from app.rate_limit import LoginRateLimiter
from tests.conftest import create_admin, future_date, login_user, register_and_login

PNG_1PX = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
)


def data_url(raw: bytes, mime: str = "image/png") -> str:
    return f"data:{mime};base64,{base64.b64encode(raw).decode()}"


def make_item(c, headers, **overrides):
    payload = {
        "title": "Graphing calculator",
        "description": "TI-84 Plus, works perfectly",
        "category": "calculators",
        "condition": "good",
        "deposit_kzt": 2000,
    }
    payload.update(overrides)
    response = c.post("/items", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def people(c):
    owner = register_and_login(c, "Owner Student", "owner@uni.edu.kz", "240100001")
    borrower = register_and_login(c, "Borrower Student", "borrower@uni.edu.kz", "240100002")
    outsider = register_and_login(c, "Outsider Student", "outsider@uni.edu.kz", "240100003")
    return owner, borrower, outsider


def book(c, headers, item_id, start=0, end=3, purpose="Exam preparation"):
    return c.post(
        "/bookings",
        json={"item_id": item_id, "start_date": future_date(start), "end_date": future_date(end), "purpose": purpose},
        headers=headers,
    )


def test_item_photo_upload_validation_and_serving(client):
    c, _, _ = client
    (_, owner_h, _), (_, borrower_h, _), _ = people(c)
    item = make_item(c, owner_h)
    assert item["image_url"] is None

    # Only the owner (or an admin) may change the photo.
    assert c.put(f"/items/{item['id']}/image", json={"data_url": data_url(PNG_1PX)}, headers=borrower_h).status_code == 403
    assert c.put(f"/items/{item['id']}/image", json={"data_url": data_url(PNG_1PX)}).status_code == 401

    # The declared type must match the real file signature.
    fake = data_url(b"<svg onload=alert(1)>" + b"x" * 40, "image/png")
    assert c.put(f"/items/{item['id']}/image", json={"data_url": fake}, headers=owner_h).status_code == 422
    assert c.put(f"/items/{item['id']}/image", json={"data_url": "data:text/html;base64,PGgxPg==" + "A" * 30}, headers=owner_h).status_code == 422
    too_big = data_url(b"\x89PNG\r\n\x1a\n" + b"0" * (1024 * 1024 + 1))
    assert c.put(f"/items/{item['id']}/image", json={"data_url": too_big}, headers=owner_h).status_code in (413, 422)

    uploaded = c.put(f"/items/{item['id']}/image", json={"data_url": data_url(PNG_1PX)}, headers=owner_h)
    assert uploaded.status_code == 200, uploaded.text
    url = uploaded.json()["image_url"]
    assert url.startswith(f"/items/{item['id']}/image?v=")

    image = c.get(url)
    assert image.status_code == 200
    assert image.headers["content-type"] == "image/png"
    assert image.headers["x-content-type-options"] == "nosniff"
    assert image.content == PNG_1PX
    assert c.get("/items").json()[0]["image_url"] == url

    assert c.delete(f"/items/{item['id']}/image", headers=owner_h).status_code == 204
    assert c.get(f"/items/{item['id']}/image").status_code == 404
    assert c.get(f"/items/{item['id']}").json()["image_url"] is None

    # Deleting an item removes its photo too.
    c.put(f"/items/{item['id']}/image", json={"data_url": data_url(PNG_1PX)}, headers=owner_h)
    assert c.delete(f"/items/{item['id']}", headers=owner_h).status_code == 204
    assert c.get(f"/items/{item['id']}/image").status_code == 404


def test_favorites_are_private_idempotent_and_counted(client):
    c, _, _ = client
    (_, owner_h, _), (_, borrower_h, _), (_, outsider_h, _) = people(c)
    item = make_item(c, owner_h)

    assert c.put(f"/items/{item['id']}/favorite").status_code == 401
    assert c.put("/items/9999/favorite", headers=borrower_h).status_code == 404
    for _ in range(2):  # idempotent
        assert c.put(f"/items/{item['id']}/favorite", headers=borrower_h).status_code == 204
    assert c.put(f"/items/{item['id']}/favorite", headers=outsider_h).status_code == 204

    assert [i["id"] for i in c.get("/favorites", headers=borrower_h).json()] == [item["id"]]
    assert c.get("/favorites", headers=owner_h).json() == []
    assert c.get(f"/items/{item['id']}").json()["favorites_count"] == 2

    assert c.delete(f"/items/{item['id']}/favorite", headers=borrower_h).status_code == 204
    assert c.delete(f"/items/{item['id']}/favorite", headers=borrower_h).status_code == 204
    assert c.get("/favorites", headers=borrower_h).json() == []
    assert c.get(f"/items/{item['id']}").json()["favorites_count"] == 1


def test_availability_calendar_lists_only_active_future_bookings(client):
    c, _, _ = client
    (_, owner_h, _), (_, borrower_h, _), (_, outsider_h, _) = people(c)
    item = make_item(c, owner_h)
    first = book(c, borrower_h, item["id"], 0, 2).json()
    second = book(c, outsider_h, item["id"], 5, 7).json()
    cancelled = book(c, outsider_h, item["id"], 10, 11).json()
    c.patch(f"/bookings/{cancelled['id']}/status", json={"status": "cancelled"}, headers=outsider_h)
    c.patch(f"/bookings/{first['id']}/status", json={"status": "approved"}, headers=owner_h)

    busy = c.get(f"/items/{item['id']}/availability").json()
    assert busy == [
        {"start_date": future_date(0), "end_date": future_date(2), "status": "approved"},
        {"start_date": future_date(5), "end_date": future_date(7), "status": "pending"},
    ]
    assert second["id"]
    assert c.get("/items/9999/availability").status_code == 404


def test_booking_chat_permissions_and_notifications(client):
    c, _, _ = client
    (owner_id, owner_h, _), (_, borrower_h, _), (_, outsider_h, _) = people(c)
    _, admin_h, _ = create_admin(c, client[1])
    item = make_item(c, owner_h)
    booking = book(c, borrower_h, item["id"]).json()
    bid = booking["id"]

    sent = c.post(f"/bookings/{bid}/messages", json={"body": "  Hi! Can we meet at 3 pm?  "}, headers=borrower_h)
    assert sent.status_code == 201, sent.text
    assert sent.json()["body"] == "Hi! Can we meet at 3 pm?"
    assert sent.json()["sender_name"] == "Borrower Student"
    assert sent.json()["created_at"].endswith("Z")
    reply = c.post(f"/bookings/{bid}/messages", json={"body": "Sure, library entrance."}, headers=owner_h)
    assert reply.status_code == 201

    # Outsiders cannot read or write; admins can read (moderation) but not post.
    assert c.get(f"/bookings/{bid}/messages", headers=outsider_h).status_code == 403
    assert c.post(f"/bookings/{bid}/messages", json={"body": "spam"}, headers=outsider_h).status_code == 403
    assert len(c.get(f"/bookings/{bid}/messages", headers=admin_h).json()) == 2
    assert c.post(f"/bookings/{bid}/messages", json={"body": "hello"}, headers=admin_h).status_code == 403
    assert c.post(f"/bookings/{bid}/messages", json={"body": "   "}, headers=borrower_h).status_code == 422

    # Polling with after_id returns only newer messages.
    first_id = sent.json()["id"]
    newer = c.get(f"/bookings/{bid}/messages", params={"after_id": first_id}, headers=borrower_h).json()
    assert [m["body"] for m in newer] == ["Sure, library entrance."]
    assert c.get("/bookings", headers=borrower_h).json()[0]["messages_count"] == 2

    # Chat closes after the request is cancelled.
    c.patch(f"/bookings/{bid}/status", json={"status": "cancelled"}, headers=borrower_h)
    assert c.post(f"/bookings/{bid}/messages", json={"body": "still there?"}, headers=borrower_h).status_code == 409


def test_notifications_follow_the_booking_lifecycle(client):
    c, _, _ = client
    (_, owner_h, _), (_, borrower_h, _), (_, outsider_h, _) = people(c)
    item = make_item(c, owner_h, title="Yamaha acoustic guitar", category="musical_instruments")
    bid = book(c, borrower_h, item["id"]).json()["id"]

    assert c.get("/notifications/unread-count", headers=owner_h).json() == {"unread": 1}
    owner_notes = c.get("/notifications", headers=owner_h).json()
    assert owner_notes[0]["kind"] == "booking_requested"
    assert "Borrower Student" in owner_notes[0]["message"] and "Yamaha" in owner_notes[0]["message"]

    c.patch(f"/bookings/{bid}/status", json={"status": "approved"}, headers=owner_h)
    c.patch(f"/bookings/{bid}/status", json={"status": "returned"}, headers=owner_h)
    c.post("/reviews", json={"booking_id": bid, "rating": 5, "comment": "Great guitar!", "condition_on_return": "good"}, headers=borrower_h)

    kinds = [n["kind"] for n in c.get("/notifications", headers=borrower_h).json()]
    assert kinds == ["booking_returned", "booking_approved"]  # newest first
    kinds = [n["kind"] for n in c.get("/notifications", headers=owner_h).json()]
    assert kinds == ["review_received", "booking_requested"]

    # Someone else's notification cannot be touched.
    note_id = c.get("/notifications", headers=owner_h).json()[0]["id"]
    assert c.patch(f"/notifications/{note_id}/read", headers=outsider_h).status_code == 403
    read = c.patch(f"/notifications/{note_id}/read", headers=owner_h)
    assert read.status_code == 200 and read.json()["is_read"] is True
    assert c.get("/notifications/unread-count", headers=owner_h).json() == {"unread": 1}
    assert len(c.get("/notifications", params={"unread_only": True}, headers=owner_h).json()) == 1

    assert c.post("/notifications/read-all", headers=owner_h).status_code == 204
    assert c.get("/notifications/unread-count", headers=owner_h).json() == {"unread": 0}
    assert c.get("/notifications/unread-count", headers=borrower_h).json() == {"unread": 2}
    assert c.get("/notifications").status_code == 401


def test_failed_operation_creates_no_notification(client):
    c, _, _ = client
    (_, owner_h, _), (_, borrower_h, _), (_, outsider_h, _) = people(c)
    item = make_item(c, owner_h)
    assert book(c, borrower_h, item["id"], 0, 3).status_code == 201
    assert book(c, outsider_h, item["id"], 1, 2).status_code == 409  # date conflict -> rollback
    assert c.get("/notifications/unread-count", headers=owner_h).json() == {"unread": 1}


def test_catalog_sorting_and_pagination(client):
    c, _, _ = client
    (_, owner_h, _), (_, borrower_h, _), _ = people(c)
    cheap = make_item(c, owner_h, title="Cheap ruler set", deposit_kzt=0)
    mid = make_item(c, owner_h, title="Mid calculator", deposit_kzt=3000)
    pricey = make_item(c, owner_h, title="Pricey keyboard", deposit_kzt=20000, category="electronics")
    book(c, borrower_h, mid["id"])

    ids = lambda r: [i["id"] for i in r.json()]  # noqa: E731
    assert ids(c.get("/items", params={"sort": "deposit_asc"})) == [cheap["id"], mid["id"], pricey["id"]]
    assert ids(c.get("/items", params={"sort": "deposit_desc"})) == [pricey["id"], mid["id"], cheap["id"]]
    assert ids(c.get("/items", params={"sort": "popular"}))[0] == mid["id"]
    assert ids(c.get("/items", params={"sort": "newest"}))[0] == pricey["id"]
    assert c.get("/items", params={"sort": "rating"}).status_code == 200
    assert c.get("/items", params={"sort": "random"}).status_code == 422

    page1 = c.get("/items", params={"sort": "deposit_asc", "limit": 2})
    page2 = c.get("/items", params={"sort": "deposit_asc", "limit": 2, "offset": 2})
    assert page1.headers["x-total-count"] == "3"
    assert ids(page1) == [cheap["id"], mid["id"]] and ids(page2) == [pricey["id"]]
    filtered = c.get("/items", params={"category": "electronics", "limit": 1})
    assert filtered.headers["x-total-count"] == "1"
    assert c.get("/items", params={"limit": 0}).status_code == 422
    assert c.get("/items", params={"limit": 101}).status_code == 422


def test_overdue_and_days_left(client):
    c, factory, _ = client
    (_, owner_h, _), (_, borrower_h, _), _ = people(c)
    item = make_item(c, owner_h)
    bid = book(c, borrower_h, item["id"], 0, 3).json()["id"]
    assert c.get(f"/bookings/{bid}", headers=borrower_h).json()["days_left"] is None
    c.patch(f"/bookings/{bid}/status", json={"status": "approved"}, headers=owner_h)

    fresh = c.get(f"/bookings/{bid}", headers=borrower_h).json()
    assert fresh["is_overdue"] is False and fresh["days_left"] == 33

    # Simulate a loan that should have come back two days ago.
    with factory.begin() as session:
        booking = session.get(Booking, bid)
        booking.start_date = date.today() - timedelta(days=6)
        booking.end_date = date.today() - timedelta(days=2)
    late = c.get(f"/bookings/{bid}", headers=borrower_h).json()
    assert late["is_overdue"] is True and late["days_left"] == -2
    assert c.get("/stats/me", headers=borrower_h).json()["overdue"] == 1


def test_statistics_dashboard_and_personal_stats(client):
    c, factory, _ = client
    (owner_id, owner_h, _), (_, borrower_h, _), (_, outsider_h, _) = people(c)
    _, admin_h, _ = create_admin(c, factory)
    item = make_item(c, owner_h)
    make_item(c, owner_h, title="Football", category="sports", description="Size 5 match ball")
    bid = book(c, borrower_h, item["id"]).json()["id"]
    declined = book(c, outsider_h, item["id"], 10, 11).json()["id"]
    c.patch(f"/bookings/{declined}/status", json={"status": "rejected"}, headers=owner_h)
    c.patch(f"/bookings/{bid}/status", json={"status": "approved"}, headers=owner_h)
    c.patch(f"/bookings/{bid}/status", json={"status": "returned"}, headers=owner_h)
    c.post("/reviews", json={"booking_id": bid, "rating": 4, "comment": "Works well", "condition_on_return": "good"}, headers=borrower_h)
    c.put(f"/items/{item['id']}/favorite", headers=borrower_h)

    assert c.get("/stats/overview", headers=owner_h).status_code == 403
    assert c.get("/stats/overview").status_code == 401
    stats = c.get("/stats/overview", headers=admin_h).json()
    assert stats["users"] == 4 and stats["items"] == 2 and stats["bookings"] == 2
    assert stats["bookings_by_status"]["returned"] == 1 and stats["bookings_by_status"]["rejected"] == 1
    assert stats["approval_rate"] == 0.5
    assert stats["average_rating"] == 4.0 and stats["reviews"] == 1
    assert {row["key"] for row in stats["items_by_category"]} == {"calculators", "sports"}
    assert len(stats["bookings_per_week"]) == 8 and stats["bookings_per_week"][-1]["count"] == 2
    assert stats["top_lenders"] == [{"id": owner_id, "name": "Owner Student", "completed_loans": 1, "rating": 4.0}]

    mine = c.get("/stats/me", headers=owner_h).json()
    assert mine["items_listed"] == 2 and mine["times_lent"] == 1 and mine["rating"] == 4.0
    theirs = c.get("/stats/me", headers=borrower_h).json()
    assert theirs["times_borrowed"] == 1 and theirs["favorites"] == 1


def test_public_profile_hides_private_data(client):
    c, factory, _ = client
    (owner_id, owner_h, _), (_, borrower_h, _), _ = people(c)
    _, admin_h, _ = create_admin(c, factory)
    item = make_item(c, owner_h)
    bid = book(c, borrower_h, item["id"]).json()["id"]
    c.patch(f"/bookings/{bid}/status", json={"status": "approved"}, headers=owner_h)
    c.patch(f"/bookings/{bid}/status", json={"status": "returned"}, headers=owner_h)
    c.post("/reviews", json={"booking_id": bid, "rating": 5, "comment": "Super lender", "condition_on_return": "good"}, headers=borrower_h)

    profile = c.get(f"/users/{owner_id}/public")
    assert profile.status_code == 200
    assert profile.json() == {
        "id": owner_id, "name": "Owner Student", "rating": 5.0, "reviews_count": 1,
        "items_count": 1, "completed_loans": 1,
    }
    assert "email" not in profile.json() and "student_id" not in profile.json()
    assert [r["comment"] for r in c.get(f"/users/{owner_id}/reviews").json()] == ["Super lender"]
    assert c.get("/users/9999/public").status_code == 404

    c.patch(f"/users/{owner_id}", json={"is_active": False}, headers=admin_h)
    assert c.get(f"/users/{owner_id}/public").status_code == 404


def test_login_brute_force_is_rate_limited(client):
    c, _, _ = client
    register_and_login(c, "Target Student", "target@uni.edu.kz", "240100009")
    for _ in range(5):
        assert login_user(c, "target@uni.edu.kz", "WrongPassword1").status_code == 401
    blocked = login_user(c, "target@uni.edu.kz", "StudentPass123!")
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) > 0
    # Another account is not affected.
    register_and_login(c, "Other Student", "other@uni.edu.kz", "240100010")


def test_rate_limiter_window_expires_and_success_resets():
    now = [1000.0]
    limiter = LoginRateLimiter(max_failures=3, window=60, clock=lambda: now[0])
    key = ("1.2.3.4", "a@uni.edu.kz")
    for _ in range(3):
        assert limiter.retry_after(key) == 0
        limiter.record_failure(key)
    assert 0 < limiter.retry_after(key) <= 61
    now[0] += 61
    assert limiter.retry_after(key) == 0  # window passed
    limiter.record_failure(key)
    limiter.reset(key)
    assert limiter.retry_after(key) == 0
