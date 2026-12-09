import os
import subprocess
import sys
from pathlib import Path

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

# TEST_DATABASE_URL must identify an empty, disposable PostgreSQL test database.
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault(
    "JWT_SECRET_KEY",
    "test-jwt-secret-key-for-campus-share-suite-min-32-bytes",
)

from app.database import get_db
from app.main import app
from app.models import User
from app.rate_limit import login_limiter
from app.security import hash_password


@pytest.fixture
def client(tmp_path):
    url = os.environ.get("TEST_DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    root = Path(__file__).resolve().parents[1]
    env = dict(os.environ, DATABASE_URL=url)
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=root, env=env, check=True)
    engine = create_engine(url)
    if engine.dialect.name == "sqlite":

        @event.listens_for(engine, "connect")
        def foreign_keys(conn, _):
            conn.execute("PRAGMA foreign_keys=ON")

    factory = sessionmaker(engine, expire_on_commit=False)

    def dependency():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = dependency
    login_limiter.reset()  # the brute-force counter is process-wide; start each test clean
    with TestClient(app) as test_client:
        yield test_client, factory, url
    app.dependency_overrides.clear()
    engine.dispose()
    if "TEST_DATABASE_URL" in os.environ:
        subprocess.run([sys.executable, "-m", "alembic", "downgrade", "base"], cwd=root, env=env, check=True)


def auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def register_user(
    c: TestClient,
    name: str,
    email: str,
    student_id: str,
    password: str = "StudentPass123!",
):
    return c.post(
        "/auth/register",
        json={
            "name": name,
            "email": email,
            "student_id": student_id,
            "password": password,
        },
    )


def login_user(c: TestClient, email: str, password: str = "StudentPass123!"):
    return c.post("/auth/login", json={"email": email, "password": password})


def register_and_login(
    c: TestClient,
    name: str,
    email: str,
    student_id: str,
    password: str = "StudentPass123!",
):
    reg = register_user(c, name, email, student_id, password)
    assert reg.status_code == 201, reg.text
    login = login_user(c, email, password)
    assert login.status_code == 200, login.text
    body = login.json()
    return reg.json()["id"], auth_headers(body["access_token"]), body["access_token"]


def create_admin(
    c: TestClient,
    factory,
    name: str = "Campus Admin",
    email: str = "admin@uni.edu.kz",
    student_id: str = "240103000",
    password: str = "AdminPass123!",
):
    with factory.begin() as session:
        admin = User(
            name=name,
            email=email.lower(),
            student_id=student_id,
            password_hash=hash_password(password),
            role="admin",
            is_active=True,
        )
        session.add(admin)
        session.flush()
        admin_id = admin.id
    login = login_user(c, email, password)
    assert login.status_code == 200, login.text
    token = login.json()["access_token"]
    return admin_id, auth_headers(token), token


# Bookings in the past are rejected by the API, so tests use dates relative to today
# instead of hard-coded calendar dates (which silently expire).
BOOKING_BASE_DATE = date.today() + timedelta(days=30)


def future_date(offset_days: int = 0) -> str:
    return (BOOKING_BASE_DATE + timedelta(days=offset_days)).isoformat()
