import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import event, func, select
from sqlalchemy.exc import IntegrityError

from app.models import Booking, Item, Review, User
from app.schemas.review import ReviewCreate
from app.security import hash_password
from app.services.user_review_service import UserReviewService
from tests.conftest import create_admin, login_user, register_and_login, register_user, future_date


def setup_data(c):
    users = []
    for i in range(1, 4):
        uid, headers, _ = register_and_login(
            c,
            f"Student {i}",
            f"student{i}@uni.edu.kz",
            f"24010300{i}",
            "StudentPass123!",
        )
        users.append((uid, headers))
    payload = {
        "title": "Algorithms book",
        "description": "Textbook in good condition",
        "category": "textbooks",
        "condition": "good",
        "deposit_kzt": 5000,
    }
    r = c.post("/items", json=payload, headers=users[0][1])
    assert r.status_code == 201, r.text
    assert r.json()["owner_id"] == users[0][0]
    return users, r.json()["id"], payload


def booking_payload(item_id):
    return {
        "item_id": item_id,
        "start_date": future_date(0),
        "end_date": future_date(2),
        "purpose": "Preparing for final exam",
    }


def test_full_lifecycle_and_history(client):
    c, _, url = client
    ((a, a_hdr), (b, b_hdr), (_, other_hdr)), item, _ = setup_data(c)
    assert c.get("/docs").status_code == 200
    assert c.get("/openapi.json").status_code == 200

    payload = booking_payload(item)
    r = c.post("/bookings", json=payload, headers=b_hdr)
    assert r.status_code == 201, r.text
    bid = r.json()["id"]
    assert r.json()["borrower_id"] == b

    assert c.post("/bookings", json=payload, headers=b_hdr).status_code == 409

    review = {
        "booking_id": bid,
        "rating": 5,
        "comment": "Great exchange experience",
        "condition_on_return": "like_new",
    }
    assert c.post("/reviews", json=review, headers=b_hdr).status_code == 409

    path = f"/bookings/{bid}/status"
    assert c.patch(path, json={"status": "approved"}, headers=other_hdr).status_code == 403
    assert c.patch(path, json={"status": "approved"}, headers=a_hdr).status_code == 200
    assert c.get(f"/items/{item}").json()["is_available"] is False
    assert c.patch(f"/items/{item}", json={"is_available": True}, headers=a_hdr).status_code == 409
    assert c.patch(path, json={"status": "returned"}, headers=a_hdr).status_code == 200

    assert c.post("/reviews", json=review, headers=other_hdr).status_code == 403
    r = c.post("/reviews", json=review, headers=b_hdr)
    assert r.status_code == 201, r.text
    assert r.json()["item_id"] == item and r.json()["reviewer_id"] == b
    assert c.post("/reviews", json=review, headers=b_hdr).status_code == 409

    assert c.get(f"/users/{a}", headers=a_hdr).json()["rating"] == 5
    assert c.get(f"/users/{a}", headers=a_hdr).json()["reviews_count"] == 1
    assert c.get("/auth/me", headers=a_hdr).json()["rating"] == 5
    assert c.get(f"/items/{item}/reviews").json()[0]["booking_id"] == bid
    assert c.delete(f"/items/{item}", headers=a_hdr).status_code == 409

    # A fresh Python process reads PostgreSQL/SQLite rather than app memory.
    env = dict(os.environ, DATABASE_URL=url)
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            f"from app.database import SessionLocal; from app.models import Item; "
            f"s=SessionLocal(); print(s.get(Item,{item}).condition); s.close()",
        ],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.stdout.strip() == "like_new"


def test_validation_crud_filters_and_rollback(client):
    c, factory, _ = client
    ((a, a_hdr), (b, b_hdr), (_, other_hdr)), item, payload = setup_data(c)
    _, admin_hdr, _ = create_admin(c, factory)

    assert register_user(c, "Duplicate", "STUDENT1@uni.edu.kz", "240103099").status_code == 409
    assert register_user(c, "Duplicate", "new@uni.edu.kz", "240103001").status_code == 409
    assert c.patch(f"/users/{b}", json={"email": "student1@uni.edu.kz"}, headers=b_hdr).status_code == 409
    assert c.get(f"/users/{b}", headers=b_hdr).json()["email"] == "student2@uni.edu.kz"

    for path, data, hdrs in [
        (f"/users/{a}", {"email": None}, a_hdr),
        (f"/items/{item}", {"title": None}, a_hdr),
    ]:
        assert c.patch(path, json=data, headers=hdrs).status_code == 422

    assert c.patch(f"/users/{a}", json={"name": "Updated Student"}, headers=a_hdr).status_code == 200
    assert c.patch(f"/items/{item}", json={"title": "Updated book"}, headers=other_hdr).status_code == 403
    assert c.patch(f"/items/{item}", json={"title": "Updated book"}, headers=a_hdr).status_code == 200

    assert (
        c.get(
            "/items",
            params={"search": "Updated", "category": "textbooks", "available_only": True, "max_deposit": 5000},
        ).json()[0]["id"]
        == item
    )
    assert c.get("/items", params={"max_deposit": 1}).json() == []
    assert c.get("/items", params={"search": "%"}).json() == []
    assert c.post("/items", json=dict(payload, deposit_kzt=-1), headers=a_hdr).status_code == 422
    assert c.post("/bookings", json=booking_payload(item), headers=a_hdr).status_code == 400
    assert c.post("/bookings", json=dict(booking_payload(item), end_date=future_date(19)), headers=b_hdr).status_code == 422
    assert c.post("/bookings", json=dict(booking_payload(item), end_date=future_date(-11)), headers=b_hdr).status_code == 422
    assert c.delete(f"/items/{item}", headers=other_hdr).status_code == 403

    response = c.delete(f"/items/{item}", headers=a_hdr)
    assert response.status_code == 204 and response.content == b""
    assert c.get(f"/items/{item}").status_code == 404

    assert c.get("/users/999999", headers=admin_hdr).status_code == 404
    assert c.get("/bookings/999999", headers=admin_hdr).status_code == 404
    assert c.get("/items/999999/reviews").status_code == 404

    with factory() as session:
        assert session.get(Item, item) is None


def test_status_rules_and_multiple_approved(client):
    c, _, _ = client
    ((_, a_hdr), (b, b_hdr), (_, other_hdr)), item, _ = setup_data(c)
    bids = []
    for day in [1, 5, 9, 13]:
        data = dict(booking_payload(item), start_date=future_date(day - 1), end_date=future_date(day))
        r = c.post("/bookings", json=data, headers=b_hdr)
        assert r.status_code == 201
        bids.append(r.json()["id"])

    def change(bid, status_val, hdrs):
        return c.patch(f"/bookings/{bid}/status", json={"status": status_val}, headers=hdrs)

    assert change(bids[0], "cancelled", other_hdr).status_code == 403
    assert change(bids[0], "cancelled", b_hdr).status_code == 200
    assert change(bids[1], "rejected", a_hdr).status_code == 200
    assert change(bids[1], "approved", a_hdr).status_code == 409
    assert change(bids[2], "pending", a_hdr).status_code == 400
    assert change(bids[2], "returned", a_hdr).status_code == 409
    for bid in bids[2:]:
        assert change(bid, "approved", a_hdr).status_code == 200
    assert c.post("/bookings", json=booking_payload(item), headers=b_hdr).status_code == 409
    assert change(bids[2], "returned", a_hdr).status_code == 200
    assert c.get(f"/items/{item}").json()["is_available"] is False
    assert change(bids[3], "returned", a_hdr).status_code == 200
    assert c.get(f"/items/{item}").json()["is_available"] is True
    assert (
        len(
            c.get(
                "/bookings",
                params={"item_id": item, "borrower_id": b, "status_filter": "returned"},
                headers=b_hdr,
            ).json()
        )
        == 2
    )


@pytest.mark.skipif("TEST_DATABASE_URL" not in os.environ, reason="Row-lock concurrency requires PostgreSQL")
def test_concurrent_booking(client):
    c, _, _ = client
    ((_, _), (_, b_hdr), (_, other_hdr)), item, _ = setup_data(c)
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(
            pool.map(
                lambda hdrs: c.post("/bookings", json=booking_payload(item), headers=hdrs).status_code,
                [b_hdr, other_hdr],
            )
        )
    assert sorted(responses) == [201, 409]


def test_review_failure_rolls_back_related_changes(client):
    c, factory, _ = client
    ((a, a_hdr), (b, b_hdr), (_, _)), item, _ = setup_data(c)
    bid = c.post("/bookings", json=booking_payload(item), headers=b_hdr).json()["id"]
    for status_val in ["approved", "returned"]:
        assert c.patch(f"/bookings/{bid}/status", json={"status": status_val}, headers=a_hdr).status_code == 200
    payload = ReviewCreate(booking_id=bid, rating=5, comment="Excellent exchange", condition_on_return="fair")
    with factory() as session:
        borrower = session.get(User, b)

        def fail_flush(*_):
            raise RuntimeError("Simulated database failure")

        event.listen(session, "before_flush", fail_flush)
        with pytest.raises(RuntimeError):
            UserReviewService.create_review(session, payload, borrower)
        event.remove(session, "before_flush", fail_flush)
        assert session.scalar(select(func.count(Review.id))) == 0
        assert session.get(Item, item).condition == "good"
        # The rolled-back session can be used again.
        UserReviewService.create_review(session, payload, borrower)
    assert c.get(f"/users/{a}", headers=a_hdr).json()["reviews_count"] == 1


def test_seed_script_is_idempotent_and_creates_working_accounts(client):
    c, _, url = client
    root = Path(__file__).resolve().parents[1]
    env = dict(os.environ, DATABASE_URL=url)

    for _ in range(2):
        subprocess.run([sys.executable, "-m", "scripts.seed"], cwd=root, env=env, check=True)

    admin_login = login_user(c, "admin@uni.edu.kz", "AdminPass123!")
    assert admin_login.status_code == 200, admin_login.text
    assert admin_login.json()["user"]["role"] == "admin"

    student_login = login_user(c, "alikhan@uni.edu.kz", "StudentPass123!")
    assert student_login.status_code == 200, student_login.text
    assert student_login.json()["user"]["role"] == "user"

    users = c.get("/users", headers={"Authorization": f"Bearer {admin_login.json()['access_token']}"}).json()
    assert len(users) == 4
    items = c.get("/items").json()
    assert len(items) == 10
    # The demo history is created once: overdue loan, reviews, chat and notifications.
    admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}
    stats = c.get("/stats/overview", headers=admin_headers).json()
    assert stats["bookings"] == 11 and stats["overdue"] == 1 and stats["reviews"] == 5
    student_headers = {"Authorization": f"Bearer {student_login.json()['access_token']}"}
    assert c.get("/notifications/unread-count", headers=student_headers).json()["unread"] == 4


@pytest.mark.skipif("TEST_DATABASE_URL" not in os.environ, reason="PostgreSQL constraints")
def test_database_constraints(client):
    c, factory, _ = client
    ((_, _), (b, _), (_, _)), item, _ = setup_data(c)
    valid_hash = hash_password("ValidPass123!")
    with factory() as session:
        for invalid in [
            User(name="Invalid Student", email="invalid@uni.edu.kz", student_id="abcdefghi", password_hash=valid_hash),
            User(name="Bad Role", email="badrole@uni.edu.kz", student_id="240103111", password_hash=valid_hash, role="superadmin"),
            User(name="Empty Hash", email="emptyhash@uni.edu.kz", student_id="240103112", password_hash=""),
            Booking(
                item_id=item,
                borrower_id=b,
                start_date=date.fromisoformat(future_date(0)),
                end_date=date.fromisoformat(future_date(29)),
                purpose="Too long booking",
            ),
            Item(
                title="Orphaned item",
                description="No existing owner here",
                category="textbooks",
                condition="good",
                owner_id=999999,
            ),
        ]:
            session.add(invalid)
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()
