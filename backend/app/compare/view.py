"""결과를 화면에 보여줄 순서와 모양으로 바꿈. 필요한 만큼만 꺼내 씀."""

import re
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from functools import cached_property

from app.compare.columns import suggest_kind
from app.compare.models import (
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
from app.normalize import ColumnKind, NormalValue, drop_midnight, normalize_value, unify_width
from app.table import CellValue, Row, Table, cell_to_text, is_blank

# 사람이 먼저 봐야 하는 순서
PRIORITY = {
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
    kind: ColumnKind = ColumnKind.TEXT
    # 비교에 쓴 값. 금액 두 열이면 입금에서 출금을 뺀 값
    before_value: NormalValue = None
    after_value: NormalValue = None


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

    @property
    def groups_rows(self) -> bool:
        """결과 한 건이 여러 행을 더한 묶음인지 여부."""
        return self._settings.mode is CompareMode.SUMS

    @property
    def shows_amount_always(self) -> bool:
        """금액으로 맞춘 비교는 차이가 없어도 금액을 보여줌."""
        return self._settings.mode in (CompareMode.AMOUNTS, CompareMode.SUMS)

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
                key = lambda index: PRIORITY[entries[index].category]  # noqa: E731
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
        texts = [
            self.date_text(
                cell_to_text(row.values[index[names[side]]]), self.column_kinds[side][names[side]]
            )
            for names in self._keys
        ]
        return " / ".join(text for text in texts if text.strip())

    def other_values(
        self, entry: ResultItem | DataIssue, limit: int
    ) -> list[tuple[str, ColumnKind, CellValue]]:
        """기준 열을 뺀 값 몇 개. 한쪽에만 있는 행이 무엇인지 알아보는 데 씀."""
        side = 0 if entry.left_rows else 1
        table = self._right if side else self._left
        rows = entry.right_rows if side else entry.left_rows
        row = table.rows[rows[0]]
        keys = {names[side] for names in self._keys}
        settings = self._settings
        compared = [pair.right if side else pair.left for pair in settings.value_pairs]
        if source := settings.right_amount if side else settings.left_amount:
            compared += source.columns
        # 비교에 쓰는 열을 앞에 둠
        names = dict.fromkeys([*compared, *table.columns])
        index = self._right_index if side else self._left_index
        found = []
        for name in names:
            value = row.values[index[name]]
            if name not in keys and not is_blank(value):
                found.append((name, self.column_kinds[side][name], value))
        return found[:limit]

    @cached_property
    def column_kinds(self) -> tuple[dict[str, ColumnKind], dict[str, ColumnKind]]:
        """열 종류. 비교 설정에 있는 열은 설정대로, 나머지는 이름과 값으로 추정."""
        settings = self._settings
        result = []
        for side, table in enumerate((self._left, self._right)):
            known = {}
            for pair in (*settings.key_pairs, *settings.value_pairs):
                known[pair.right if side else pair.left] = pair.kind
            if source := settings.right_amount if side else settings.left_amount:
                known |= dict.fromkeys(source.columns, ColumnKind.AMOUNT)
            if date := settings.right_date if side else settings.left_date:
                known[date] = ColumnKind.DATE
            if partner := settings.right_partner if side else settings.left_partner:
                known[partner] = ColumnKind.TEXT
            result.append(
                {
                    name: known.get(name)
                    or suggest_kind(name, [row.values[index] for row in table.rows])
                    for index, name in enumerate(table.columns)
                }
            )
        return result[0], result[1]

    def date_text(self, text: str, kind: ColumnKind) -> str:
        """날짜로 비교한 값이면 0시 정각을 뺌. 글자로 비교한 값은 다르게 보여야 해서 그대로 둠."""
        return (
            drop_midnight(text) if kind is ColumnKind.DATE and self._settings.rules.date else text
        )

    def normalize(self, value: CellValue, kind: ColumnKind, side: int) -> NormalValue:
        table = self._right if side else self._left
        return normalize_value(value, kind, self._settings.rules, date_1904=table.date_1904)

    def fields(self, entry: ResultItem | DataIssue) -> list[Field]:
        """짝이 맞은 항목에서 견준 열. 짝이 없거나 정해지지 않았으면 빈 목록."""
        if isinstance(entry, DataIssue) or entry.category not in (
            Category.MATCH,
            Category.CHANGED,
        ):
            return []
        match self._settings.mode:
            case CompareMode.SUMS:
                fields = [self._group_field(entry, pair) for pair in self._settings.key_pairs]
                return [*fields, self._total_field(entry)]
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
            pair.kind,
            old,
            new,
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
            kind=pair.kind,
        )

    def _total_field(self, entry: ResultItem) -> Field:
        before, after = entry.left_amount, entry.right_amount
        return Field(
            "합계",
            "합계",
            cell_to_text(before),
            cell_to_text(after),
            FieldStatus.SAME if before == after else FieldStatus.DIFFERENT,
            entry.amount_diff,
            None,
            ColumnKind.AMOUNT,
            before,
            after,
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
                _status(
                    entry.left_amount == entry.right_amount,
                    _used_amount(left, settings.left_amount, self._left_index),
                    _used_amount(right, settings.right_amount, self._right_index),
                ),
                entry.amount_diff,
                None,
                ColumnKind.AMOUNT,
                entry.left_amount,
                entry.right_amount,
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


def _used_amount(row: Row, source: AmountSource, index: dict[str, int]) -> CellValue:
    """표기를 견줄 원본 값. 두 열이면 금액이 적힌 쪽."""
    values = [row.values[index[name]] for name in source.columns]
    # 쓰지 않는 쪽은 비었거나 0이므로 0이 아닌 숫자가 든 쪽을 고름
    return next((value for value in values if re.search("[1-9]", cell_to_text(value))), values[0])


def _amount_text(row: Row, source: AmountSource, index: dict[str, int]) -> str:
    texts = [(name, cell_to_text(row.values[index[name]])) for name in source.columns]
    if len(texts) == 1:
        return texts[0][1]
    # 두 열이면 어느 쪽 금액인지 열 이름을 붙임
    return ", ".join(f"{name} {text}" for name, text in texts if text.strip())
