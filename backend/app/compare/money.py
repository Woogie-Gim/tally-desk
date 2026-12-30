"""금액 열별 차이 합계."""

from dataclasses import dataclass
from decimal import Decimal

from app.compare.keys import normalize_column
from app.compare.models import (
    AmountPair,
    Category,
    ColumnPair,
    CompareMode,
    CompareResult,
)
from app.compare.settings import CompareSettings
from app.normalize import ColumnKind, NormalValue
from app.table import Table

type MoneyColumn = ColumnPair | AmountPair


@dataclass(frozen=True, slots=True)
class MoneyTotals:
    column: MoneyColumn
    # 짝이 맞은 항목의 오른쪽에서 왼쪽을 뺀 값. 늘어난 것과 줄어든 것을 나눠 더함
    increase: Decimal
    decrease: Decimal
    left_only: Decimal
    right_only: Decimal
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


def total_money(
    left: Table, right: Table, settings: CompareSettings, result: CompareResult
) -> tuple[MoneyTotals, ...]:
    """열끼리는 더하지 않음. 확인 필요와 데이터 문제는 넣지 않음."""
    totals = []
    for column in money_columns(settings):
        increase = decrease = left_only = right_only = Decimal(0)
        unknown = 0
        amounts = item_amounts(left, right, settings, result, column)
        for item, (before, after) in zip(result.items, amounts, strict=True):
            match item.category:
                case Category.LEFT_ONLY if isinstance(before, Decimal):
                    left_only += before
                case Category.RIGHT_ONLY if isinstance(after, Decimal):
                    right_only += after
                case Category.LEFT_ONLY | Category.RIGHT_ONLY:
                    unknown += 1
                case Category.MATCH | Category.CHANGED:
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
