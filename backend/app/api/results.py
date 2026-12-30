"""보관 중인 결과를 필요한 만큼 나눠 조회. ID와 검색어는 접속 로그에 남지 않게 본문으로 받음."""

import datetime as dt
import threading
from collections import OrderedDict
from dataclasses import asdict, dataclass, field
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field

from app.api.state import AppState, State
from app.compare.columns import column_name_key
from app.compare.models import (
    Category,
    CompareMode,
    ResultItem,
)
from app.compare.money import MoneyTotals
from app.compare.view import FieldStatus, ResultView, SortKey, ViewQuery
from app.report.csv_file import write_csv
from app.report.lines import DisplayLine, field_lines, item_lines
from app.report.model import KST, Report, file_name
from app.report.names import money_lines, money_name, money_word, side_columns
from app.report.texts import reason_of
from app.report.xlsx_file import write_xlsx
from app.store import NotFoundError
from app.table import Sheet, Table, cell_to_text
from app.templates import default_names

MAX_PAGE_SIZE = 200
# 펼친 묶음에서 한 번에 보내는 원본 행 수
DETAIL_ROWS = 100
# 스크롤하며 쪽을 넘길 때 다시 고르고 정렬하지 않도록 기억하는 조건 수
MAX_CACHED_VIEWS = 4

_MEDIA_TYPES = {
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "csv": "text/csv; charset=utf-8",
}

router = APIRouter(prefix="/results", tags=["결과"])


@dataclass(slots=True)
class ViewCache:
    _found: OrderedDict[ViewQuery, list[int]] = field(default_factory=OrderedDict)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def select(self, view: ResultView, query: ViewQuery) -> list[int]:
        with self._lock:
            if query in self._found:
                self._found.move_to_end(query)
                return self._found[query]
        found = view.select(query)
        with self._lock:
            self._found[query] = found
            while len(self._found) > MAX_CACHED_VIEWS:
                self._found.popitem(last=False)
        return found


@dataclass(frozen=True, slots=True)
class StoredResult:
    report: Report
    # 표가 시트의 값을 함께 쓰므로 보관량을 셀 때 같은 시트로 세려고 잡아둠
    sheets: tuple[Sheet, Sheet]
    cache: ViewCache = field(default_factory=ViewCache)


class ResultRef(BaseModel):
    result_id: str = Field(max_length=100)


class SummaryModel(BaseModel):
    # 분류별 건수의 합과 같음. 데이터 문제는 포함하지 않음
    total: int
    counts: dict[Category, int]
    issue_rows: int
    # 데이터 문제 목록의 건수. 중복은 여러 행이 한 건
    issues: int
    left_rows: int
    right_rows: int
    partner_mismatches: int


class ColumnNamesModel(BaseModel):
    left: str
    right: str


class MoneyLineModel(BaseModel):
    label: str
    value: str
    # 양수에도 부호를 붙여 보여줄 값
    signed: bool


class MoneyModel(BaseModel):
    column: str
    # 금액 또는 수량
    word: str
    # 첫 줄은 항상 순 차이
    lines: list[MoneyLineModel]
    unknown: int


class ResultInfo(BaseModel):
    id: str
    mode: CompareMode
    # 결과에서 두 파일을 부르는 이름과 분류 이름
    names: ColumnNamesModel
    categories: dict[Category, str]
    summary: SummaryModel
    # 금액 열이 없으면 빈 목록
    money: list[MoneyModel]
    main_money: int
    value_columns: list[ColumnNamesModel]
    expires_in: int


class QueryModel(BaseModel):
    issues: bool = False
    categories: list[Category] = Field(default=list(Category), max_length=len(Category))
    partner_mismatch: bool = False
    changed_column: int | None = Field(default=None, ge=0)
    search: str = Field(default="", max_length=200)
    sort: SortKey = SortKey.PRIORITY
    descending: bool = False
    money_column: int = Field(default=0, ge=0)

    def to_engine(self) -> ViewQuery:
        values = self.model_dump()
        return ViewQuery(**{**values, "categories": frozenset(self.categories)})


class ItemsRequest(ResultRef):
    query: QueryModel = QueryModel()
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=100, ge=1, le=MAX_PAGE_SIZE)


class LineModel(BaseModel):
    name: str
    before: str
    after: str
    status: FieldStatus | None
    difference: str
    note: str
    numeric: bool


class ItemModel(BaseModel):
    # 자세히 볼 때 쓰는 위치. 조건이 바뀌어도 같음
    index: int
    # 데이터 문제면 None
    category: Category | None
    # 확인 필요나 데이터 문제로 나눈 이유
    reason: str | None
    partner_mismatch: bool
    key: str
    # 앞의 행 번호 몇 개와 전체 행 수
    left_numbers: list[int]
    right_numbers: list[int]
    left_count: int
    right_count: int
    # 값이 다르거나 표기만 다른 열. 한쪽에만 있으면 알아볼 수 있는 값 몇 개
    lines: list[LineModel]


class ItemPage(BaseModel):
    total: int
    items: list[ItemModel]


class DetailRequest(ResultRef):
    issues: bool = False
    index: int = Field(ge=0)
    offset: int = Field(default=0, ge=0)


class ExportRequest(ResultRef):
    format: Literal["xlsx", "csv"]
    include_matches: bool = False


class RowModel(BaseModel):
    number: int
    values: list[str]


class SideRows(BaseModel):
    columns: list[str]
    total: int
    rows: list[RowModel]


class Detail(BaseModel):
    # 견준 열 전체. 값은 원본 그대로
    fields: list[LineModel]
    left: SideRows
    right: SideRows


@router.post("/summary")
async def get_summary(body: ResultRef, state: State) -> ResultInfo:
    return result_info(state, body.result_id)


@router.post("/items")
async def list_items(body: ItemsRequest, state: State) -> ItemPage:
    stored = state.store.get(body.result_id, StoredResult)
    return await state.worker.run_light(_item_page, stored, body)


@router.post("/detail")
async def get_detail(body: DetailRequest, state: State) -> Detail:
    stored = state.store.get(body.result_id, StoredResult)
    return await state.worker.run_light(_detail, stored, body)


@router.post("/export")
async def export_result(body: ExportRequest, state: State) -> Response:
    """화면의 필터와 관계없이 전체 결과를 파일로 만듦."""
    report = state.store.get(body.result_id, StoredResult).report
    now = dt.datetime.now(KST)
    content = await state.worker.run(_export, report, body, now, state.limits.export_cells)
    name = quote(file_name(report, body.format, now))
    return Response(
        content,
        media_type=_MEDIA_TYPES[body.format],
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{name}",
            "Cache-Control": "no-store",
        },
    )


@router.post("/discard", status_code=204)
async def discard_result(body: ResultRef, state: State) -> None:
    state.store.delete(body.result_id)


def _export(report: Report, body: ExportRequest, now: dt.datetime, max_cells: int) -> bytes:
    if body.format == "csv":
        return write_csv(report, include_matches=body.include_matches)
    return write_xlsx(
        report, include_matches=body.include_matches, saved_at=now, max_cells=max_cells
    )


def result_info(state: AppState, result_id: str) -> ResultInfo:
    stored = state.store.get(result_id, StoredResult)
    report = stored.report
    summary, names = report.summary, report.names
    return ResultInfo(
        id=result_id,
        mode=report.settings.mode,
        names=ColumnNamesModel(left=names.left, right=names.right),
        categories=names.categories,
        summary=SummaryModel(
            total=summary.total,
            counts=summary.counts,
            issue_rows=summary.issue_rows,
            issues=len(report.result.issues),
            left_rows=summary.left_rows,
            right_rows=summary.right_rows,
            partner_mismatches=summary.partner_mismatches,
        ),
        money=[
            MoneyModel(
                column=money_name(totals.column),
                word=money_word(totals.column),
                lines=[
                    MoneyLineModel(
                        label=line.label, value=cell_to_text(line.value), signed=line.signed
                    )
                    for line in money_lines(totals, names)
                ],
                unknown=totals.unknown,
            )
            for totals in report.money
        ],
        main_money=_main_money(report.money),
        value_columns=[
            ColumnNamesModel(left=pair.left, right=pair.right)
            for pair in report.settings.value_pairs
            if report.settings.mode is CompareMode.CHANGES
        ],
        expires_in=state.store.seconds_left(result_id),
    )


def _main_money(money: tuple[MoneyTotals, ...]) -> int:
    """합계 성격의 이름을 먼저 찾고 없으면 첫 금액 열을 대표로 씀."""
    names = [column_name_key(side_columns(totals.column, "left")[0]) for totals in money]
    for word in default_names().main_amount:
        if (key := column_name_key(word)) in names:
            return names.index(key)
    return 0


def _lines(lines: list[DisplayLine]) -> list[LineModel]:
    return [LineModel.model_validate(asdict(line)) for line in lines]


def _numbers(table: Table, rows: tuple[int, ...]) -> list[int]:
    return [table.rows[row].number for row in rows[:3]]


def _item_page(stored: StoredResult, body: ItemsRequest) -> ItemPage:
    query = body.query.to_engine()
    found = stored.cache.select(stored.report.view, query)
    return ItemPage(
        total=len(found),
        items=[
            _item(stored, query, index) for index in found[body.offset : body.offset + body.limit]
        ],
    )


def _item(stored: StoredResult, query: ViewQuery, index: int) -> ItemModel:
    report = stored.report
    view = report.view
    entry = view.entry(query.issues, index)
    is_item = isinstance(entry, ResultItem)
    return ItemModel(
        index=index,
        category=entry.category if is_item else None,
        reason=reason_of(entry),
        partner_mismatch=is_item and entry.partner_mismatch,
        key=view.key_text(entry),
        left_numbers=_numbers(report.left, entry.left_rows),
        right_numbers=_numbers(report.right, entry.right_rows),
        left_count=len(entry.left_rows),
        right_count=len(entry.right_rows),
        lines=_lines(item_lines(view, entry, report.names)),
    )


def _side_rows(table: Table, rows: tuple[int, ...], offset: int) -> SideRows:
    return SideRows(
        columns=list(table.columns),
        total=len(rows),
        rows=[
            RowModel(
                number=table.rows[row].number,
                values=[cell_to_text(value) for value in table.rows[row].values],
            )
            for row in rows[offset : offset + DETAIL_ROWS]
        ],
    )


def _detail(stored: StoredResult, body: DetailRequest) -> Detail:
    report = stored.report
    entry = report.view.entry(body.issues, body.index)
    if entry is None:
        raise NotFoundError
    return Detail(
        fields=_lines(field_lines(report.view.fields(entry))),
        left=_side_rows(report.left, entry.left_rows, body.offset),
        right=_side_rows(report.right, entry.right_rows, body.offset),
    )
