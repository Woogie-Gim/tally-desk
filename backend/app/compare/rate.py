"""이전 금액에서 새 금액으로 바뀐 비율."""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from app.normalize import NormalValue


class RateProblem(StrEnum):
    PREVIOUS_ZERO = "previous_zero"
    PREVIOUS_BLANK = "previous_blank"
    NEW_BLANK = "new_blank"
    NOT_NUMBER = "not_number"


@dataclass(frozen=True, slots=True)
class ChangeRate:
    """percent와 problem 중 하나만 있음."""

    percent: Decimal | None = None
    problem: RateProblem | None = None


def change_rate(before: NormalValue, after: NormalValue) -> ChangeRate:
    """백분율을 소수 둘째 자리까지 반올림."""
    if before is None:
        return ChangeRate(problem=RateProblem.PREVIOUS_BLANK)
    if after is None:
        return ChangeRate(problem=RateProblem.NEW_BLANK)
    if not isinstance(before, Decimal) or not isinstance(after, Decimal):
        return ChangeRate(problem=RateProblem.NOT_NUMBER)
    if before == 0:
        return ChangeRate(problem=RateProblem.PREVIOUS_ZERO)
    # 이전 값이 음수여도 커지면 양수가 되도록 크기로 나눔
    percent = (after - before) / abs(before) * 100
    return ChangeRate(percent=percent.quantize(Decimal("0.01"), ROUND_HALF_UP))
