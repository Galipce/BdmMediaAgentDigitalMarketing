import os


def get_database_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url or not url.strip():
        raise RuntimeError("DATABASE_URL ortam değişkeni zorunludur.")
    if url.startswith("postgresql://"):
        return "postgresql+psycopg2://" + url[len("postgresql://") :]
    return url


def get_jwt_secret() -> str:
    secret = os.environ.get("JWT_SECRET")
    if not secret:
        raise RuntimeError("JWT_SECRET ortam değişkeni zorunludur.")
    if len(secret.encode("utf-8")) < 32:
        raise ValueError("JWT_SECRET en az 32 bayt olmalıdır.")
    return secret


def briefs_enabled() -> bool:
    """Spec 0010 R-8 / plan R-3: the brief endpoints are served only when BRIEFS_ENABLED=1."""
    return os.environ.get("BRIEFS_ENABLED", "") == "1"


def get_trusted_proxies() -> list[str]:
    raw = os.environ.get("TRUSTED_PROXIES", "")
    return [p.strip() for p in raw.split(",") if p.strip()]



ACCESS_TOKEN_EXPIRE_MINUTES = 15
REFRESH_TOKEN_EXPIRE_DAYS = 7

LOCKOUT_THRESHOLD = 5
LOCKOUT_WINDOW_SECONDS = 15 * 60
LOCKOUT_DURATION_SECONDS = 15 * 60

REGISTER_RATE_LIMIT_HOURS = 1
REGISTER_RATE_LIMIT_MAX = 10
