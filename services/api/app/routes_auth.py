import re
from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from .clock import now_utc
from .config import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    REFRESH_TOKEN_EXPIRE_DAYS,
)
from .db import get_db
from .errors import APIError
from .limits import (
    check_and_record_register_attempt,
    check_login_lockout,
    get_client_ip,
    record_login_attempt,
)
from .models import SessionModel, User
from .passwords import fake_verify, hash_password, verify_password
from .tokens import create_access_token, create_refresh_token

router = APIRouter(prefix="/api/auth", tags=["auth"])
EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def validate_register_payload(payload: dict[str, Any]) -> tuple[str, str, str]:
    details: list[dict[str, Any]] = []

    raw_email = payload.get("email")
    email = ""
    if not raw_email or not isinstance(raw_email, str):
        details.append({
            "field": "email",
            "code": "EMAIL_INVALID",
            "message": "Geçerli bir e-posta adresi girin.",
        })
    else:
        email = raw_email.strip().lower()
        if not EMAIL_REGEX.match(email):
            details.append({
                "field": "email",
                "code": "EMAIL_INVALID",
                "message": "Geçerli bir e-posta adresi girin.",
            })

    raw_password = payload.get("password")
    password = ""
    if not raw_password or not isinstance(raw_password, str):
        details.append({
            "field": "password",
            "code": "PASSWORD_LENGTH",
            "message": "Parola en az 10 karakter olmalı.",
        })
    else:
        password = raw_password
        if len(password) < 10:
            details.append({
                "field": "password",
                "code": "PASSWORD_LENGTH",
                "message": "Parola en az 10 karakter olmalı.",
            })
        elif len(password) > 128:
            details.append({
                "field": "password",
                "code": "PASSWORD_LENGTH",
                "message": "Parola en fazla 128 karakter olmalı.",
            })

    raw_role = payload.get("role")
    role = ""
    if not raw_role or not isinstance(raw_role, str) or raw_role not in ("brand", "creator"):
        details.append({
            "field": "role",
            "code": "ROLE_INVALID",
            "message": "Hesap türünü seçin.",
        })
    else:
        role = raw_role

    if details:
        raise APIError(
            status_code=422,
            code="VALIDATION_FAILED",
            message="Girilen bilgiler geçersiz.",
            details=details,
        )

    return email, password, role


@router.post("/register", status_code=201)
@router.post("/kayit", status_code=201)
async def register(
    request: Request,
    response: Response,
    payload: dict[str, Any],
    db: Session = Depends(get_db),
):
    now = now_utc()
    client_ip = get_client_ip(request)

    # 1. Check rate limit
    check_and_record_register_attempt(db, client_ip, now)

    # 2. Validate input
    email, password, role = validate_register_payload(payload)

    # 3. Check duplicate email (case-insensitive and trimmed)
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        raise APIError(
            status_code=409,
            code="EMAIL_TAKEN",
            message="Bu e-posta adresi zaten kullanımda.",
        )

    # 4. Hash password with Argon2id
    pwd_hash = hash_password(password)

    # 5. Create user record
    user = User(
        email=email,
        password_hash=pwd_hash,
        role=role,
        created_at=now,
        updated_at=now,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    # 6. Create session
    raw_refresh, hashed_refresh = create_refresh_token()
    session = SessionModel(
        user_id=user.id,
        refresh_token_hash=hashed_refresh,
        created_at=now,
        expires_at=now + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS),
        is_revoked=False,
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    # 7. Create access token (JWT containing sub, email, role, sid)
    access_token = create_access_token(
        user_id=str(user.id),
        email=str(user.email),
        role=str(user.role),
        session_id=str(session.id),
        exp_minutes=ACCESS_TOKEN_EXPIRE_MINUTES,
    )


    # 8. Set HttpOnly, Secure, SameSite=Strict cookies
    response.set_cookie(
        key="access_token",
        value=access_token,
        max_age=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        path="/",
        httponly=True,
        secure=True,
        samesite="strict",
    )
    response.set_cookie(
        key="refresh_token",
        value=raw_refresh,
        max_age=REFRESH_TOKEN_EXPIRE_DAYS * 24 * 3600,
        path="/api/auth",
        httponly=True,
        secure=True,
        samesite="strict",
    )

    return {
        "user": {
            "id": user.id,
            "email": user.email,
            "role": user.role,
            "createdAt": user.created_at.isoformat(),
        }
    }


@router.post("/login")
@router.post("/giris")
async def login(
    request: Request,
    response: Response,
    payload: dict[str, Any],
    db: Session = Depends(get_db),
):
    now = now_utc()
    client_ip = get_client_ip(request)

    raw_email = payload.get("email")
    raw_password = payload.get("password")
    if (
        not raw_email
        or not isinstance(raw_email, str)
        or not raw_password
        or not isinstance(raw_password, str)
    ):
        raise APIError(
            status_code=401,
            code="INVALID_CREDENTIALS",
            message="E-posta ya da parola hatalı. Bilgilerinizi kontrol edip tekrar deneyin.",
        )

    email = raw_email.strip().lower()

    # 1. Check if email is locked
    check_login_lockout(db, email, now)

    # 2. Query user
    user = db.query(User).filter(User.email == email).first()

    # 3. Verify password or fake_verify
    is_valid = False
    if user:
        is_valid = verify_password(str(user.password_hash), raw_password)
    else:
        fake_verify()

    if not is_valid:
        # Record failure
        record_login_attempt(db, email, is_successful=False, ip=client_ip, now=now)
        # Check if this failure triggered lockout
        check_login_lockout(db, email, now)
        raise APIError(
            status_code=401,
            code="INVALID_CREDENTIALS",
            message="E-posta ya da parola hatalı. Bilgilerinizi kontrol edip tekrar deneyin.",
        )

    assert user is not None

    # Success: reset login attempt counter for this email

    record_login_attempt(db, email, is_successful=True, ip=client_ip, now=now)

    # Create new session
    raw_refresh, hashed_refresh = create_refresh_token()
    session = SessionModel(
        user_id=user.id,
        refresh_token_hash=hashed_refresh,
        created_at=now,
        expires_at=now + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS),
        is_revoked=False,
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    # Create access token
    access_token = create_access_token(
        user_id=str(user.id),
        email=str(user.email),
        role=str(user.role),
        session_id=str(session.id),
        exp_minutes=ACCESS_TOKEN_EXPIRE_MINUTES,
    )

    # Set cookies
    response.set_cookie(
        key="access_token",
        value=access_token,
        max_age=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        path="/",
        httponly=True,
        secure=True,
        samesite="strict",
    )
    response.set_cookie(
        key="refresh_token",
        value=raw_refresh,
        max_age=REFRESH_TOKEN_EXPIRE_DAYS * 24 * 3600,
        path="/api/auth",
        httponly=True,
        secure=True,
        samesite="strict",
    )

    return {
        "user": {
            "id": str(user.id),
            "email": str(user.email),
            "role": str(user.role),
            "createdAt": user.created_at.isoformat(),
        }
    }

