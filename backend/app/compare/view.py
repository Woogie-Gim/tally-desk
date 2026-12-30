"""결과를 화면에 보여줄 순서와 모양으로 바꿈. 필요한 만큼만 꺼내 씀."""

import re
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from app.compare.models import (
    AmountPair,
    AmountSource,
    Category,
    ColumnPair,
    CompareMode,
    CompareResult,
    DataIssue,
    ResultItem,
)
from app.compare.money import item_amounts, money_columns
from app.compare.rate import ChangeRate, change_rate
from app.compare.settings import CompareSettings
from app.compare.similarity import partner_name_key
from app.normalize import ColumnKind, NormalValue, normalize_value, unify_width
from app.table import Row, Table, cell_to_text, is_blank

# 사람이 먼저 봐야 하는 순서
_PRIORITY = {
    Category.REVIEW: 0,
    Category.CHANGED: 1,
    Category.LEFT_ONLY: 2,
    Category.RIGHT_ONLY: 3,
    Category.MATCH: 4,
}
_WIDE = re.compile("[\u3000\uff00-\uffef]")
_NUMERIC = re.compile(r"[0-9,.\-]*[0-9][0-9,.\-]*")
_MAX_RAW_VALUES = 3


class SortKey(StrEnum):
    PRIORITY = "priority"
    LEFT_ROW = "left_row"
    RIGHT_ROW = "right_row"
    KEY = "key"
    DIFFERENCE = "difference"


@dataclass(frozen=True, slots=True)
class ViewQuery:
    # 참이면 결과 항목 대신 데이터 문제를 봄
    issues: bool = False
    categories: frozenset[Category] = frozenset(Category)
    partner_mismatch: bool = False
    # 이 비교 열이 바뀐 항목만. CompareSettings.value_pairs의 위치
    changed_column: int | None = None
    search: str = ""
    sort: SortKey = SortKey.PRIORITY
    descending: bool = False
    # 금액 차이로 정렬할 때 쓸 금액 열의 위치
    money_column: int = 0


class FieldStatus(StrEnum):
    SAME = "same"
    # 표기는 다르지만 같은 값으로 봄
    NOTATION = "notation"
    DIFFERENT = "different"


@dataclass(frozen=True, slots=True)
class Field:
    """양쪽에서 견준 열 하나. 값은 표기 통일 전 원본."""

    left_column: str
    right_column: str
    before: str
    after: str
    status: FieldStatus
    amount_diff: Decimal | None = None
    rate: ChangeRate | None = None


class ResultView:
    def __init__(
        self, left: Table, right: Table, settings: CompareSettings, result: CompareResult
    ) -> None:
        self._left = left
        self._right = right
        self._settings = settings
        self._result = result
        self.money_columns = money_columns(settings)
        self._left_index = {name: index for index, name in enumerate(left.columns)}
        self._right_index = {name: index for index, name in enumerate(right.columns)}
        if settings.mode is CompareMode.AMOUNTS:
            self._keys = [(settings.left_date, settings.right_date)]
            if settings.left_partner:
                self._keys.append((settings.left_partner, settings.right_partner))
        else:
            self._keys = [(pair.left, pair.right) for pair in settings.key_pairs]

    def entry(self, issues: bool, index: int) -> ResultItem | DataIssue | None:
        entries = self._result.issues if issues else self._result.items
        return entries[index] if 0 <= index < len(entries) else None

    # 고르기와 정렬

    def select(self, query: ViewQuery) -> list[int]:
        """조건에 맞는 항목의 위치를 정렬 순서대로 반환."""
        if query.issues:
            entries, found = self._result.issues, list(range(len(self._result.issues)))
        else:
            entries, found = self._result.items, self._filter_items(query)
        if needle := query.search.strip():
            matches = _make_matcher(needle)
            found = [index for index in found if matches(self._search_text(entries[index]))]
        return self._sort(entries, found, query)

    def _filter_items(self, query: ViewQuery) -> list[int]:
        pairs = self._settings.value_pairs
        changed: ColumnPair | None = None
        if query.changed_column is not None:
            if query.changed_column >= len(pairs):
                return []
            changed = pairs[query.changed_column]
        return [
            index
            for index, item in enumerate(self._result.items)
            if item.category in query.categories
            and (not query.partner_mismatch or item.partner_mismatch)
            and (changed is None or any(change.column == changed for change in item.changes))
        ]

    def _search_text(self, entry: ResultItem | DataIssue) -> str:
        # 칸을 줄바꿈으로 나눠 옆 칸과 이어진 글자가 검색되지 않게 함
        text = "\n".join(
            cell_to_text(value)
            for table, rows in ((self._left, entry.left_rows), (self._right, entry.right_rows))
            for row in rows
            for value in table.rows[row].values
        )
        return (unify_width(text) if _WIDE.search(text) else text).casefold()

    def _sort(self, entries: tuple, found: list[int], query: ViewQuery) -> list[int]:
        key: Callable[[int], object]
        match query.sort:
            case SortKey.PRIORITY:
                if query.issues:
                    return found[::-1] if query.descending else found
                key = lambda index: _PRIORITY[entries[index].category]  # noqa: E731
            case SortKey.LEFT_ROW:
                key = lambda index: _first_number(self._left, entries[index].left_rows)  # noqa: E731
            case SortKey.RIGHT_ROW:
                key = lambda index: _first_number(self._right, entries[index].right_rows)  # noqa: E731
            case SortKey.KEY:
                key = lambda index: self.key_text(entries[index]) or None  # noqa: E731
            case SortKey.DIFFERENCE:
                differences = [] if query.issues else self._differences(query.money_column)
                if not differences:
                    return found
                key = differences.__getitem__
        # 값이 없는 항목은 방향과 관계없이 뒤로 보냄
        keyed = [(key(index), index) for index in found]
        present = [pair for pair in keyed if pair[0] is not None]
        present.sort(key=lambda pair: pair[0], reverse=query.descending)
        return [index for _, index in present] + [i for value, i in keyed if value is None]

    def _differences(self, money_column: int) -> list[Decimal | None]:
        if money_column >= len(self.money_columns):
            return []
        amounts = item_amounts(
            self._left,
            self._right,
            self._settings,
            self._result,
            self.money_columns[money_column],
        )
        return [_difference(before, after) for before, after in amounts]

    # 한 항목의 표시 내용

    def key_text(self, entry: ResultItem | DataIssue) -> str:
        """기준 열의 원본 값. 금액 대조는 날짜와 거래처."""
        if entry.left_rows:
            row, index, side = self._left.rows[entry.left_rows[0]], self._left_index, 0
        else:
            row, index, side = self._right.rows[entry.right_rows[0]], self._right_index, 1
        texts = [cell_to_text(row.values[index[names[side]]]) for names in self._keys]
        return " / ".join(text for text in texts if text.strip())

    def other_values(self, entry: ResultItem | DataIssue, limit: int) -> list[tuple[str, str]]:
        """기준 열을 뺀 값 몇 개. 한쪽에만 있는 행이 무엇인지 알아보는 데 씀."""
        side = 0 if entry.left_rows else 1
        table = self._right if side else self._left
        rows = entry.right_rows if side else entry.left_rows
        row = table.rows[rows[0]]
        keys = {names[side] for names in self._keys}
        compared = [pair.right if side else pair.left for pair in self._settings.value_pairs]
        # 비교에 쓰는 열을 앞에 둠
        names = dict.fromkeys([*compared, *table.columns])
        index = self._right_index if side else self._left_index
        values = [
            (name, cell_to_text(row.values[index[name]])) for name in names if name not in keys
        ]
        return [(name, text) for name, text in values if text.strip()][:limit]

    def amounts(
        self, entry: ResultItem | DataIssue, money_column: int
    ) -> tuple[Decimal | None, Decimal | None]:
        if isinstance(entry, DataIssue) or money_column >= len(self.money_columns):
            return None, None
        column = self.money_columns[money_column]
        if isinstance(column, AmountPair):
            return entry.left_amount, entry.right_amount
        before, after = self._normal_values(entry, column)
        return (
            before if isinstance(before, Decimal) else None,
            after if isinstance(after, Decimal) else None,
        )

    def fields(self, entry: ResultItem | DataIssue) -> list[Field]:
        """짝이 맞은 항목에서 견준 열. 짝이 없거나 정해지지 않았으면 빈 목록."""
        if isinstance(entry, DataIssue) or entry.category not in (
            Category.MATCH,
            Category.CHANGED,
        ):
            return []
        match self._settings.mode:
            case CompareMode.SUMS:
                return [self._group_field(entry, pair) for pair in self._settings.key_pairs]
            case CompareMode.AMOUNTS:
                return self._transaction_fields(entry)
            case _:
                pairs = (*self._settings.key_pairs, *self._settings.value_pairs)
                return [self._field(entry, pair) for pair in pairs]

    def _rows(self, entry: ResultItem) -> tuple[Row, Row]:
        return self._left.rows[entry.left_rows[0]], self._right.rows[entry.right_rows[0]]

    def _normal_values(
        self, entry: ResultItem, pair: ColumnPair
    ) -> tuple[NormalValue, NormalValue]:
        def read(table: Table, rows: tuple[int, ...], column: int) -> NormalValue:
            if not rows:
                return None
            row = table.rows[rows[0]]
            # 비교할 때와 같이 병합으로 채운 금액은 빈칸
            if pair.kind is ColumnKind.AMOUNT and column in row.filled:
                return None
            return normalize_value(
                row.values[column], pair.kind, self._settings.rules, date_1904=table.date_1904
            )

        return (
            read(self._left, entry.left_rows, self._left_index[pair.left]),
            read(self._right, entry.right_rows, self._right_index[pair.right]),
        )

    def _field(self, entry: ResultItem, pair: ColumnPair) -> Field:
        left, right = self._rows(entry)
        before = left.values[self._left_index[pair.left]]
        after = right.values[self._right_index[pair.right]]
        old, new = self._normal_values(entry, pair)
        shows_rate = self._settings.change_rate and pair in self.money_columns
        return Field(
            pair.left,
            pair.right,
            cell_to_text(before),
            cell_to_text(after),
            _status(old == new, before, after),
            _difference(old, new) if pair.kind is ColumnKind.AMOUNT else None,
            change_rate(old, new) if shows_rate else None,
        )

    def _group_field(self, entry: ResultItem, pair: ColumnPair) -> Field:
        def raw(table: Table, rows: tuple[int, ...], column: int) -> list[str]:
            return list(dict.fromkeys(cell_to_text(table.rows[row].values[column]) for row in rows))

        before = raw(self._left, entry.left_rows, self._left_index[pair.left])
        after = raw(self._right, entry.right_rows, self._right_index[pair.right])
        same = len({*before, *after}) == 1
        return Field(
            pair.left,
            pair.right,
            _join_values(before),
            _join_values(after),
            FieldStatus.SAME if same else FieldStatus.NOTATION,
        )

    def _transaction_fields(self, entry: ResultItem) -> list[Field]:
        settings = self._settings
        left, right = self._rows(entry)
        date = ColumnPair(settings.left_date, settings.right_date, ColumnKind.DATE)
        fields = [self._field(entry, date)]

        before = _amount_text(left, settings.left_amount, self._left_index)
        after = _amount_text(right, settings.right_amount, self._right_index)
        fields.append(
            Field(
                ", ".join(settings.left_amount.columns),
                ", ".join(settings.right_amount.columns),
                before,
                after,
                _status(entry.left_amount == entry.right_amount, before, after),
                entry.amount_diff,
            )
        )
        if settings.left_partner:
            old = left.values[self._left_index[settings.left_partner]]
            new = right.values[self._right_index[settings.right_partner]]
            same = partner_name_key(cell_to_text(old)) == partner_name_key(cell_to_text(new))
            fields.append(
                Field(
                    settings.left_partner,
                    settings.right_partner,
                    cell_to_text(old),
                    cell_to_text(new),
                    _status(same, old, new),
                )
            )
        return fields


def _make_matcher(needle: str) -> Callable[[str], bool]:
    target = unify_width(needle).casefold()
    if _NUMERIC.fullmatch(target):
        # 1000으로 1,000을 찾을 수 있게 쉼표를 빼고 비교
        number = target.replace(",", "")
        return lambda text: number in text.replace(",", "")
    return lambda text: target in text


def _first_number(table: Table, rows: tuple[int, ...]) -> int | None:
    return table.rows[rows[0]].number if rows else None


def _difference(before: NormalValue, after: NormalValue) -> Decimal | None:
    if isinstance(before, Decimal) and isinstance(after, Decimal):
        return after - before
    return None


def _status(same: bool, before: object, after: object) -> FieldStatus:
    if not same:
        return FieldStatus.DIFFERENT
    if (is_blank(before) and is_blank(after)) or cell_to_text(before) == cell_to_text(after):
        return FieldStatus.SAME
    return FieldStatus.NOTATION


def _join_values(values: list[str]) -> str:
    text = ", ".join(values[:_MAX_RAW_VALUES])
    rest = len(values) - _MAX_RAW_VALUES
    return f"{text} 외 {rest}개" if rest > 0 else text


def _amount_text(row: Row, source: AmountSource, index: dict[str, int]) -> str:
    texts = [(name, cell_to_text(row.values[index[name]])) for name in source.columns]
    if len(texts) == 1:
        return texts[0][1]
    # 두 열이면 어느 쪽 금액인지 열 이름을 붙임
    return ", ".join(f"{name} {text}" for name, text in texts if text.strip())
