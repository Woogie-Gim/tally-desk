from collections.abc import Iterable
from typing import Annotated, Literal
from urllib.parse import unquote

from fastapi import APIRouter, Header, Request
from pydantic import BaseModel, Field

from app.api.state import AppState, State
from app.body import read_limited
from app.errors import UserError
from app.google_sheets import download_csv, parse_link
from app.readers import ReadError, build_table, guess_header_row
from app.sources import SourceFile
from app.store import StoreFullError
from app.table import Sheet, cell_to_text

PREVIEW_ROWS = 20
_MAX_PREVIEW_TEXT = 200

router = APIRouter(prefix="/sources", tags=["파일"])


class ErrorBody(BaseModel):
    code: str
    message: str
    solution: str

    @classmethod
    def of(cls, error: UserError) -> "ErrorBody":
        return cls(code=error.code, message=error.message, solution=error.solution)


class ColumnInfo(BaseModel):
    name: str
    # 계산값 없는 수식이 있는 행 수. 0보다 크면 비교에 쓸 수 없음
    uncalculated_rows: int


class PreviewRow(BaseModel):
    number: int
    values: list[str]


class Preview(BaseModel):
    sheet: str
    header_row: int | None
    guessed_header_row: int | None
    columns: list[ColumnInfo]
    data_rows: int
    rows: list[PreviewRow]
    warnings: list[str]
    # 시트는 열었지만 지금 설정으로 비교할 수 없는 이유
    problem: ErrorBody | None


class SourceInfo(BaseModel):
    id: str
    # 구글시트는 화면에 보이는 값이라 반올림 안내가 필요
    origin: Literal["file", "google_sheet"]
    label: str
    format: str
    sheets: list[str]
    expires_in: int
    preview: Preview


class GoogleSheetRequest(BaseModel):
    url: str = Field(max_length=2000)


class SourceRef(BaseModel):
    """ID는 접속 로그에 남지 않도록 주소가 아닌 본문으로 받음."""

    source_id: str = Field(max_length=100)


class PreviewRequest(SourceRef):
    sheet: str | None = Field(default=None, max_length=200)
    header_row: int | None = Field(default=None, ge=1)


def make_preview(sheet: Sheet, header_row: int | None) -> Preview:
    guessed = guess_header_row(sheet)
    preview = Preview(
        sheet=sheet.name,
        header_row=header_row or guessed,
        guessed_header_row=guessed,
        columns=[],
        data_rows=0,
        rows=[
            PreviewRow(
                number=row.number,
                values=[cell_to_text(value)[:_MAX_PREVIEW_TEXT] for value in row.values],
            )
            for row in sheet.rows[:PREVIEW_ROWS]
        ],
        warnings=[],
        problem=None,
    )
    try:
        table = build_table(sheet, header_row)
    except ReadError as error:
        preview.problem = ErrorBody.of(error)
        return preview
    preview.data_rows = len(table.rows)
    preview.columns = [
        ColumnInfo(name=name, uncalculated_rows=len(table.uncalculated.get(name, ())))
        for name in table.columns
    ]
    if table.uncalculated:
        count = sum(len(rows) for rows in table.uncalculated.values())
        preview.warnings.append(
            f"계산된 값이 없는 수식이 {count:,}개 있습니다({_join_names(table.uncalculated)}). "
            "이 열을 비교에 쓰려면 엑셀에서 열어 저장한 뒤 다시 올려 주세요."
        )
    return preview


def _join_names(names: Iterable[str]) -> str:
    first, *rest = names
    return f"{first} 외 {len(rest)}개 열" if rest else f"{first} 열"


def _empty_preview(sheet: str, error: ReadError) -> Preview:
    return Preview(
        sheet=sheet,
        header_row=None,
        guessed_header_row=None,
        columns=[],
        data_rows=0,
        rows=[],
        warnings=[],
        problem=ErrorBody.of(error),
    )


def _add_source(
    state: AppState, filename: str, data: bytes, origin: Literal["file", "google_sheet"]
) -> SourceInfo:
    label = "구글시트" if origin == "google_sheet" else filename
    source = SourceFile(filename, data, label)
    try:
        preview = make_preview(source.sheet(), None)
    except ReadError as error:
        # 시트가 여러 개면 첫 시트를 못 읽어도 다른 시트를 고를 수 있음
        if len(source.sheet_names) < 2:
            raise
        preview = _empty_preview(source.sheet_names[0], error)
    source_id = state.store.put(source, source.parts())
    return SourceInfo(
        id=source_id,
        origin=origin,
        label=source.label,
        format=source.format,
        sheets=list(source.sheet_names),
        expires_in=state.store.seconds_left(source_id),
        preview=preview,
    )


def load_sheet(state: AppState, source_id: str, name: str | None) -> tuple[SourceFile, Sheet]:
    """보관 중인 파일에서 시트를 꺼냄. 처음 여는 시트면 읽고 늘어난 크기를 반영."""
    source = state.store.get(source_id, SourceFile)
    known = source.has_sheet(name)
    sheet = source.sheet(name)
    if not known:
        try:
            state.store.resize(source_id, source.parts())
        except StoreFullError:
            source.forget(sheet.name)
            raise
    return source, sheet


def _preview_source(state: AppState, request: PreviewRequest) -> Preview:
    try:
        _, sheet = load_sheet(state, request.source_id, request.sheet)
    except ReadError as error:
        return _empty_preview(request.sheet or "", error)
    return make_preview(sheet, request.header_row)


@router.post("/file")
async def upload_file(
    request: Request, state: State, x_filename: Annotated[str, Header(max_length=2000)]
) -> SourceInfo:
    """본문에 파일 내용을 그대로 받음.

    multipart는 큰 파일을 디스크 임시 파일로 내리므로 쓰지 않음. 파일 이름은 접속 로그에
    남지 않도록 주소가 아닌 헤더(퍼센트 인코딩)로 받음.
    """
    data = await read_limited(request.stream(), request.headers.get("content-length"))
    return await state.worker.run(_add_source, state, unquote(x_filename), data, "file")


@router.post("/google-sheet")
async def load_google_sheet(body: GoogleSheetRequest, state: State) -> SourceInfo:
    data = await download_csv(state.http, parse_link(body.url))
    return await state.worker.run(_add_source, state, "sheet.csv", data, "google_sheet")


@router.post("/preview")
async def preview_source(body: PreviewRequest, state: State) -> Preview:
    return await state.worker.run(_preview_source, state, body)


@router.post("/discard", status_code=204)
async def discard_source(body: SourceRef, state: State) -> None:
    state.store.delete(body.source_id)
