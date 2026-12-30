import datetime as dt

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.api.results import MAX_CACHED_VIEWS, ResultInfo, StoredResult, result_info
from app.api.schemas import ColumnName, SettingsModel
from app.api.sources import load_sheet
from app.api.state import AppState, State
from app.compare.models import CompareMode
from app.compare.money import total_money
from app.compare.settings import run_compare
from app.compare.summary import summarize
from app.compare.view import ResultView
from app.errors import UserError
from app.readers import build_table, guess_header_row
from app.readers.limits import MAX_COLUMNS
from app.report.model import KST, Report, SourceNote
from app.report.names import make_names
from app.store import Parts
from app.table import Sheet, Table
from app.templates import Template, all_templates, find_template
from app.templates.keep import keep_settings
from app.templates.suggest import suggest_settings

# 결과 항목 하나가 차지하는 메모리 어림값
_ITEM_BYTES = 600

router = APIRouter(tags=["비교"])


class TemplateInfo(BaseModel):
    id: str
    name: str
    description: str
    mode: CompareMode
    left_label: str
    right_label: str
    # 금액이 두 열일 때 부르는 말. 통장은 입금과 출금, 장부는 차변과 대변
    left_terms: tuple[str, str]
    right_terms: tuple[str, str]
    # 체험용 샘플 파일 이름. 없으면 null
    left_sample: str | None
    right_sample: str | None


class TableRef(BaseModel):
    source_id: str = Field(max_length=100)
    sheet: str | None = Field(default=None, max_length=200)
    header_row: int | None = Field(default=None, ge=1)


class PreviousSettings(BaseModel):
    """시트나 헤더를 바꾸기 전의 설정과 그때 있던 열."""

    settings: SettingsModel
    left_columns: list[ColumnName] = Field(max_length=MAX_COLUMNS)
    right_columns: list[ColumnName] = Field(max_length=MAX_COLUMNS)


class SuggestRequest(BaseModel):
    left: TableRef
    right: TableRef
    mode: CompareMode
    template_id: str | None = Field(default=None, max_length=100)
    previous: PreviousSettings | None = None


class CompareRequest(BaseModel):
    left: TableRef
    right: TableRef
    # 결과에 쓸 이름을 정함
    template_id: str | None = Field(default=None, max_length=100)
    settings: SettingsModel


@router.get("/templates")
async def list_templates() -> list[TemplateInfo]:
    return [TemplateInfo.model_validate(item.model_dump()) for item in all_templates()]


@router.post("/settings/suggest")
async def suggest(body: SuggestRequest, state: State) -> SettingsModel:
    return await state.worker.run(_suggest, state, body)


@router.post("/results")
async def create_result(body: CompareRequest, state: State) -> ResultInfo:
    return await state.worker.run(_compare, state, body)


def _load_table(state: AppState, ref: TableRef) -> tuple[Table, Sheet, Parts, str]:
    source, sheet = load_sheet(state, ref.source_id, ref.sheet)
    table = build_table(sheet, ref.header_row, state.limits.read)
    return table, sheet, source.sheet_parts(sheet.name), source.label


def _find_template(template_id: str | None) -> Template | None:
    if template_id is None:
        return None
    if template := find_template(template_id):
        return template
    raise UserError("template_not_found", "없는 템플릿입니다.", "템플릿을 다시 골라 주세요.")


def _source_note(label: str, sheet: Sheet, ref: TableRef) -> SourceNote:
    return SourceNote(label, sheet.name, ref.header_row or guess_header_row(sheet))


def _suggest(state: AppState, body: SuggestRequest) -> SettingsModel:
    template = _find_template(body.template_id)
    left, *_ = _load_table(state, body.left)
    right, *_ = _load_table(state, body.right)
    settings = suggest_settings(left, right, body.mode, template)
    # 방식이 달라졌으면 이전 설정은 쓸 수 없음
    if body.previous and body.previous.settings.mode is body.mode:
        settings = keep_settings(
            body.previous.settings.to_engine(),
            (body.previous.left_columns, body.previous.right_columns),
            settings,
            left,
            right,
        )
    return SettingsModel.of(settings)


def _compare(state: AppState, body: CompareRequest) -> ResultInfo:
    template = _find_template(body.template_id)
    left, left_sheet, left_parts, left_label = _load_table(state, body.left)
    right, right_sheet, right_parts, right_label = _load_table(state, body.right)
    settings = body.settings.to_engine()
    result = run_compare(left, right, settings)
    report = Report(
        left,
        right,
        _source_note(left_label, left_sheet, body.left),
        _source_note(right_label, right_sheet, body.right),
        settings,
        result,
        summarize(result, left, right),
        total_money(left, right, settings, result),
        make_names(settings.mode, template, left_label, right_label),
        ResultView(left, right, settings, result),
        dt.datetime.now(KST),
    )
    stored = StoredResult(report, (left_sheet, right_sheet))
    # 열 이름이 데이터보다 넓으면 표가 행을 새로 만듦
    row_bytes = sum((80 + 8 * len(table.columns)) * len(table.rows) for table in (left, right))
    entries = len(result.items) + len(result.issues) + sum(len(i.changes) for i in result.items)
    own_bytes = row_bytes + entries * (_ITEM_BYTES + 8 * MAX_CACHED_VIEWS)
    parts = {**left_parts, **right_parts, id(stored): own_bytes}
    return result_info(state, state.store.put(stored, parts))
