import logging
import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .config import get_app_version, get_database_url, get_jwt_secret
from .errors import APIError
from .routes_auth import router as auth_router
from .routes_brands import router as brands_router
from .routes_contacts import router as contacts_router
from .routes_gmail import router as gmail_router
from .routes_instagram import router as instagram_router
from .routes_creator import brands_router as creator_brands_router
from .routes_creator import router as creator_router
from .routes_proposal import router as proposal_router
from .routes_discovery import router as discovery_router
from .routes_media import router as media_router
from .routes_content import router as content_router
from .routes_replies import router as replies_router
from .routes_outreach import router as outreach_router
from .routes_org import router as org_router
from .routes_workspaces import router as workspaces_router
from .schemas import HealthResponse

logger = logging.getLogger("bdm.api")
# spec 0018 review L-1: httpx logs every request URL at INFO, and Instagram's token and app secret travel
# in the query; whatever level the root logger is given, these two never log below WARNING
for _noisy in ("httpx", "httpcore"):
    logging.getLogger(_noisy).setLevel(logging.WARNING)

# spec 0022 VERIFY round 2 (S-2): nothing configured the panel's own loggers, so Python's default (WARNING,
# no handler) dropped every `bdm.*` outcome line in production. They go to stdout at INFO, once; each
# line is written to carry no secret (the *_privacy tests sweep them for tokens).
_bdm = logging.getLogger("bdm")
if not any(getattr(h, "name", None) == "bdm-stdout" for h in _bdm.handlers):
    _handler = logging.StreamHandler(sys.stdout)
    _handler.set_name("bdm-stdout")
    _handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
    _bdm.addHandler(_handler)
_bdm.setLevel(logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    get_database_url()
    get_jwt_secret()
    yield


async def api_error_handler(request: Request, exc: Exception):
    assert isinstance(exc, APIError)
    headers = exc.headers or {}
    return JSONResponse(status_code=exc.status_code, content=exc.to_dict(), headers=headers)


async def http_error_handler(request: Request, exc: Exception):
    """Spec 0010 R-10: a path the API does not serve (the closed /api/auth/register, the removed briefs)
    answers with a fixed reason code like every other rejection."""
    assert isinstance(exc, StarletteHTTPException)
    if exc.status_code == 404:
        return JSONResponse(
            status_code=404,
            content={"error": {"code": "NOT_FOUND", "message": "Bulunamadı.", "details": []}},
        )
    if exc.status_code == 405:
        # review L-7: a method the path does not serve gets a fixed code and a Turkish message too
        return JSONResponse(
            status_code=405,
            content={"error": {"code": "METHOD_NOT_ALLOWED", "message": "Bu işlem bu adreste yapılamaz.", "details": []}},
            headers=getattr(exc, "headers", None),
        )
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": "HTTP_ERROR", "message": str(exc.detail), "details": []}},
        headers=getattr(exc, "headers", None),
    )


async def unhandled_error_handler(request: Request, exc: Exception):
    """Review L-7: an unexpected failure answers with a fixed code and no internal detail."""
    logger.exception("unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"error": {"code": "INTERNAL_ERROR", "message": "Beklenmeyen bir hata oluştu. Lütfen tekrar deneyin.", "details": []}},
    )


async def validation_error_handler(request: Request, exc: Exception):
    assert isinstance(exc, RequestValidationError)
    details = []
    for err in exc.errors():
        loc = err.get("loc", [])
        field = loc[-1] if loc else "body"
        details.append({
            "field": str(field),
            "code": "VALIDATION_FAILED",
            "message": err.get("msg", "Geçersiz alan."),
        })
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "VALIDATION_FAILED",
                "message": "Girilen bilgiler geçersiz.",
                "details": details,
            }
        },
    )


def create_app() -> FastAPI:
    app = FastAPI(title="BDM Media Auth & Core API", version="0.1.0", lifespan=lifespan)
    app.include_router(auth_router)
    app.include_router(org_router)
    app.include_router(workspaces_router)
    app.include_router(brands_router)
    app.include_router(contacts_router)
    app.include_router(outreach_router)
    app.include_router(gmail_router)
    app.include_router(replies_router)
    app.include_router(instagram_router)
    app.include_router(creator_router)
    app.include_router(creator_brands_router)
    app.include_router(proposal_router)
    app.include_router(discovery_router)
    app.include_router(media_router)
    app.include_router(content_router)
    app.add_exception_handler(APIError, api_error_handler)
    app.add_exception_handler(StarletteHTTPException, http_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(Exception, unhandled_error_handler)

    @app.get("/health", response_model=HealthResponse)
    def get_health():
        return HealthResponse(status="ok", service="bdm-media-api", version=get_app_version())

    return app


app = create_app()
