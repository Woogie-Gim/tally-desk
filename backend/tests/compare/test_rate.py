from decimal import Decimal

import pytest

from app.compare.rate import ChangeRate, RateProblem, change_rate


@pytest.mark.parametrize(
    ("before", "after", "percent"),
    [
        ("1000", "1100", "10.00"),
        ("1000", "900", "-10.00"),
        ("1000", "1000", "0.00"),
        ("1000", "0", "-100.00"),
        ("3", "4", "33.33"),
        # 0.125%는 반올림해 0.13%
        ("800", "801", "0.13"),
        ("0.1", "0.3", "200.00"),
        # 음수에서 커지면 증가
        ("-100", "-50", "50.00"),
    ],
)
def test_인상률은_이전_금액_대비_백분율이다(before: str, after: str, percent: str) -> None:
    assert change_rate(Decimal(before), Decimal(after)) == ChangeRate(percent=Decimal(percent))


@pytest.mark.parametrize(
    ("before", "after", "problem"),
    [
        (Decimal(0), Decimal(100), RateProblem.PREVIOUS_ZERO),
        (Decimal(0), Decimal(0), RateProblem.PREVIOUS_ZERO),
        (None, Decimal(100), RateProblem.PREVIOUS_BLANK),
        (Decimal(100), None, RateProblem.NEW_BLANK),
        (None, None, RateProblem.PREVIOUS_BLANK),
        ("별도 문의", Decimal(100), RateProblem.NOT_NUMBER),
        (Decimal(100), "별도 문의", RateProblem.NOT_NUMBER),
    ],
)
def test_계산할_수_없으면_이유를_남긴다(before, after, problem: RateProblem) -> None:
    assert change_rate(before, after) == ChangeRate(problem=problem)
