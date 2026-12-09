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


# Spec 0013 / ADR 0004: services/ai-engine, reached only over the internal network. Either value
# missing → a draft cannot be generated (AI_UNAVAILABLE), the rest of the panel works.
def get_ai_engine_url() -> str | None:
    url = os.environ.get("AI_ENGINE_URL", "").strip()
    return url.rstrip("/") or None


AI_ENGINE_TOKEN_MIN = 32


def get_ai_engine_token() -> str | None:
    """Trimmed; shorter than 32 characters counts as not set (same rule in ai-engine, review L-3)."""
    token = os.environ.get("AI_ENGINE_TOKEN", "").strip()
    return token if len(token) >= AI_ENGINE_TOKEN_MIN else None


AI_ENGINE_TIMEOUT_SECONDS = 30.0
