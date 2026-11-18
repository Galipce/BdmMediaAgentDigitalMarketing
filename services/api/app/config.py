import os


def get_database_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        return "postgresql+psycopg2://postgres:postgres@localhost:5432/bdm_test"
    if url.startswith("postgresql://"):
        return "postgresql+psycopg2://" + url[len("postgresql://") :]
    return url



def get_jwt_secret() -> str:
    secret = os.environ.get("JWT_SECRET")
    if not secret:
        # Default fallback secret for development/testing only
        return "bdm-media-dev-insecure-secret-key-change-in-production-min32bytes"
    return secret


def get_trusted_proxies() -> list[str]:
    raw = os.environ.get("TRUSTED_PROXIES", "127.0.0.1,::1,testclient")
    return [p.strip() for p in raw.split(",") if p.strip()]



ACCESS_TOKEN_EXPIRE_MINUTES = 15
REFRESH_TOKEN_EXPIRE_DAYS = 7

LOCKOUT_THRESHOLD = 5
LOCKOUT_WINDOW_SECONDS = 15 * 60
LOCKOUT_DURATION_SECONDS = 15 * 60

REGISTER_RATE_LIMIT_HOURS = 1
REGISTER_RATE_LIMIT_MAX = 10
