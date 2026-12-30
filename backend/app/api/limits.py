from fastapi import APIRouter
from pydantic import BaseModel

from app.api.state import State

router = APIRouter(tags=["상태"])


class LimitsResponse(BaseModel):
    max_file_mb: int
    max_rows: int
    max_export_cells: int


@router.get("/limits")
async def get_limits(state: State) -> LimitsResponse:
    """화면의 용량 안내에 쓰는 실제 설정값."""
    limits = state.limits
    return LimitsResponse(
        max_file_mb=limits.file_mb,
        max_rows=limits.rows,
        max_export_cells=limits.export_cells,
    )
