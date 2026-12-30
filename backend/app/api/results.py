"""보관 중인 결과를 필요한 만큼 나눠 조회. ID와 검색어는 접속 로그에 남지 않게 본문으로 받음."""

import threading
from collections import OrderedDict
from dataclasses import dataclass, field

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.api.state import AppState, State
from app.compare.columns import column_name_key
from app.compare.models import (
    AmountPair,
    Category,
    CompareMode,
    CompareResult,
    DataIssue,
    IssueCode,
    ReviewReason,
)
from app.compare.money import MoneyColumn, MoneyTotals
from app.compare.rate import ChangeRate, RateProblem
from app.compare.summary import Summary
from app.compare.view import Field as ViewField
from app.compare.view import FieldStatus, ResultView, SortKey, ViewQuery
from app.store import NotFoundError
from app.table import Sheet, Table, cell_to_text
from app.templates import default_names

MAX_PAGE_SIZE = 200
# 펼친 묶음에서 한 번에 보내는 원본 행 수
DETAIL_ROWS = 100
# 스크롤하며 쪽을 넘길 때 다시 고르고 정렬하지 않도록 기억하는 조건 수
MAX_CACHED_VIEWS = 4
_OTHER_VALUES = 3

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
    left: Table
    right: Table
    # 표가 시트의 값을 함께 쓰므로 보관량을 셀 때 같은 시트로 세려고 잡아둠
    sheets: tuple[Sheet, Sheet]
    result: CompareResult
    summary: Summary
    money: tuple[MoneyTotals, ...]
    value_columns: tuple[tuple[str, str], ...]
    view: ResultView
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


class MoneyModel(BaseModel):
    column: ColumnNamesModel
    net: str
    increase: str
    decrease: str
    left_only: str
    right_only: str
    unknown: int


class ResultInfo(BaseModel):
    id: str
    mode: CompareMode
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


class RateModel(BaseModel):
    percent: str | None
    problem: RateProblem | None


class FieldModel(BaseModel):
    left_column: str
    right_column: str
    before: str
    after: str
    status: FieldStatus
    amount_diff: str | None
    rate: RateModel | None


class NamedValue(BaseModel):
    name: str
    value: str


class ItemModel(BaseModel):
    # 자세히 볼 때 쓰는 위치. 조건이 바뀌어도 같음
    index: int
    # 데이터 문제면 None
    category: Category | None
    issue: IssueCode | None
    # 데이터 문제가 있는 열 이름
    issue_columns: list[str]
    review_reason: ReviewReason | None
    partner_mismatch: bool
    day_diff: int | None
    key: str
    # 앞의 행 번호 몇 개와 전체 행 수
    left_numbers: list[int]
    right_numbers: list[int]
    left_count: int
    right_count: int
    # 값이 다르거나 표기만 다른 열
    fields: list[FieldModel]
    other_values: list[NamedValue]
    left_amount: str | None
    right_amount: str | None
    amount_diff: str | None


class ItemPage(BaseModel):
    total: int
    items: list[ItemModel]


class DetailRequest(ResultRef):
    issues: bool = False
    index: int = Field(ge=0)
    offset: int = Field(default=0, ge=0)


class RowModel(BaseModel):
    number: int
    values: list[str]


class SideRows(BaseModel):
    columns: list[str]
    total: int
    rows: list[RowModel]


class Detail(BaseModel):
    fields: list[FieldModel]
    left: SideRows
    right: SideRows


@router.post("/summary")
async def get_summary(body: ResultRef, state: State) -> ResultInfo:
    return result_info(state, body.result_id)


@router.post("/items")
async def list_items(body: ItemsRequest, state: State) -> ItemPage:
    stored = state.store.get(body.result_id, StoredResult)
    return await state.worker.run(_item_page, stored, body)


@router.post("/detail")
async def get_detail(body: DetailRequest, state: State) -> Detail:
    stored = state.store.get(body.result_id, StoredResult)
    return await state.worker.run(_detail, stored, body)


@router.post("/discard", status_code=204)
async def discard_result(body: ResultRef, state: State) -> None:
    state.store.delete(body.result_id)


def result_info(state: AppState, result_id: str) -> ResultInfo:
    stored = state.store.get(result_id, StoredResult)
    summary = stored.summary
    return ResultInfo(
        id=result_id,
        mode=stored.result.mode,
        summary=SummaryModel(
            total=summary.total,
            counts=summary.counts,
            issue_rows=summary.issue_rows,
            issues=len(stored.result.issues),
            left_rows=summary.left_rows,
            right_rows=summary.right_rows,
            partner_mismatches=summary.partner_mismatches,
        ),
        money=[
            MoneyModel(
                column=_column_names(totals.column),
                net=cell_to_text(totals.net),
                increase=cell_to_text(totals.increase),
                decrease=cell_to_text(totals.decrease),
                left_only=cell_to_text(totals.left_only),
                right_only=cell_to_text(totals.right_only),
                unknown=totals.unknown,
            )
            for totals in stored.money
        ],
        main_money=_main_money(stored.money),
        value_columns=[
            ColumnNamesModel(left=left, right=right) for left, right in stored.value_columns
        ],
        expires_in=state.store.seconds_left(result_id),
    )


def _side_names(column: MoneyColumn, side: str) -> tuple[str, ...]:
    value = getattr(column, side)
    return value.columns if isinstance(column, AmountPair) else (value,)


def _column_names(column: MoneyColumn) -> ColumnNamesModel:
    return ColumnNamesModel(
        left=", ".join(_side_names(column, "left")), right=", ".join(_side_names(column, "right"))
    )


def _main_money(money: tuple[MoneyTotals, ...]) -> int:
    """합계 성격의 이름을 먼저 찾고 없으면 첫 금액 열을 대표로 씀."""
    names = [column_name_key(_column_names(totals.column).left) for totals in money]
    for word in default_names().main_amount:
        if (key := column_name_key(word)) in names:
            return names.index(key)
    return 0


def _text(value: object) -> str | None:
    return None if value is None else cell_to_text(value)


def _rate(rate: ChangeRate | None) -> RateModel | None:
    # 소수 둘째 자리의 0도 보여주려고 그대로 문자열로 바꿈
    return rate and RateModel(
        percent=None if rate.percent is None else str(rate.percent), problem=rate.problem
    )


def _fields(fields: list[ViewField]) -> list[FieldModel]:
    return [
        FieldModel(
            left_column=item.left_column,
            right_column=item.right_column,
            before=item.before,
            after=item.after,
            status=item.status,
            amount_diff=_text(item.amount_diff),
            rate=_rate(item.rate),
        )
        for item in fields
    ]


def _numbers(table: Table, rows: tuple[int, ...]) -> list[int]:
    return [table.rows[row].number for row in rows[:3]]


def _item_page(stored: StoredResult, body: ItemsRequest) -> ItemPage:
    query = body.query.to_engine()
    found = stored.cache.select(stored.view, query)
    return ItemPage(
        total=len(found),
        items=[
            _item(stored, query, index) for index in found[body.offset : body.offset + body.limit]
        ],
    )


def _item(stored: StoredResult, query: ViewQuery, index: int) -> ItemModel:
    view = stored.view
    entry = view.entry(query.issues, index)
    before, after = view.amounts(entry, query.money_column)
    common = {
        "index": index,
        "key": view.key_text(entry),
        "left_numbers": _numbers(stored.left, entry.left_rows),
        "right_numbers": _numbers(stored.right, entry.right_rows),
        "left_count": len(entry.left_rows),
        "right_count": len(entry.right_rows),
        "other_values": [
            NamedValue(name=name, value=value)
            for name, value in view.other_values(entry, _OTHER_VALUES)
        ],
    }
    if isinstance(entry, DataIssue):
        side = "left" if entry.left_rows else "right"
        names = [name for column in entry.columns for name in _side_names(column, side)]
        return ItemModel(
            **common,
            category=None,
            issue=entry.code,
            issue_columns=names,
            review_reason=None,
            partner_mismatch=False,
            day_diff=None,
            fields=[],
            left_amount=None,
            right_amount=None,
            amount_diff=None,
        )
    return ItemModel(
        **common,
        category=entry.category,
        issue=None,
        issue_columns=[],
        review_reason=entry.review_reason,
        partner_mismatch=entry.partner_mismatch,
        day_diff=entry.day_diff,
        fields=_fields(
            [item for item in view.fields(entry) if item.status is not FieldStatus.SAME]
        ),
        left_amount=_text(before),
        right_amount=_text(after),
        amount_diff=None if before is None or after is None else _text(after - before),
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
    entry = stored.view.entry(body.issues, body.index)
    if entry is None:
        raise NotFoundError
    return Detail(
        fields=_fields(stored.view.fields(entry)),
        left=_side_rows(stored.left, entry.left_rows, body.offset),
        right=_side_rows(stored.right, entry.right_rows, body.offset),
    )
