from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str = "ok"
    service: str = "bdm-media-api"
    version: str = "0.1.0"
