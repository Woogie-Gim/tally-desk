import random
from decimal import Decimal

import pytest
from compare_helpers import assert_each_row_once, table

from app.compare.amounts import compare_amounts
from app.compare.keyed import compare_changes, compare_roster
from app.compare.models import ColumnPair, CompareMode
from app.compare.sums import compare_sums
from app.normalize import ColumnKind
from app.table import Table

KEY = ColumnPair("코드", "코드", ColumnKind.CODE)
DATE = ColumnPair("날짜", "날짜", ColumnKind.DATE)
AMOUNT = ColumnPair("금액", "금액", ColumnKind.AMOUNT)
NAME = ColumnPair("거래처", "거래처")

COMPARE = {
    CompareMode.CHANGES: lambda a, b: compare_changes(a, b, [KEY], [DATE, AMOUNT, NAME]),
    CompareMode.ROSTER: lambda a, b: compare_roster(a, b, [KEY, NAME]),
    CompareMode.AMOUNTS: lambda a, b: compare_amounts(
        a, b, AMOUNT, DATE, NAME, amount_tolerance=Decimal(5), day_tolerance=1
    ),
    CompareMode.SUMS: lambda a, b: compare_sums(a, b, [KEY], AMOUNT),
}


def random_table(rng: random.Random) -> Table:
    """중복, 빈칸, 해석 불가 값이 자주 섞이도록 값의 종류를 적게 둠."""
    return table(
        "코드 날짜 금액 거래처",
        *(
            (
                rng.choice(["00123", "123", "A-1", "A-2", "B", " ", None]),
                rng.choice(["2026-01-05", "2026.1.6", Decimal(46029), "미정", None]),
                rng.choice(["1,000", "(1,000)", Decimal(1005), "0", "", "미정"]),
                rng.choice(["㈜한빛", "(주) 한빛", "세움물산", "누리마트", None]),
            )
            for _ in range(rng.randint(0, 30))
        ),
    )


@pytest.mark.parametrize("mode", list(CompareMode))
def test_모든_입력_행은_결과나_데이터_문제에_정확히_한_번_나온다(mode: CompareMode) -> None:
    rng = random.Random(2026)  # noqa: S311
    for _ in range(100):
        left, right = random_table(rng), random_table(rng)

        result = COMPARE[mode](left, right)

        assert result.mode is mode
        assert_each_row_once(result, left, right)
