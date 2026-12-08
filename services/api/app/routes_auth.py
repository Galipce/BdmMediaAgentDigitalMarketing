from typing import Any

import jwt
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
    check_login_lockout,
    get_client_ip,
    record_login_attempt,
)
from .models import User
from .org_state import is_removed_member, user_payload
from .passwords import fake_verify, verify_password
from .sessions import (
    create_session,
    get_session_by_id,
    revoke_session,
    rotate_session,
)
from .tokens import (
    create_access_token,
    decode_access_token,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login")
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

    # spec 0010 R-4: a member removed from the organization cannot sign in; the answer is the uniform
    # INVALID_CREDENTIALS, so it does not tell whether the account exists (plan 0010 R-5)
    if is_valid and user is not None and is_removed_member(db, str(user.id)):
        is_valid = False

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
    session, raw_refresh = create_session(db, user, now)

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
        max_age=REFRESH_TOKEN_EXPIRE_DAYS * 24 * 3600,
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
        "user": user_payload(db, user)
    }


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
) -> User:
    token = request.cookies.get("access_token")
    if not token:
        raise APIError(
            status_code=401,
            code="UNAUTHENTICATED",
            message="Oturum açmanız gerekiyor.",
        )

    try:
        payload = decode_access_token(token)
    except jwt.ExpiredSignatureError:
        raise APIError(
            status_code=401,
            code="SESSION_EXPIRED",
            message="Oturum süresi doldu.",
        ) from None
    except jwt.PyJWTError:
        raise APIError(
            status_code=401,
            code="UNAUTHENTICATED",
            message="Geçersiz oturum.",
        ) from None


    sid = payload.get("sid")
    sub = payload.get("sub")
    if not sid or not sub:
        raise APIError(
            status_code=401,
            code="UNAUTHENTICATED",
            message="Geçersiz oturum bilgisi.",
        )

    now = now_utc()
    session = get_session_by_id(db, sid)
    if not session or session.is_revoked or session.expires_at < now:
        raise APIError(
            status_code=401,
            code="SESSION_REVOKED",
            message="Oturum geçersiz.",
        )

    if str(session.user_id) != str(sub):
        raise APIError(
            status_code=401,
            code="UNAUTHENTICATED",
            message="Oturum kullanıcı eşleşmesi geçersiz.",
        )

    user = db.query(User).filter(User.id == sub).first()
    if not user:
        raise APIError(
            status_code=401,
            code="UNAUTHENTICATED",
            message="Kullanıcı bulunamadı.",
        )

    # spec 0010 AC-7: removed from the organization -> the next request ends here
    if is_removed_member(db, str(user.id)):
        raise APIError(
            status_code=401,
            code="SESSION_REVOKED",
            message="Oturum geçersiz.",
        )

    return user


@router.post("/refresh")
async def refresh(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    now = now_utc()
    raw_refresh = request.cookies.get("refresh_token")
    new_session, new_raw_refresh, user = rotate_session(db, raw_refresh or "", now)

    new_access_token = create_access_token(
        user_id=str(user.id),
        email=str(user.email),
        role=str(user.role),
        session_id=str(new_session.id),
        exp_minutes=ACCESS_TOKEN_EXPIRE_MINUTES,
    )

    response.set_cookie(
        key="access_token",
        value=new_access_token,
        max_age=REFRESH_TOKEN_EXPIRE_DAYS * 24 * 3600,
        path="/",
        httponly=True,
        secure=True,
        samesite="strict",
    )
    response.set_cookie(
        key="refresh_token",
        value=new_raw_refresh,
        max_age=REFRESH_TOKEN_EXPIRE_DAYS * 24 * 3600,
        path="/api/auth",
        httponly=True,
        secure=True,
        samesite="strict",
    )

    return {
        "user": user_payload(db, user)
    }


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    now = now_utc()
    raw_refresh = request.cookies.get("refresh_token")
    raw_access = request.cookies.get("access_token")
    revoke_session(db, raw_refresh, raw_access, now)

    response.delete_cookie(key="access_token", path="/", httponly=True, secure=True, samesite="strict")
    response.delete_cookie(key="refresh_token", path="/api/auth", httponly=True, secure=True, samesite="strict")

    return {"status": "ok"}


@router.get("/me")
async def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return user_payload(db, user)


