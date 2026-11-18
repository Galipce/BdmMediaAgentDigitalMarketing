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

    with caplog.at_level(logging.DEBUG):
        resp = client.post(
            "/api/auth/register",
            json={"email": "argon2user@example.com", "password": secret_pw, "role": "brand"},
        )

    assert resp.status_code == 201

    # Check database: password_hash starts with $argon2id$ and verifies
    user = db_session.query(User).filter_by(email="argon2user@example.com").first()
    assert user is not None
    assert user.password_hash.startswith("$argon2id$")

    hasher = PasswordHasher()
    assert hasher.verify(str(user.password_hash), secret_pw) is True


    # Assert response JSON does not contain plaintext password
    assert secret_pw not in resp.text

    # Test login response also does not contain plaintext password
    resp_login = client.post(
        "/api/auth/login",
        json={"email": "argon2user@example.com", "password": secret_pw},
    )
    assert resp_login.status_code == 200
    assert secret_pw not in resp_login.text

    # Assert pytest caplog does not contain plaintext password
    for record in caplog.records:
        assert secret_pw not in record.getMessage()

    # Assert raw DB table dump does not contain plaintext password in any column
    users_rows = db_session.execute(text("SELECT * FROM users")).fetchall()
    for row in users_rows:
        for val in row:
            if isinstance(val, str):
                assert secret_pw not in val
