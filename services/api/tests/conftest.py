import contextlib
import os

os.environ.setdefault(
    "JWT_SECRET", "test-secret-must-be-at-least-32-bytes-long-for-security-tests"
)
os.environ.setdefault(
    "DATABASE_URL", "postgresql+psycopg2://postgres:postgres@localhost:5432/bdm_test"
)

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.clock import reset_clock
from app.db import get_session_factory
from app.main import app


@pytest.fixture(autouse=True)
def clean_clock():
    reset_clock()
    yield
    reset_clock()


@pytest.fixture(autouse=True)
def clean_db():
    with contextlib.suppress(SQLAlchemyError):
        factory = get_session_factory()
        with factory() as session:
            session.execute(
                text(
                    "TRUNCATE TABLE brief_applications, briefs, register_attempts, "
                    "login_attempts, sessions, users CASCADE;"
                )
            )
            session.commit()
    yield
    with contextlib.suppress(SQLAlchemyError):
        factory = get_session_factory()
        with factory() as session:
            session.execute(
                text(
                    "TRUNCATE TABLE brief_applications, briefs, register_attempts, "
                    "login_attempts, sessions, users CASCADE;"
                )
            )
            session.commit()


@pytest.fixture
def db_session():
    factory = get_session_factory()
    session: Session = factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client():
    return TestClient(app, base_url="https://testserver")


# --- Spec 0009: logged-in actors for brief tests --------------------------------


class Actor:
    """A logged-in user with its own cookie jar."""

    def __init__(self, client: TestClient, user_id: str, email: str, role: str):
        self.client = client
        self.id = user_id
        self.email = email
        self.role = role

    def relogin(self) -> None:
        """Open a fresh session at the current (possibly shifted) server clock."""
        self.client.cookies.clear()
        resp = self.client.post(
            "/api/auth/login", json={"email": self.email, "password": "validPass123"}
        )
        assert resp.status_code == 200, resp.text


def make_actor(email: str, role: str) -> Actor:
    from app.admin import grant_admin

    reg_role = "brand" if role == "admin" else role
    c = TestClient(app, base_url="https://testserver")
    resp = c.post(
        "/api/auth/register",
        json={"email": email, "password": "validPass123", "role": reg_role},
    )
    assert resp.status_code == 201, resp.text
    user_id = resp.json()["user"]["id"]
    if role == "admin":
        assert grant_admin(email)
    return Actor(c, user_id, email, role)


@pytest.fixture
def brand(fixed_now) -> Actor:
    return make_actor("marka-a@ornek.com", "brand")


@pytest.fixture
def brand_b(fixed_now) -> Actor:
    return make_actor("marka-b@ornek.com", "brand")


@pytest.fixture
def creator(fixed_now) -> Actor:
    return make_actor("deniz.creator@ornek.com", "creator")


@pytest.fixture
def creator_b(fixed_now) -> Actor:
    return make_actor("ayse.creator@ornek.com", "creator")


@pytest.fixture
def admin(fixed_now) -> Actor:
    return make_actor("yonetici@ornek.com", "admin")


@pytest.fixture
def fixed_now():
    """Freeze the server clock (spec 0009: time-shifted rules).

    The frozen instant lies 400 days before real time: PyJWT rejects an `iat` that is
    ahead of real time, so tests may shift the clock forward by up to 400 days and
    log in again without minting future-dated tokens.
    """
    from datetime import UTC, datetime, timedelta

    from app.clock import set_clock

    now = datetime.now(UTC).replace(second=0, microsecond=0) - timedelta(days=400)
    set_clock(now)
    return now


def iso(dt) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def valid_brief_body(now, **overrides):
    from datetime import timedelta

    body = {
        "title": "Kış koleksiyonu için dikey tanıtım",
        "description": "Yeni kış koleksiyonunu tanıtan doğal ışıkta dikey video.",
        "category": "fashion",
        "budgetCents": 1_800_000,
        "deadline": iso(now + timedelta(days=14)),
        "guidelines": ["İlk 3 saniyede ürünü gösterin"],
    }
    body.update(overrides)
    return body
