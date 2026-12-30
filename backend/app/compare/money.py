"""금액 열별 차이 합계."""

from dataclasses import dataclass
from decimal import Decimal

from app.compare.keys import normalize_column
from app.compare.models import (
    AmountPair,
    AmountSource,
    Category,
    ColumnPair,
    CompareMode,
    CompareResult,
    SingleAmount,
)
from app.compare.settings import CompareSettings
from app.normalize import ColumnKind, NormalValue
from app.table import Table

type MoneyColumn = ColumnPair | AmountPair


@dataclass(frozen=True, slots=True)
class OneSidedTotals:
    """한쪽에만 있는 금액. 서로 상쇄되지 않도록 둘로 나눠 더함.

    두 열이면 입금 열과 출금 열의 합계, 한 열이면 양수와 음수의 합계.
    """

    plus: Decimal
    minus: Decimal
    split: bool = False

    @property
    def net(self) -> Decimal:
        return self.plus - self.minus if self.split else self.plus + self.minus


@dataclass(frozen=True, slots=True)
class MoneyTotals:
    column: MoneyColumn
    # 짝이 맞은 항목의 오른쪽에서 왼쪽을 뺀 값. 늘어난 것과 줄어든 것을 나눠 더함
    increase: Decimal
    decrease: Decimal
    left_only: OneSidedTotals
    right_only: OneSidedTotals
    # 금액이 비었거나 숫자가 아니라 더하지 못한 항목 수
    unknown: int

    @property
    def net(self) -> Decimal:
        return self.increase + self.decrease


def money_columns(settings: CompareSettings) -> tuple[MoneyColumn, ...]:
    """명단 대조나 금액 열이 없는 변경 비교는 빈 튜플."""
    match settings.mode:
        case CompareMode.CHANGES:
            return tuple(p for p in settings.value_pairs if p.kind is ColumnKind.AMOUNT)
        case CompareMode.AMOUNTS | CompareMode.SUMS:
            if settings.left_amount and settings.right_amount:
                return (AmountPair(settings.left_amount, settings.right_amount),)
    return ()


def item_amounts(
    left: Table,
    right: Table,
    settings: CompareSettings,
    result: CompareResult,
    column: MoneyColumn,
) -> list[tuple[NormalValue, NormalValue]]:
    """결과 항목과 같은 순서로 양쪽 금액을 반환."""
    if isinstance(column, AmountPair):
        return [(item.left_amount, item.right_amount) for item in result.items]
    left_values = normalize_column(left, column.left, column.kind, settings.rules)
    right_values = normalize_column(right, column.right, column.kind, settings.rules)
    return [
        (
            left_values[item.left_rows[0]] if item.left_rows else None,
            right_values[item.right_rows[0]] if item.right_rows else None,
        )
        for item in result.items
    ]


def _sum_one_sided(
    table: Table,
    source: AmountSource,
    settings: CompareSettings,
    items: list[tuple[int, ...]],
) -> tuple[OneSidedTotals, int]:
    """합계와 금액을 알 수 없는 항목 수를 반환. 묶음도 원본 행마다 나눠 더함."""
    columns = [
        normalize_column(table, name, ColumnKind.AMOUNT, settings.rules) for name in source.columns
    ]
    split = len(columns) > 1
    plus = minus = Decimal(0)
    unknown = 0
    for rows in items:
        for row in rows:
            values = [column[row] for column in columns]
            numbers = [value if isinstance(value, Decimal) else Decimal(0) for value in values]
            if split:
                plus += numbers[0]
                minus += numbers[1]
            elif numbers[0] > 0:
                plus += numbers[0]
            else:
                minus += numbers[0]
            unknown += not any(isinstance(value, Decimal) for value in values)
    return OneSidedTotals(plus, minus, split), unknown


def total_money(
    left: Table, right: Table, settings: CompareSettings, result: CompareResult
) -> tuple[MoneyTotals, ...]:
    """열끼리는 더하지 않음. 확인 필요와 데이터 문제는 넣지 않음."""
    left_items = [i.left_rows for i in result.items if i.category is Category.LEFT_ONLY]
    right_items = [i.right_rows for i in result.items if i.category is Category.RIGHT_ONLY]
    totals = []
    for column in money_columns(settings):
        if isinstance(column, AmountPair):
            sources = (column.left, column.right)
        else:
            sources = (SingleAmount(column.left), SingleAmount(column.right))
        left_only, left_unknown = _sum_one_sided(left, sources[0], settings, left_items)
        right_only, right_unknown = _sum_one_sided(right, sources[1], settings, right_items)
        increase = decrease = Decimal(0)
        unknown = left_unknown + right_unknown
        amounts = item_amounts(left, right, settings, result, column)
        for item, (before, after) in zip(result.items, amounts, strict=True):
            if item.category not in (Category.MATCH, Category.CHANGED):
                continue
            if isinstance(before, Decimal) and isinstance(after, Decimal):
                difference = after - before
                if difference > 0:
                    increase += difference
                else:
                    decrease += difference
            elif before is not None or after is not None:
                unknown += 1
        totals.append(MoneyTotals(column, increase, decrease, left_only, right_only, unknown))
    return tuple(totals)
