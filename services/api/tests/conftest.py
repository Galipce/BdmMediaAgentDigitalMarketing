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
