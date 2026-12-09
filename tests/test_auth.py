import os
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

import jwt
from sqlalchemy import create_engine, text

from app.models import User
from app.security import create_access_token, get_jwt_algorithm, verify_password
from tests.conftest import (
    future_date,
    auth_headers,
    create_admin,
    login_user,
    register_and_login,
    register_user,
)


def test_register_hashes_password_and_validates_input(client):
    c, factory, _ = client

    # Attempt privilege escalation via extra role field; must still register as 'user'.
    response = c.post(
        "/auth/register",
        json={
            "name": "Aruzhan Sadykova",
            "email": "ARUZHAN@uni.edu.kz",
            "student_id": "240103050",
            "password": "MySecretPassword1!",
            "role": "admin",
        },
    )
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["email"] == "aruzhan@uni.edu.kz"
    assert data["role"] == "user"
    assert data["is_active"] is True
    assert "password" not in data
    assert "password_hash" not in data

    # Verify bcrypt hash in database, never plain text.
    with factory() as session:
        db_user = session.get(User, data["id"])
        assert db_user is not None
        assert db_user.password_hash != "MySecretPassword1!"
        assert db_user.password_hash.startswith("$2")
        assert verify_password("MySecretPassword1!", db_user.password_hash) is True
        assert verify_password("WrongPassword1!", db_user.password_hash) is False

    # Pydantic validation errors.
    for bad_payload in [
        {"name": "Short Pw", "email": "short@uni.edu.kz", "student_id": "240103051", "password": "1234567"},
        {"name": "Blank Pw", "email": "blank@uni.edu.kz", "student_id": "240103052", "password": "        "},
        {"name": "Long Pw", "email": "long@uni.edu.kz", "student_id": "240103053", "password": "a" * 73},
        {"name": "Bad Email", "email": "not-an-email", "student_id": "240103054", "password": "StrongPassword1!"},
        {"name": "Bad SID", "email": "sid@uni.edu.kz", "student_id": "12345", "password": "StrongPassword1!"},
    ]:
        r = c.post("/auth/register", json=bad_payload)
        assert r.status_code == 422, (bad_payload, r.text)


def test_duplicate_registration_rejected(client):
    c, _, _ = client
    r1 = register_user(c, "First User", "dup@uni.edu.kz", "240103060", "StrongPass123!")
    assert r1.status_code == 201

    # Duplicate email (case-insensitive)
    r_dup_email = register_user(c, "Second User", "DUP@uni.edu.kz", "240103061", "StrongPass123!")
    assert r_dup_email.status_code == 409

    # Duplicate student_id
    r_dup_sid = register_user(c, "Third User", "other@uni.edu.kz", "240103060", "StrongPass123!")
    assert r_dup_sid.status_code == 409


def test_login_valid_and_invalid_credentials(client):
    c, factory, _ = client
    uid, _, _ = register_and_login(c, "Login Student", "login@uni.edu.kz", "240103070", "CorrectPass123!")

    # Case-insensitive email login succeeds and returns JWT Bearer token.
    ok = login_user(c, "LOGIN@uni.edu.kz", "CorrectPass123!")
    assert ok.status_code == 200, ok.text
    body = ok.json()
    assert body["token_type"] == "bearer"
    assert isinstance(body["access_token"], str) and len(body["access_token"]) > 20
    assert body["expires_in"] > 0
    assert body["user"]["id"] == uid
    assert "password_hash" not in body["user"]

    # Wrong password -> 401
    wrong_pw = login_user(c, "login@uni.edu.kz", "WrongPass123!")
    assert wrong_pw.status_code == 401
    assert wrong_pw.headers.get("www-authenticate") == "Bearer"

    # Unknown user -> 401
    unknown = login_user(c, "nobody@uni.edu.kz", "CorrectPass123!")
    assert unknown.status_code == 401
    assert unknown.headers.get("www-authenticate") == "Bearer"

    # Inactive user cannot log in or use an existing token -> 403
    with factory.begin() as session:
        user = session.get(User, uid)
        user.is_active = False
    inactive_login = login_user(c, "login@uni.edu.kz", "CorrectPass123!")
    assert inactive_login.status_code == 403
    inactive_me = c.get("/auth/me", headers=auth_headers(body["access_token"]))
    assert inactive_me.status_code == 403


def test_protected_endpoints_require_valid_jwt_token(client):
    c, factory, _ = client
    uid, headers, token = register_and_login(c, "Owner Student", "owner@uni.edu.kz", "240103071")
    item_res = c.post(
        "/items",
        json={
            "title": "Scientific Calculator",
            "description": "Casio FX-991EX in mint condition",
            "category": "calculators",
            "condition": "like_new",
            "deposit_kzt": 2000,
        },
        headers=headers,
    )
    assert item_res.status_code == 201
    item_id = item_res.json()["id"]

    # Public routes work without authentication.
    assert c.get("/").status_code == 200
    assert c.get("/items").status_code == 200
    assert c.get(f"/items/{item_id}").status_code == 200
    assert c.get(f"/items/{item_id}/reviews").status_code == 200

    # Protected routes reject unauthenticated requests with 401.
    protected_calls = [
        ("GET", "/auth/me", None),
        ("POST", "/items", {"title": "New Book", "description": "Valid description here", "category": "textbooks", "condition": "good", "deposit_kzt": 0}),
        ("PATCH", f"/items/{item_id}", {"title": "Changed"}),
        ("DELETE", f"/items/{item_id}", None),
        ("GET", "/bookings", None),
        ("GET", "/bookings/1", None),
        ("POST", "/bookings", {"item_id": item_id, "start_date": future_date(0), "end_date": future_date(1), "purpose": "Exam preparation"}),
        ("PATCH", "/bookings/1/status", {"status": "approved"}),
        ("POST", "/reviews", {"booking_id": 1, "rating": 5, "comment": "Great condition", "condition_on_return": "good"}),
        ("GET", "/users", None),
        ("GET", f"/users/{uid}", None),
        ("POST", "/users", {"name": "New User", "email": "nu@uni.edu.kz", "student_id": "240103098", "password": "Password123!"}),
        ("PATCH", f"/users/{uid}", {"name": "Updated Name"}),
        ("DELETE", f"/users/{uid}", None),
    ]
    for method, path, body in protected_calls:
        res = c.request(method, path, json=body)
        assert res.status_code == 401, (method, path, res.status_code, res.text)
        assert res.headers.get("www-authenticate") == "Bearer"

    # Malformed / tampered / wrong-secret / expired tokens all return 401.
    expired_token, _ = create_access_token(
        subject=str(uid),
        role="user",
        email="owner@uni.edu.kz",
        expires_delta=timedelta(seconds=-10),
    )
    wrong_secret_token = jwt.encode(
        {"sub": str(uid), "exp": 9999999999},
        "completely-different-secret-key-at-least-32-bytes",
        algorithm=get_jwt_algorithm(),
    )
    bad_headers_list = [
        {"Authorization": "Basic dXNlcjpwYXNz"},
        {"Authorization": "Bearer not.a.valid.jwt"},
        {"Authorization": f"Bearer {token}tampered"},
        {"Authorization": f"Bearer {wrong_secret_token}"},
        {"Authorization": f"Bearer {expired_token}"},
    ]
    for bad_headers in bad_headers_list:
        r = c.get("/auth/me", headers=bad_headers)
        assert r.status_code == 401, (bad_headers, r.status_code, r.text)

    # Valid token accesses /auth/me successfully.
    me = c.get("/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["id"] == uid
    assert me.json()["email"] == "owner@uni.edu.kz"

    # Token for deleted user returns 401.
    del_uid, del_headers, _ = register_and_login(c, "Temp User", "temp@uni.edu.kz", "240103079")
    with factory.begin() as session:
        session.delete(session.get(User, del_uid))
    assert c.get("/auth/me", headers=del_headers).status_code == 401


def test_role_based_access_control(client):
    c, factory, _ = client
    admin_id, admin_headers, _ = create_admin(c, factory)
    user_id, user_headers, _ = register_and_login(c, "Regular Student", "regular@uni.edu.kz", "240103080")
    other_id, other_headers, _ = register_and_login(c, "Other Student", "other@uni.edu.kz", "240103081")

    # Regular user cannot call admin-only user management endpoints.
    assert c.get("/users", headers=user_headers).status_code == 403
    assert (
        c.post(
            "/users",
            json={
                "name": "Unauthorized Create",
                "email": "unauth@uni.edu.kz",
                "student_id": "240103082",
                "password": "Password123!",
                "role": "admin",
            },
            headers=user_headers,
        ).status_code
        == 403
    )
    assert c.delete(f"/users/{other_id}", headers=user_headers).status_code == 403

    # Regular user cannot self-escalate role or deactivate self.
    assert c.patch(f"/users/{user_id}", json={"role": "admin"}, headers=user_headers).status_code == 403
    assert c.patch(f"/users/{user_id}", json={"is_active": False}, headers=user_headers).status_code == 403

    # Admin can list users, inspect any profile, and create new users (including admins).
    all_users = c.get("/users", headers=admin_headers)
    assert all_users.status_code == 200
    assert len(all_users.json()) == 3
    assert c.get(f"/users/{user_id}", headers=admin_headers).status_code == 200

    created = c.post(
        "/users",
        json={
            "name": "Second Admin",
            "email": "admin2@uni.edu.kz",
            "student_id": "240103083",
            "password": "Admin2Password!",
            "role": "admin",
        },
        headers=admin_headers,
    )
    assert created.status_code == 201, created.text
    created_id = created.json()["id"]
    assert created.json()["role"] == "admin"

    # Newly created admin can log in and list users.
    admin2_token = login_user(c, "admin2@uni.edu.kz", "Admin2Password!").json()["access_token"]
    assert c.get("/users", headers=auth_headers(admin2_token)).status_code == 200

    # Admin can promote/demote another user and moderate any item.
    item_id = c.post(
        "/items",
        json={
            "title": "Acoustic Guitar",
            "description": "Yamaha F310 acoustic guitar with case",
            "category": "musical_instruments",
            "condition": "good",
            "deposit_kzt": 15000,
        },
        headers=user_headers,
    ).json()["id"]

    # Another regular user cannot edit/delete user_id's item, but admin can.
    assert c.patch(f"/items/{item_id}", json={"title": "Hacked Title"}, headers=other_headers).status_code == 403
    assert c.delete(f"/items/{item_id}", headers=other_headers).status_code == 403
    assert c.patch(f"/items/{item_id}", json={"title": "Moderated Guitar"}, headers=admin_headers).status_code == 200

    # Admin cannot delete user who still owns items (409), nor self-delete/self-deactivate (400).
    assert c.delete(f"/users/{user_id}", headers=admin_headers).status_code == 409
    assert c.delete(f"/users/{admin_id}", headers=admin_headers).status_code == 400
    assert c.patch(f"/users/{admin_id}", json={"is_active": False}, headers=admin_headers).status_code == 400

    # Admin can delete item without booking history and then delete unused user.
    assert c.delete(f"/items/{item_id}", headers=admin_headers).status_code == 204
    assert c.delete(f"/users/{created_id}", headers=admin_headers).status_code == 204
    assert c.get(f"/users/{created_id}", headers=admin_headers).status_code == 404


def test_resource_ownership_and_password_change(client):
    c, factory, _ = client
    _, admin_headers, _ = create_admin(c, factory)
    owner_id, owner_headers, _ = register_and_login(c, "Owner User", "o1@uni.edu.kz", "240103090", "OwnerPass123!")
    borrower_id, borrower_headers, _ = register_and_login(c, "Borrower User", "b1@uni.edu.kz", "240103091", "BorrowPass123!")
    outsider_id, outsider_headers, _ = register_and_login(c, "Outsider User", "x1@uni.edu.kz", "240103092", "OutPass123!")

    # Profile privacy: users can access/edit only their own profile.
    assert c.get(f"/users/{owner_id}", headers=owner_headers).status_code == 200
    assert c.get(f"/users/{owner_id}", headers=outsider_headers).status_code == 403
    assert c.patch(f"/users/{owner_id}", json={"name": "Hijacked"}, headers=outsider_headers).status_code == 403

    # Self password update re-hashes password cleanly.
    pw_update = c.patch(f"/users/{owner_id}", json={"password": "NewOwnerPass456!"}, headers=owner_headers)
    assert pw_update.status_code == 200
    assert login_user(c, "o1@uni.edu.kz", "OwnerPass123!").status_code == 401
    new_owner_token = login_user(c, "o1@uni.edu.kz", "NewOwnerPass456!").json()["access_token"]
    owner_headers = auth_headers(new_owner_token)

    # Booking visibility: borrower, owner, and admin can see it; outsider gets 403 / empty list.
    item_id = c.post(
        "/items",
        json={
            "title": "Linear Algebra Textbook",
            "description": "Gilbert Strang 5th edition hardcover",
            "category": "textbooks",
            "condition": "good",
            "deposit_kzt": 3000,
        },
        headers=owner_headers,
    ).json()["id"]
    booking_id = c.post(
        "/bookings",
        json={
            "item_id": item_id,
            "start_date": future_date(0),
            "end_date": future_date(3),
            "purpose": "Midterm exam study",
        },
        headers=borrower_headers,
    ).json()["id"]

    assert len(c.get("/bookings", headers=borrower_headers).json()) == 1
    assert len(c.get("/bookings", headers=owner_headers).json()) == 1
    assert len(c.get("/bookings", headers=admin_headers).json()) == 1
    assert c.get("/bookings", headers=outsider_headers).json() == []

    assert c.get(f"/bookings/{booking_id}", headers=borrower_headers).status_code == 200
    assert c.get(f"/bookings/{booking_id}", headers=owner_headers).status_code == 200
    assert c.get(f"/bookings/{booking_id}", headers=admin_headers).status_code == 200
    assert c.get(f"/bookings/{booking_id}", headers=outsider_headers).status_code == 403

    # Borrower cannot approve; owner cannot cancel; outsider cannot do either.
    assert c.patch(f"/bookings/{booking_id}/status", json={"status": "approved"}, headers=borrower_headers).status_code == 403
    assert c.patch(f"/bookings/{booking_id}/status", json={"status": "cancelled"}, headers=owner_headers).status_code == 403
    assert c.patch(f"/bookings/{booking_id}/status", json={"status": "approved"}, headers=outsider_headers).status_code == 403

    # Admin can approve and return on behalf of moderation.
    assert c.patch(f"/bookings/{booking_id}/status", json={"status": "approved"}, headers=admin_headers).status_code == 200
    assert c.patch(f"/bookings/{booking_id}/status", json={"status": "returned"}, headers=admin_headers).status_code == 200

    # Only borrower can submit a review (even owner or outsider gets 403).
    review_body = {
        "booking_id": booking_id,
        "rating": 5,
        "comment": "Very helpful and responsive owner",
        "condition_on_return": "good",
    }
    assert c.post("/reviews", json=review_body, headers=owner_headers).status_code == 403
    assert c.post("/reviews", json=review_body, headers=outsider_headers).status_code == 403
    assert c.post("/reviews", json=review_body, headers=borrower_headers).status_code == 201


def test_alembic_incremental_migration_and_downgrade(tmp_path):
    """Verify upgrading from initial Assignment 6 schema with existing data and downgrading cleanly."""
    url = f"sqlite:///{tmp_path / 'migration_check.db'}"
    root = Path(__file__).resolve().parents[1]
    env = dict(os.environ, DATABASE_URL=url)

    # 1. Upgrade to initial schema (Assignment 6).
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "9916ce251f77"], cwd=root, env=env, check=True)

    # 2. Insert a legacy user row before auth columns existed.
    engine = create_engine(url)
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO users (name, email, student_id) VALUES ('Legacy User', 'legacy@uni.edu.kz', '240103999')")
        )

    # 3. Upgrade to head (adds password_hash, role, is_active + constraints).
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=root, env=env, check=True)

    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT email, password_hash, role, is_active FROM users WHERE student_id = '240103999'")
        ).one()
        assert row.email == "legacy@uni.edu.kz"
        assert row.password_hash == "!"
        assert row.role == "user"
        assert bool(row.is_active) is True
        # Sentinel hash must never authenticate any password.
        assert verify_password("!", row.password_hash) is False
        assert verify_password("", row.password_hash) is False

    engine.dispose()

    # 4. Downgrade all the way to base and re-upgrade to head cleanly.
    subprocess.run([sys.executable, "-m", "alembic", "downgrade", "base"], cwd=root, env=env, check=True)
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=root, env=env, check=True)
