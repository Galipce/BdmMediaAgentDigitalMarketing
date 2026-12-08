import contextlib
import os

os.environ.setdefault(
    "JWT_SECRET", "test-secret-must-be-at-least-32-bytes-long-for-security-tests"
)
os.environ.setdefault(
    "DATABASE_URL", "postgresql+psycopg2://postgres:postgres@localhost:5432/bdm_test"
)
# spec 0010 parks the brief endpoints (plan R-3); the 0009 brief tests run them with the flag on
os.environ.setdefault("BRIEFS_ENABLED", "1")

from typing import Any

import pytest
from fastapi import FastAPI, Request, Response
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.clock import now_utc, reset_clock
from app.config import ACCESS_TOKEN_EXPIRE_MINUTES, REFRESH_TOKEN_EXPIRE_DAYS
from app.db import get_session_factory
from app.main import app
from app.models import Organization, OrgMember, User
from app.org_state import user_payload
from app.passwords import hash_password
from app.sessions import create_session
from app.tokens import create_access_token

TABLES = (
    "workspace_members, workspaces, org_members, organizations, brief_applications, briefs, "
    "register_attempts, login_attempts, sessions, users"
)


# --- Spec 0010 plan R-2: user creation for tests -------------------------------------------------------
# Open registration is closed (spec 0010 R-1). The 0008/0009 tests that created their user with
# POST /api/auth/register keep every line: their client talks to this seed app, which answers that one
# path the way the closed endpoint did (a new account, its session and cookies, 201) and passes every
# other path to the real app. Tests of the real behaviour use `api_client` (the production app alone).


def create_user(email: str, password: str, role: str = "creator", *, must_change: bool = False) -> User:
    factory = get_session_factory()
    with factory() as db:
        now = now_utc()
        user = User(
            email=email.strip().lower(),
            password_hash=hash_password(password),
            role=role,
            must_change_password=must_change,
            created_at=now,
            updated_at=now,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        db.expunge(user)
        return user


seed_app = FastAPI()


@seed_app.post("/api/auth/register", status_code=201)
async def seed_register(request: Request, response: Response) -> dict[str, Any]:
    body = await request.json()
    user = create_user(body["email"], body["password"], body.get("role") or "creator")
    factory = get_session_factory()
    with factory() as db:
        user = db.get(User, user.id)
        assert user is not None
        session, raw_refresh = create_session(db, user, now_utc())
        access_token = create_access_token(
            user_id=str(user.id),
            email=str(user.email),
            role=str(user.role),
            session_id=str(session.id),
            exp_minutes=ACCESS_TOKEN_EXPIRE_MINUTES,
        )
        max_age = REFRESH_TOKEN_EXPIRE_DAYS * 24 * 3600
        response.set_cookie("access_token", access_token, max_age=max_age, path="/",
                            httponly=True, secure=True, samesite="strict")
        response.set_cookie("refresh_token", raw_refresh, max_age=max_age, path="/api/auth",
                            httponly=True, secure=True, samesite="strict")
        return {"user": user_payload(db, user)}


seed_app.mount("/", app)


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
            session.execute(text(f"TRUNCATE TABLE {TABLES} CASCADE;"))
            session.commit()
    yield
    with contextlib.suppress(SQLAlchemyError):
        factory = get_session_factory()
        with factory() as session:
            session.execute(text(f"TRUNCATE TABLE {TABLES} CASCADE;"))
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
    return TestClient(seed_app, base_url="https://testserver")


@pytest.fixture
def api_client():
    """The production app alone: no seed path (spec 0010 tests)."""
    return TestClient(app, base_url="https://testserver")


def make_owner(user_id: str, name: str = "BDM Media") -> None:
    """The organization with this user as its owner; every existing account joins as a member."""
    factory = get_session_factory()
    with factory() as db:
        now = now_utc()
        for u in db.query(User).all():
            if db.get(OrgMember, u.id) is None:
                db.add(OrgMember(user_id=u.id, joined_at=now))
        db.add(Organization(name=name, owner_user_id=user_id, created_at=now))
        db.commit()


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
    # spec 0010 R-5a: the platform admin is gone; the 0009 brief tests' "admin" is the organization
    # owner, who holds the old admin's reach over the parked briefs (plan 0010 R-3)
    reg_role = "brand" if role == "admin" else role
    c = TestClient(seed_app, base_url="https://testserver")
    resp = c.post(
        "/api/auth/register",
        json={"email": email, "password": "validPass123", "role": reg_role},
    )
    assert resp.status_code == 201, resp.text
    user_id = resp.json()["user"]["id"]
    if role == "admin":
        make_owner(user_id)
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
