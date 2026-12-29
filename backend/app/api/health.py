from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from app.version import APP_VERSION

router = APIRouter(tags=["상태"])


class HealthResponse(BaseModel):
    status: Literal["ok"]
    version: str


@router.get("/health")
async def get_health() -> HealthResponse:
    return HealthResponse(status="ok", version=APP_VERSION)
