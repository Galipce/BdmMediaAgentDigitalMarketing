import contextlib
from datetime import datetime, timedelta

from sqlalchemy import CursorResult, update
from sqlalchemy.orm import Session

from .config import REFRESH_TOKEN_EXPIRE_DAYS
from .errors import APIError
from .models import SessionModel, User
from .tokens import create_refresh_token, decode_access_token, hash_token


def create_session(db: Session, user: User, now: datetime) -> tuple[SessionModel, str]:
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
    return session, raw_refresh


def rotate_session(db: Session, raw_refresh: str, now: datetime) -> tuple[SessionModel, str, User]:
    if not raw_refresh:
        raise APIError(
            status_code=401,
            code="UNAUTHENTICATED",
            message="Oturum bulunamadı.",
        )

    hashed_input = hash_token(raw_refresh)
    session = (
        db.query(SessionModel)
        .filter(SessionModel.refresh_token_hash == hashed_input)
        .first()
    )

    if not session:
        raise APIError(
            status_code=401,
            code="SESSION_EXPIRED",
            message="Oturumunuz sona erdi. Devam etmek için yeniden giriş yapın.",
        )

    if session.is_revoked:
        if session.revoke_reason == "rotated":
            # Token reuse detected! Revoke all sessions of this user!
            revoke_all_user_sessions(db, session.user_id, now, reason="compromised")
            raise APIError(
                status_code=401,
                code="SESSION_REVOKED",
                message="Oturum güvenlik nedeniyle kapatıldı.",
            )
        elif session.revoke_reason == "logout":
            raise APIError(
                status_code=401,
                code="SESSION_REVOKED",
                message="Oturumunuz sona erdi. Devam etmek için yeniden giriş yapın.",
            )
        else:
            raise APIError(
                status_code=401,
                code="SESSION_EXPIRED",
                message="Oturumunuz sona erdi. Devam etmek için yeniden giriş yapın.",
            )

    if session.expires_at < now:
        session.is_revoked = True
        session.revoked_at = now
        session.revoke_reason = "expired"
        db.commit()
        raise APIError(
            status_code=401,
            code="SESSION_EXPIRED",
            message="Oturumunuz sona erdi. Devam etmek için yeniden giriş yapın.",
        )

    # Atomic conditional update (M-3)
    result = db.execute(
        update(SessionModel)
        .where(SessionModel.id == session.id, SessionModel.is_revoked.is_(False))
        .values(
            is_revoked=True,
            revoked_at=now,
            last_used_at=now,
            revoke_reason="rotated",
        )
    )
    db.commit()

    assert isinstance(result, CursorResult)
    if result.rowcount != 1:
        # Concurrent request rotated this session simultaneously
        revoke_all_user_sessions(db, session.user_id, now, reason="compromised")
        raise APIError(
            status_code=401,
            code="SESSION_REVOKED",
            message="Oturum güvenlik nedeniyle kapatıldı.",
        )

    user = db.query(User).filter(User.id == session.user_id).first()
    assert user is not None

    # M-4: Absolute 7-day session cap starting from initial login
    new_raw_refresh, new_hashed_refresh = create_refresh_token()
    new_session = SessionModel(
        user_id=user.id,
        refresh_token_hash=new_hashed_refresh,
        created_at=now,
        expires_at=session.expires_at,
        is_revoked=False,
    )
    db.add(new_session)
    db.commit()
    db.refresh(new_session)

    return new_session, new_raw_refresh, user


def revoke_session(
    db: Session,
    raw_refresh: str | None,
    access_token: str | None,
    now: datetime,
) -> None:
    if raw_refresh:
        h = hash_token(raw_refresh)
        s = db.query(SessionModel).filter(SessionModel.refresh_token_hash == h).first()
        if s and not s.is_revoked:
            s.is_revoked = True
            s.revoked_at = now
            s.revoke_reason = "logout"

    if access_token:
        with contextlib.suppress(Exception):
            payload = decode_access_token(access_token)
            sid = payload.get("sid")
            if sid:
                s = db.query(SessionModel).filter(SessionModel.id == sid).first()
                if s and not s.is_revoked:
                    s.is_revoked = True
                    s.revoked_at = now
                    s.revoke_reason = "logout"

    db.commit()


def revoke_all_user_sessions(
    db: Session,
    user_id: str,
    now: datetime,
    reason: str = "compromised",
) -> None:
    db.execute(
        update(SessionModel)
        .where(SessionModel.user_id == user_id, SessionModel.is_revoked.is_(False))
        .values(
            is_revoked=True,
            revoked_at=now,
            revoke_reason=reason,
        )
    )
    db.commit()


def get_session_by_id(db: Session, session_id: str) -> SessionModel | None:
    return db.query(SessionModel).filter(SessionModel.id == session_id).first()
