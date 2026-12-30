"""비교 방식과 열, 규칙을 묶은 설정. 추천값과 실행 요청이 같은 모양을 씀."""

from dataclasses import dataclass, field
from decimal import Decimal

from app.compare.amounts import compare_amounts
from app.compare.keyed import compare_changes, compare_roster
from app.compare.models import (
    AmountPair,
    AmountSource,
    ColumnPair,
    CompareConfigError,
    CompareMode,
    CompareResult,
)
from app.compare.sums import compare_sums
from app.normalize import ColumnKind, NormalizeRules
from app.table import Table


@dataclass(frozen=True, slots=True)
class CompareSettings:
    """추천 단계에서는 찾지 못한 열이 None으로 남을 수 있음."""

    mode: CompareMode
    key_pairs: tuple[ColumnPair, ...] = ()
    value_pairs: tuple[ColumnPair, ...] = ()
    left_amount: AmountSource | None = None
    right_amount: AmountSource | None = None
    left_date: str | None = None
    right_date: str | None = None
    left_partner: str | None = None
    right_partner: str | None = None
    rules: NormalizeRules = field(default_factory=NormalizeRules)
    amount_tolerance: Decimal = Decimal(0)
    day_tolerance: int = 0
    # 변경 비교의 금액 열에 증감률을 표시
    change_rate: bool = False


def run_compare(left: Table, right: Table, settings: CompareSettings) -> CompareResult:
    """설정에서 방식에 필요한 것만 골라 실행. 쓰지 않는 항목은 검사하지 않음."""
    match settings.mode:
        case CompareMode.CHANGES:
            if not settings.value_pairs:
                raise CompareConfigError(
                    "비교할 열이 없습니다.",
                    "비교할 열을 하나 이상 고르거나, 있는지만 볼 때는 명단 대조를 골라 주세요.",
                )
            return compare_changes(
                left, right, settings.key_pairs, settings.value_pairs, settings.rules
            )
        case CompareMode.ROSTER:
            return compare_roster(left, right, settings.key_pairs, settings.rules)
        case CompareMode.SUMS:
            return compare_sums(
                left, right, settings.key_pairs, _amount_pair(settings), settings.rules
            )
        case CompareMode.AMOUNTS:
            date = _required_pair(settings.left_date, settings.right_date, "날짜", ColumnKind.DATE)
            partner = None
            if settings.left_partner or settings.right_partner:
                partner = _required_pair(
                    settings.left_partner, settings.right_partner, "거래처", ColumnKind.TEXT
                )
            return compare_amounts(
                left,
                right,
                _amount_pair(settings),
                date,
                partner,
                settings.rules,
                amount_tolerance=settings.amount_tolerance,
                day_tolerance=settings.day_tolerance,
            )


def _amount_pair(settings: CompareSettings) -> AmountPair:
    if settings.left_amount is None or settings.right_amount is None:
        raise CompareConfigError(
            "금액 열을 고르지 않은 파일이 있습니다.", "양쪽 파일의 금액 열을 모두 골라 주세요."
        )
    return AmountPair(settings.left_amount, settings.right_amount)


def _required_pair(left: str | None, right: str | None, label: str, kind: ColumnKind) -> ColumnPair:
    if left is None or right is None:
        solution = f"양쪽 파일의 {label} 열을 모두 골라 주세요."
        if label == "거래처":
            solution = "양쪽 파일의 거래처 열을 모두 고르거나 모두 비워 주세요."
        raise CompareConfigError(f"{label} 열을 고르지 않은 파일이 있습니다.", solution)
    return ColumnPair(left, right, kind)
