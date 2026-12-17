import os
import re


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


# Spec 0014 / ADR 0005: the company's Gmail connection. Any value missing or malformed → a
# connection cannot be made or used (GMAIL_UNAVAILABLE); the rest of the panel works. None of
# these is ever logged or sent to a client.
GMAIL_TIMEOUT_SECONDS = 30.0
GMAIL_SEND_SCOPE = "https://www.googleapis.com/auth/gmail.send"
# spec 0016 / ADR 0006: headers only; a connection made before 0017 may hold only this one
GMAIL_METADATA_SCOPE = "https://www.googleapis.com/auth/gmail.metadata"
# spec 0017 / ADR 0007 (supersedes ADR 0006's choice): a reply's text is read for a reply draft; this
# permission covers the headers too. Never gmail.modify or https://mail.google.com/
GMAIL_READONLY_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
GMAIL_SCOPES = ("openid", "email", GMAIL_SEND_SCOPE, GMAIL_READONLY_SCOPE)
REPLY_READ_TIMEOUT_SECONDS = 20.0
REPLY_WINDOW_DAYS = 60
REPLY_CHECK_MIN_SECONDS = 60
REPLY_CHECK_MAX_THREADS = 100
REPLY_CHECK_TIMEOUT_SECONDS = 30.0
OAUTH_STATE_MINUTES = 10


class GoogleOAuth:
    def __init__(self, client_id: str, client_secret: str, redirect_uri: str) -> None:
        self.client_id = client_id
        self.client_secret = client_secret
        self.redirect_uri = redirect_uri


def _redirect_ok(uri: str) -> bool:
    """https anywhere; plain http only on localhost itself, never "http://localhost.example.com"
    (review round 1 I-3)."""
    from urllib.parse import urlparse

    parts = urlparse(uri)
    if parts.scheme == "https":
        return bool(parts.hostname)
    return parts.scheme == "http" and parts.hostname == "localhost"


def get_google_oauth() -> GoogleOAuth | None:
    client_id = os.environ.get("GOOGLE_CLIENT_ID", "").strip()
    client_secret = os.environ.get("GOOGLE_CLIENT_SECRET", "").strip()
    redirect_uri = os.environ.get("GOOGLE_REDIRECT_URI", "").strip()
    if not client_id or not client_secret or not _redirect_ok(redirect_uri):
        return None
    return GoogleOAuth(client_id, client_secret, redirect_uri)


# Spec 0018 / ADR 0011: the creator's Instagram connection (Instagram API with Unified Login). The app id
# and secret are the Meta app's (App settings → Basic), the config id is the Facebook Login for Business
# configuration. Any value missing or malformed → a connection cannot be made or used
# (INSTAGRAM_UNAVAILABLE); the rest of the panel works. None of these is ever logged or sent to a client.
INSTAGRAM_TIMEOUT_SECONDS = 20.0
INSTAGRAM_GRAPH_VERSION = "v27.0"
CREATOR_ANALYSIS_DAILY_LIMIT = 3
CREATOR_ANALYSIS_TIMEOUT_SECONDS = 90.0
# a run row older than this is a crashed run, not a running one (plan step 6)
CREATOR_ANALYSIS_STALE_SECONDS = 120


class InstagramOAuth:
    def __init__(self, app_id: str, app_secret: str, redirect_uri: str, config_id: str) -> None:
        self.app_id = app_id
        self.app_secret = app_secret
        self.redirect_uri = redirect_uri
        self.config_id = config_id


def get_instagram_oauth() -> InstagramOAuth | None:
    app_id = os.environ.get("INSTAGRAM_APP_ID", "").strip()
    app_secret = os.environ.get("INSTAGRAM_APP_SECRET", "").strip()
    redirect_uri = os.environ.get("INSTAGRAM_REDIRECT_URI", "").strip()
    config_id = os.environ.get("INSTAGRAM_CONFIG_ID", "").strip()
    if not app_id or not app_secret or not config_id or not _redirect_ok(redirect_uri):
        return None
    return InstagramOAuth(app_id, app_secret, redirect_uri, config_id)


def get_token_key() -> bytes | None:
    """EXTERNAL_TOKEN_KEY: 32 random bytes, base64 (ADR 0005). Anything else counts as not set."""
    import base64
    import binascii

    raw = os.environ.get("EXTERNAL_TOKEN_KEY", "").strip()
    if not raw:
        return None
    try:
        key = base64.b64decode(raw, validate=True)
    except (binascii.Error, ValueError):
        return None
    return key if len(key) == 32 else None


_VERSION_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def get_app_version() -> str:
    """Spec 0021 G-1: the running release (the image's commit), shown by /health. A value that is
    not a plain tag reads as the default, so nothing else can reach the response."""
    value = os.environ.get("APP_VERSION", "").strip()
    return value if _VERSION_RE.match(value) else "0.1.0"

# Spec 0017 / ADR 0008: the media store, any S3-compatible object store (Cloudflare R2 in production,
# MinIO in development). Any value missing → media cannot be uploaded or opened
# (MEDIA_STORE_UNAVAILABLE); the rest of the panel works. None of these is ever logged or sent to a
# client; only signed links leave the API.
MB = 1024 * 1024
MEDIA_IMAGE_MAX_BYTES = 20 * MB
MEDIA_VIDEO_MAX_BYTES = 500 * MB
MEDIA_WORKSPACE_QUOTA_BYTES = 20 * 1024 * MB
MEDIA_UPLOAD_LINK_SECONDS = 10 * 60
MEDIA_DOWNLOAD_LINK_SECONDS = 5 * 60
MEDIA_STALE_UPLOAD_HOURS = 24
MEDIA_STORE_TIMEOUT_SECONDS = 15.0
# review F-2: a finished upload is copied inside the store to a key never signed for writing; a 500 MB
# copy may take longer than an ordinary call
MEDIA_STORE_COPY_TIMEOUT_SECONDS = 120.0
# every signed PUT writes under this prefix; the bucket's lifecycle rule removes anything left there
# after a day (.env.example), so a late or repeated PUT can neither overwrite a file nor stay for good
MEDIA_UPLOAD_PREFIX = "uploads/"


class MediaS3:
    def __init__(self, endpoint: str, bucket: str, access_key_id: str, secret_access_key: str, region: str) -> None:
        self.endpoint = endpoint
        self.bucket = bucket
        self.access_key_id = access_key_id
        self.secret_access_key = secret_access_key
        self.region = region

    def __repr__(self) -> str:  # never the keys, even in a traceback
        return "MediaS3(<hidden>)"


def get_media_s3() -> MediaS3 | None:
    values = {
        name: os.environ.get(f"MEDIA_S3_{name}", "").strip()
        for name in ("ENDPOINT", "BUCKET", "ACCESS_KEY_ID", "SECRET_ACCESS_KEY")
    }
    if not all(values.values()) or not _redirect_ok(values["ENDPOINT"]):
        return None
    region = os.environ.get("MEDIA_S3_REGION", "").strip() or "auto"
    return MediaS3(
        values["ENDPOINT"].rstrip("/"),
        values["BUCKET"],
        values["ACCESS_KEY_ID"],
        values["SECRET_ACCESS_KEY"],
        region,
    )
