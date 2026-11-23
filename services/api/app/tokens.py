import hashlib
import secrets
from datetime import timedelta
from typing import Any

import jwt

from .clock import now_utc
from .config import ACCESS_TOKEN_EXPIRE_MINUTES, get_jwt_secret

ALGORITHM = "HS256"


def create_access_token(
    user_id: str,
    email: str,
    role: str,
    session_id: str,
    exp_minutes: int = ACCESS_TOKEN_EXPIRE_MINUTES,
) -> str:
    now = now_utc()
    expire = now + timedelta(minutes=exp_minutes)
    payload = {
        "sub": user_id,
        "email": email,
        "role": role,
        "sid": session_id,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    return jwt.encode(payload, get_jwt_secret(), algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any]:
    payload: dict[str, Any] = jwt.decode(
        token,
        get_jwt_secret(),
        algorithms=[ALGORITHM],
        options={"verify_exp": False},
    )
    exp = payload.get("exp")
    if exp is not None and now_utc().timestamp() > exp:
        raise jwt.ExpiredSignatureError("Signature has expired")
    return payload



def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_refresh_token() -> tuple[str, str]:
    raw = secrets.token_urlsafe(32)
    return raw, hash_token(raw)
