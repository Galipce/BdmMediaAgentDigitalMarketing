import logging

import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models import User


def test_argon2id_and_no_plaintext(
    client: TestClient, db_session: Session, caplog: pytest.LogCaptureFixture
):
    secret_pw = "SuperSecretPassword123!"
    wrong_pw = "WrongCandidatePassword999!"

    with caplog.at_level(logging.DEBUG):
        # 1. Registration
        resp_reg = client.post(
            "/api/auth/register",
            json={"email": "argon2user@example.com", "password": secret_pw, "role": "brand"},
        )
        assert resp_reg.status_code == 201

        # 2. Successful login
        resp_login = client.post(
            "/api/auth/login",
            json={"email": "argon2user@example.com", "password": secret_pw},
        )
        assert resp_login.status_code == 200

        # 3. Failed login with wrong password (AC-10 / M-5)
        resp_failed = client.post(
            "/api/auth/login",
            json={"email": "argon2user@example.com", "password": wrong_pw},
        )
        assert resp_failed.status_code == 401

    # Check database: password_hash starts with $argon2id$ and verifies
    user = db_session.query(User).filter_by(email="argon2user@example.com").first()
    assert user is not None
    assert user.password_hash.startswith("$argon2id$")

    hasher = PasswordHasher()
    assert hasher.verify(str(user.password_hash), secret_pw) is True

    # Assert response texts never contain plaintext passwords
    for pw in (secret_pw, wrong_pw):
        assert pw not in resp_reg.text
        assert pw not in resp_login.text
        assert pw not in resp_failed.text

    # Assert pytest caplog does not contain plaintext passwords (all DEBUG logs captured)
    for record in caplog.records:
        msg = record.getMessage()
        for pw in (secret_pw, wrong_pw):
            assert pw not in msg

    # Assert raw DB table dump does not contain plaintext passwords in users or login_attempts
    users_rows = db_session.execute(text("SELECT * FROM users")).fetchall()
    for row in users_rows:
        for val in row:
            if isinstance(val, str):
                for pw in (secret_pw, wrong_pw):
                    assert pw not in val

    attempts_rows = db_session.execute(text("SELECT * FROM login_attempts")).fetchall()
    for row in attempts_rows:
        for val in row:
            if isinstance(val, str):
                for pw in (secret_pw, wrong_pw):
                    assert pw not in val
