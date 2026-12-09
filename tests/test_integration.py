"""Assignment 8: full-stack integration, deployment configuration and bug fixes."""
from datetime import date, timedelta

import pytest

from app.database import get_db, normalize_database_url
from app.main import app
from app.security import DEFAULT_JWT_SECRET_KEY, get_jwt_secret_key
from tests.conftest import create_admin, future_date, register_and_login

FRONTEND_ORIGIN = "https://campus-share-web.onrender.com"


def make_item(c, headers, **overrides):
    payload = {
        "title": "Graphing calculator",
        "description": "TI-84 Plus, works perfectly",
        "category": "calculators",
        "condition": "good",
        "deposit_kzt": 2000,
    }
    payload.update(overrides)
    return c.post("/items", json=payload, headers=headers)


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("postgres://u:p@host:5432/db", "postgresql+psycopg://u:p@host:5432/db"),
        ("postgresql://u:p@host/db?sslmode=require", "postgresql+psycopg://u:p@host/db?sslmode=require"),
        ("postgresql+psycopg://u:p@host/db", "postgresql+psycopg://u:p@host/db"),
        ("sqlite:///./local.db", "sqlite:///./local.db"),
    ],
)
def test_database_url_from_hosting_provider_is_normalized(raw, expected):
    assert normalize_database_url(raw) == expected


def test_production_refuses_default_jwt_secret(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("JWT_SECRET_KEY", DEFAULT_JWT_SECRET_KEY)
    with pytest.raises(RuntimeError):
        get_jwt_secret_key()
    monkeypatch.setenv("JWT_SECRET_KEY", "x" * 48)
    assert get_jwt_secret_key() == "x" * 48


def test_health_cors_and_frontend_are_served(client):
    c, _, _ = client
    assert c.get("/health").json() == {"status": "ok", "database": "ok"}

    preflight = c.options(
        "/auth/login",
        headers={
            "Origin": FRONTEND_ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] in ("*", FRONTEND_ORIGIN)
    assert "authorization" in preflight.headers["access-control-allow-headers"].lower()

    response = c.get("/items", headers={"Origin": FRONTEND_ORIGIN})
    assert response.headers["access-control-allow-origin"] in ("*", FRONTEND_ORIGIN)

    page = c.get("/app/")
    assert page.status_code == 200
    assert "CampusShare" in page.text
    assert c.get("/app/js/api.js").status_code == 200


def test_unexpected_server_error_returns_json_with_cors_headers(client):
    c, _, _ = client

    def broken_db():
        raise RuntimeError("database is down")
        yield  # pragma: no cover

    app.dependency_overrides[get_db] = broken_db
    response = c.get("/items", headers={"Origin": FRONTEND_ORIGIN})
    assert response.status_code == 500
    assert response.json()["detail"].startswith("Internal server error")
    assert "access-control-allow-origin" in response.headers


def test_frontend_fields_owner_filter_and_booking_flow(client):
    c, _, _ = client
    owner_id, owner_hdr, _ = register_and_login(c, "Owner Student", "owner@uni.edu.kz", "240103201")
    borrower_id, borrower_hdr, _ = register_and_login(c, "Borrower Student", "borrower@uni.edu.kz", "240103202")

    item = make_item(c, owner_hdr).json()
    assert item["owner_name"] == "Owner Student"
    assert item["owner_rating"] == 0 and item["owner_reviews_count"] == 0
    make_item(c, borrower_hdr, title="Borrower guitar", category="musical_instruments")

    mine = c.get("/items", params={"owner_id": owner_id}).json()
    assert [i["id"] for i in mine] == [item["id"]]

    booking = c.post(
        "/bookings",
        json={"item_id": item["id"], "start_date": future_date(0), "end_date": future_date(2), "purpose": "Calculus exam"},
        headers=borrower_hdr,
    ).json()
    assert booking["item_title"] == "Graphing calculator"
    assert booking["item_owner_id"] == owner_id
    assert booking["item_owner_name"] == "Owner Student"
    assert booking["borrower_name"] == "Borrower Student"
    assert booking["has_review"] is False

    for new_status in ("approved", "returned"):
        r = c.patch(f"/bookings/{booking['id']}/status", json={"status": new_status}, headers=owner_hdr)
        assert r.status_code == 200, r.text
    review = c.post(
        "/reviews",
        json={"booking_id": booking["id"], "rating": 4, "comment": "  Works great  ", "condition_on_return": "good"},
        headers=borrower_hdr,
    ).json()
    assert review["reviewer_name"] == "Borrower Student"
    assert review["comment"] == "Works great"
    assert c.get(f"/bookings/{booking['id']}", headers=borrower_hdr).json()["has_review"] is True
    refreshed = c.get(f"/items/{item['id']}").json()
    assert refreshed["owner_rating"] == 4 and refreshed["owner_reviews_count"] == 1


def test_bug_fixes_past_dates_blank_text_and_admin_self_demotion(client):
    c, factory, _ = client
    _, owner_hdr, _ = register_and_login(c, "Owner Student", "owner@uni.edu.kz", "240103201")
    _, borrower_hdr, _ = register_and_login(c, "Borrower Student", "borrower@uni.edu.kz", "240103202")
    item_id = make_item(c, owner_hdr).json()["id"]

    yesterday = (date.today() - timedelta(days=1)).isoformat()
    past = c.post(
        "/bookings",
        json={"item_id": item_id, "start_date": yesterday, "end_date": future_date(0), "purpose": "Exam preparation"},
        headers=borrower_hdr,
    )
    assert past.status_code == 422
    assert "past" in past.text

    assert make_item(c, owner_hdr, title="     ").status_code == 422
    assert c.post(
        "/auth/register",
        json={"name": "   ", "email": "blank@uni.edu.kz", "student_id": "240103299", "password": "StudentPass123!"},
    ).status_code == 422

    admin_id, admin_hdr, _ = create_admin(c, factory)
    r = c.patch(f"/users/{admin_id}", json={"role": "user"}, headers=admin_hdr)
    assert r.status_code == 400
    assert c.get("/auth/me", headers=admin_hdr).json()["role"] == "admin"
    assert c.patch(f"/users/{admin_id}", json={"name": "Chief Admin"}, headers=admin_hdr).status_code == 200
