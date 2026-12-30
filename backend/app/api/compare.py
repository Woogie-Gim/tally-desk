from dataclasses import dataclass
from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from app.api.schemas import SettingsModel
from app.api.sources import load_sheet
from app.api.state import AppState, State
from app.compare.models import (
    AmountPair,
    Category,
    ColumnPair,
    CompareMode,
    CompareResult,
    IssueCode,
)
from app.compare.settings import run_compare
from app.compare.summary import Summary, summarize
from app.errors import UserError
from app.readers import build_table
from app.store import Parts
from app.table import Sheet, Table, cell_to_text
from app.templates import all_templates, find_template
from app.templates.suggest import suggest_settings

# 결과 항목 하나가 차지하는 메모리 어림값
_ITEM_BYTES = 600
MAX_PAGE_SIZE = 200

router = APIRouter(tags=["비교"])


@dataclass(frozen=True, slots=True)
class StoredResult:
    left: Table
    right: Table
    # 표가 시트의 값을 함께 쓰므로 보관량을 셀 때 같은 시트로 세려고 잡아둠
    sheets: tuple[Sheet, Sheet]
    result: CompareResult
    summary: Summary


class TemplateInfo(BaseModel):
    id: str
    name: str
    description: str
    mode: CompareMode
    left_label: str
    right_label: str


class TableRef(BaseModel):
    source_id: str = Field(max_length=100)
    sheet: str | None = Field(default=None, max_length=200)
    header_row: int | None = Field(default=None, ge=1)


class SuggestRequest(BaseModel):
    left: TableRef
    right: TableRef
    mode: CompareMode
    template_id: str | None = Field(default=None, max_length=100)


class CompareRequest(BaseModel):
    left: TableRef
    right: TableRef
    settings: SettingsModel


class SummaryModel(BaseModel):
    # 분류별 건수의 합과 같음. 데이터 문제는 포함하지 않음
    total: int
    counts: dict[Category, int]
    issue_rows: int
    left_rows: int
    right_rows: int
    partner_mismatches: int


class ResultInfo(BaseModel):
    id: str
    mode: CompareMode
    summary: SummaryModel
    left_columns: list[str]
    right_columns: list[str]
    expires_in: int


class RowModel(BaseModel):
    number: int
    # left_columns, right_columns와 같은 순서의 원본 값
    values: list[str]


class ChangeModel(BaseModel):
    left_column: str
    right_column: str
    before: str
    after: str
    amount_diff: str | None


class ItemModel(BaseModel):
    category: Category
    left_rows: list[RowModel]
    right_rows: list[RowModel]
    changes: list[ChangeModel]
    left_amount: str | None
    right_amount: str | None
    amount_diff: str | None
    day_diff: int | None
    partner_mismatch: bool


class IssueModel(BaseModel):
    code: IssueCode
    left_columns: list[str]
    right_columns: list[str]
    left_rows: list[RowModel]
    right_rows: list[RowModel]


class ItemPage(BaseModel):
    total: int
    items: list[ItemModel]


class IssuePage(BaseModel):
    total: int
    issues: list[IssueModel]


Offset = Annotated[int, Query(ge=0)]
Limit = Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)]


@router.get("/templates")
async def list_templates() -> list[TemplateInfo]:
    return [TemplateInfo.model_validate(item.model_dump()) for item in all_templates()]


@router.post("/settings/suggest")
async def suggest(body: SuggestRequest, state: State) -> SettingsModel:
    return await state.worker.run(_suggest, state, body)


@router.post("/results")
async def create_result(body: CompareRequest, state: State) -> ResultInfo:
    return await state.worker.run(_compare, state, body)


@router.get("/results/{result_id}")
async def get_result(result_id: str, state: State) -> ResultInfo:
    return _result_info(state, result_id)


@router.get("/results/{result_id}/items")
async def list_items(
    result_id: str,
    state: State,
    category: Category | None = None,
    offset: Offset = 0,
    limit: Limit = 50,
) -> ItemPage:
    stored = state.store.get(result_id, StoredResult)
    return await state.worker.run(_item_page, stored, category, offset, limit)


@router.get("/results/{result_id}/issues")
async def list_issues(
    result_id: str, state: State, offset: Offset = 0, limit: Limit = 50
) -> IssuePage:
    stored = state.store.get(result_id, StoredResult)
    return await state.worker.run(_issue_page, stored, offset, limit)


@router.delete("/results/{result_id}", status_code=204)
async def delete_result(result_id: str, state: State) -> None:
    state.store.delete(result_id)


def _load_table(state: AppState, ref: TableRef) -> tuple[Table, Sheet, Parts]:
    source, sheet = load_sheet(state, ref.source_id, ref.sheet)
    return build_table(sheet, ref.header_row), sheet, source.sheet_parts(sheet.name)


def _suggest(state: AppState, body: SuggestRequest) -> SettingsModel:
    template = None
    if body.template_id is not None:
        template = find_template(body.template_id)
        if template is None:
            raise UserError(
                "template_not_found", "없는 템플릿입니다.", "템플릿을 다시 골라 주세요."
            )
    left, _, _ = _load_table(state, body.left)
    right, _, _ = _load_table(state, body.right)
    return SettingsModel.of(suggest_settings(left, right, body.mode, template))


def _compare(state: AppState, body: CompareRequest) -> ResultInfo:
    left, left_sheet, left_parts = _load_table(state, body.left)
    right, right_sheet, right_parts = _load_table(state, body.right)
    result = run_compare(left, right, body.settings.to_engine())
    stored = StoredResult(
        left, right, (left_sheet, right_sheet), result, summarize(result, left, right)
    )
    own_bytes = _ITEM_BYTES * (len(result.items) + len(result.issues)) + sum(
        # 열 이름이 데이터보다 넓으면 표가 행을 새로 만듦
        80 + 8 * len(table.columns)
        for table in (left, right)
        for _ in table.rows
    )
    changes = sum(len(item.changes) for item in result.items) * _ITEM_BYTES
    parts = {**left_parts, **right_parts, id(stored): own_bytes + changes}
    return _result_info(state, state.store.put(stored, parts))


def _result_info(state: AppState, result_id: str) -> ResultInfo:
    stored = state.store.get(result_id, StoredResult)
    summary = stored.summary
    return ResultInfo(
        id=result_id,
        mode=stored.result.mode,
        summary=SummaryModel(
            total=summary.total,
            counts=summary.counts,
            issue_rows=summary.issue_rows,
            left_rows=summary.left_rows,
            right_rows=summary.right_rows,
            partner_mismatches=summary.partner_mismatches,
        ),
        left_columns=list(stored.left.columns),
        right_columns=list(stored.right.columns),
        expires_in=state.store.seconds_left(result_id),
    )


def _rows(table: Table, indexes: tuple[int, ...]) -> list[RowModel]:
    return [
        RowModel(
            number=table.rows[index].number,
            values=[cell_to_text(value) for value in table.rows[index].values],
        )
        for index in indexes
    ]


def _text(value: object) -> str | None:
    return None if value is None else cell_to_text(value)


def _item_page(
    stored: StoredResult, category: Category | None, offset: int, limit: int
) -> ItemPage:
    found = [item for item in stored.result.items if category in (None, item.category)]
    return ItemPage(
        total=len(found),
        items=[
            ItemModel(
                category=item.category,
                left_rows=_rows(stored.left, item.left_rows),
                right_rows=_rows(stored.right, item.right_rows),
                changes=[
                    ChangeModel(
                        left_column=change.column.left,
                        right_column=change.column.right,
                        before=cell_to_text(change.before),
                        after=cell_to_text(change.after),
                        amount_diff=_text(change.amount_diff),
                    )
                    for change in item.changes
                ],
                left_amount=_text(item.left_amount),
                right_amount=_text(item.right_amount),
                amount_diff=_text(item.amount_diff),
                day_diff=item.day_diff,
                partner_mismatch=item.partner_mismatch,
            )
            for item in found[offset : offset + limit]
        ],
    )


def _side_columns(columns: tuple[ColumnPair | AmountPair, ...], side: str) -> list[str]:
    names = []
    for pair in columns:
        value = getattr(pair, side)
        names.extend((value,) if isinstance(value, str) else value.columns)
    return names


def _issue_page(stored: StoredResult, offset: int, limit: int) -> IssuePage:
    issues = stored.result.issues
    return IssuePage(
        total=len(issues),
        issues=[
            IssueModel(
                code=issue.code,
                left_columns=_side_columns(issue.columns, "left") if issue.left_rows else [],
                right_columns=_side_columns(issue.columns, "right") if issue.right_rows else [],
                left_rows=_rows(stored.left, issue.left_rows),
                right_rows=_rows(stored.right, issue.right_rows),
            )
            for issue in issues[offset : offset + limit]
        ],
    )
