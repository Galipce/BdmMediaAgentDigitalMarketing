from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .config import get_database_url, get_jwt_secret
from .errors import APIError
from .routes_auth import router as auth_router
from .routes_briefs import router as briefs_router
from .schemas import HealthResponse


@asynccontextmanager
async def lifespan(app: FastAPI):
    get_database_url()
    get_jwt_secret()
    yield


app = FastAPI(title="BDM Media Auth & Core API", version="0.1.0", lifespan=lifespan)

app.include_router(auth_router)
app.include_router(briefs_router)



@app.exception_handler(APIError)
async def api_error_handler(request: Request, exc: APIError):
    headers = exc.headers or {}
    return JSONResponse(status_code=exc.status_code, content=exc.to_dict(), headers=headers)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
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


@app.get("/health", response_model=HealthResponse)
def get_health():
    return HealthResponse(status="ok", service="bdm-media-api")
