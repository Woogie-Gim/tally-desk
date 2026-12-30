"""템플릿마다 하나씩 있는 체험용 샘플. 가상 자료라 주소에 템플릿 ID를 써도 됨."""

from pathlib import Path
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.api.sources import SourceInfo, add_source
from app.api.state import AppState, State
from app.errors import UserError
from app.templates import find_template

_DIRECTORY = Path(__file__).parent.parent / "samples"
_MEDIA_TYPES = {
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".csv": "text/csv",
}

router = APIRouter(prefix="/samples", tags=["샘플"])


class SampleRequest(BaseModel):
    template_id: str = Field(max_length=100)


class SamplePair(BaseModel):
    left: SourceInfo
    right: SourceInfo


def _find_sample(template_id: str, side: Literal["left", "right"]) -> tuple[str, Path]:
    """보여줄 이름과 저장소에 든 파일. 경로는 등록된 템플릿으로만 만듦."""
    template = find_template(template_id)
    name = getattr(template, f"{side}_sample") if template else None
    if name is None:
        raise UserError("not_found", "샘플이 없는 템플릿입니다.", "다른 템플릿을 골라 주세요.")
    return name, _DIRECTORY / template.id / f"{side}{Path(name).suffix}"


def _load(state: AppState, template_id: str) -> SamplePair:
    files = [_find_sample(template_id, side) for side in ("left", "right")]
    left, right = (add_source(state, name, path.read_bytes(), "file") for name, path in files)
    return SamplePair(left=left, right=right)


@router.post("/load")
async def load_sample(body: SampleRequest, state: State) -> SamplePair:
    """올린 파일과 똑같이 다뤄 앞 단계로 돌아가 설정을 바꿀 수 있음."""
    return await state.worker.run(_load, state, body.template_id)


@router.get("/{template_id}/{side}")
async def download_sample(template_id: str, side: Literal["left", "right"]) -> FileResponse:
    name, path = _find_sample(template_id, side)
    return FileResponse(
        path,
        media_type=_MEDIA_TYPES[path.suffix],
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"},
    )
