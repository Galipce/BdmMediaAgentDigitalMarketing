from datetime import datetime, timedelta

from fastapi import Request
from sqlalchemy.orm import Session

from .config import (
    LOCKOUT_DURATION_SECONDS,
    LOCKOUT_THRESHOLD,
    LOCKOUT_WINDOW_SECONDS,
    REGISTER_RATE_LIMIT_HOURS,
    REGISTER_RATE_LIMIT_MAX,
    get_trusted_proxies,
)
from .errors import APIError
from .models import LoginAttempt, RegisterAttempt


def get_client_ip(request: Request) -> str:
    """Extract client IP, trusting X-Forwarded-For ONLY when request peer is in TRUSTED_PROXIES.
    Parses right-to-left, skipping trusted proxies and selecting the first untrusted IP.
    """
    trusted = set(get_trusted_proxies())
    peer = request.client.host if request.client else "unknown"

    if peer not in trusted:
        return peer

    xff = request.headers.get("X-Forwarded-For")
    if not xff:
        return peer

    ips = [ip.strip() for ip in xff.split(",") if ip.strip()]
    if not ips:
        return peer

    for ip in reversed(ips):
        if ip not in trusted:
            return ip

    return ips[0]


def check_and_record_register_attempt(db: Session, ip: str, now: datetime) -> None:
    """Enforce registration rate limit per IP and record the attempt."""
    cutoff = now - timedelta(hours=REGISTER_RATE_LIMIT_HOURS)

    attempts = (
        db.query(RegisterAttempt)
        .filter(
            RegisterAttempt.ip_address == ip,
            RegisterAttempt.attempted_at >= cutoff,
        )
        .order_by(RegisterAttempt.attempted_at.asc())
        .all()
    )



    if len(attempts) >= REGISTER_RATE_LIMIT_MAX:
        # Window end is 1 hour after the earliest attempt in the active window
        window_end = attempts[0].attempted_at + timedelta(hours=REGISTER_RATE_LIMIT_HOURS)
        retry_after = max(1, int((window_end - now).total_seconds()))
        minutes = max(1, (retry_after + 59) // 60)

        raise APIError(
            status_code=429,
            code="REGISTER_RATE_LIMITED",
            message=f"Bu ağdan çok fazla kayıt denemesi yapıldı. Yaklaşık {minutes} dakika sonra tekrar deneyebilirsiniz.",
            details=[{"retryAfterSeconds": retry_after}],
            headers={"Retry-After": str(retry_after)},
        )

    # Record the attempt
    record = RegisterAttempt(ip_address=ip, attempted_at=now)
    db.add(record)
    db.commit()


def check_login_lockout(db: Session, email: str, now: datetime) -> None:
    """Check if email is currently locked due to failed attempts."""
    active_lock = (
        db.query(LoginAttempt)
        .filter(
            LoginAttempt.email == email,
            LoginAttempt.locked_until.isnot(None),
            LoginAttempt.locked_until > now,
        )
        .order_by(LoginAttempt.locked_until.desc())
        .first()
    )

    if active_lock and active_lock.locked_until:
        retry_after = max(1, int((active_lock.locked_until - now).total_seconds()))
        minutes = max(1, (retry_after + 59) // 60)
        raise APIError(
            status_code=429,
            code="ACCOUNT_LOCKED",
            message=f"Çok fazla hatalı deneme. Bu adresle giriş 15 dakika kilitlendi. Yaklaşık {minutes} dakika sonra tekrar deneyebilirsiniz.",
            details=[{"retryAfterSeconds": retry_after}],
            headers={"Retry-After": str(retry_after)},
        )


def record_login_attempt(
    db: Session, email: str, is_successful: bool, ip: str, now: datetime
) -> None:
    """Record a login attempt and update lockout status if threshold is reached."""
    if is_successful:
        # Successful login resets the failure counter for this email
        db.query(LoginAttempt).filter(LoginAttempt.email == email).delete()
        db.commit()
        return

    # Failed attempt: check recent failed attempts to see if this triggers a lockout
    last_lock = (
        db.query(LoginAttempt)
        .filter(LoginAttempt.email == email, LoginAttempt.locked_until.isnot(None))
        .order_by(LoginAttempt.locked_until.desc())
        .first()
    )

    cutoff = now - timedelta(seconds=LOCKOUT_WINDOW_SECONDS)
    if last_lock and last_lock.locked_until and last_lock.locked_until > cutoff:
        cutoff = last_lock.attempted_at

    recent_failures = (
        db.query(LoginAttempt)
        .filter(
            LoginAttempt.email == email,
            LoginAttempt.is_successful.is_(False),
            LoginAttempt.attempted_at >= cutoff,
        )
        .count()
    )

    lock_until = None
    if (recent_failures + 1) >= LOCKOUT_THRESHOLD:
        lock_until = now + timedelta(seconds=LOCKOUT_DURATION_SECONDS)

    attempt = LoginAttempt(
        email=email,
        attempted_at=now,
        is_successful=False,
        ip_address=ip,
        locked_until=lock_until,
    )
    db.add(attempt)
    db.commit()
