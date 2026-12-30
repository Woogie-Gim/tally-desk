import random
from decimal import Decimal

import pytest
from compare_helpers import assert_each_row_once, table

from app.compare.amounts import compare_amounts
from app.compare.keyed import compare_changes, compare_roster
from app.compare.models import (
    AmountPair,
    Category,
    ColumnPair,
    CompareMode,
    SingleAmount,
    SplitAmount,
)
from app.compare.summary import summarize
from app.compare.sums import compare_sums
from app.normalize import ColumnKind
from app.table import Table

KEY = ColumnPair("코드", "코드", ColumnKind.CODE)
DATE = ColumnPair("날짜", "날짜", ColumnKind.DATE)
AMOUNT = ColumnPair("금액", "금액", ColumnKind.AMOUNT)
AMOUNTS = AmountPair(SingleAmount("금액"), SplitAmount("금액", "출금"))
NAME = ColumnPair("거래처", "거래처")

COMPARE = {
    CompareMode.CHANGES: lambda a, b: compare_changes(a, b, [KEY], [DATE, AMOUNT, NAME]),
    CompareMode.ROSTER: lambda a, b: compare_roster(a, b, [KEY, NAME]),
    CompareMode.AMOUNTS: lambda a, b: compare_amounts(
        a, b, AMOUNTS, DATE, NAME, amount_tolerance=Decimal(5), day_tolerance=1
    ),
    CompareMode.SUMS: lambda a, b: compare_sums(a, b, [KEY], AMOUNTS),
}


def random_table(rng: random.Random) -> Table:
    """중복, 빈칸, 해석 불가 값이 자주 섞이도록 값의 종류를 적게 둠."""
    return table(
        "코드 날짜 금액 거래처 출금",
        *(
            (
                rng.choice(["00123", "123", "A-1", "A-2", "B", " ", None]),
                rng.choice(["2026-01-05", "2026.1.6", Decimal(46029), "미정", None]),
                rng.choice(["1,000", "(1,000)", Decimal(1005), "0", "", "미정"]),
                rng.choice(["㈜한빛", "(주) 한빛", "세움물산", "누리마트", None]),
                rng.choice([None, None, 0, "1,000", "미정"]),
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


@pytest.mark.parametrize("mode", list(CompareMode))
def test_분류별_건수의_합은_전체_건수와_같고_데이터_문제는_따로_센다(mode: CompareMode) -> None:
    rng = random.Random(31)  # noqa: S311
    for _ in range(50):
        left, right = random_table(rng), random_table(rng)

        result = COMPARE[mode](left, right)
        summary = summarize(result, left, right)

        assert set(summary.counts) == set(Category)
        assert summary.total == sum(summary.counts.values()) == len(result.items)
        assert (summary.left_rows, summary.right_rows) == (len(left.rows), len(right.rows))
        # 결과에 든 행과 데이터 문제 행을 더하면 입력 행 수
        in_items = sum(len(item.left_rows) + len(item.right_rows) for item in result.items)
        assert in_items + summary.issue_rows == len(left.rows) + len(right.rows)


def test_쌍과_묶음은_1건으로_세고_데이터_문제는_행으로_센다() -> None:
    columns = "코드 날짜 금액 거래처 출금"
    left = table(
        columns,
        ("A", None, 10, None, 0),
        ("A", None, 5, None, 0),
        ("B", None, 1, None, 0),
    )
    right = table(
        columns,
        ("A", None, 15, None, 0),
        (None, None, 1, None, 0),
        (None, None, 2, None, 0),
    )
    amounts = AmountPair(SingleAmount("금액"), SingleAmount("금액"))

    summary = summarize(compare_sums(left, right, [KEY], amounts), left, right)

    assert summary.counts == {
        Category.MATCH: 1,
        Category.CHANGED: 0,
        Category.LEFT_ONLY: 1,
        Category.RIGHT_ONLY: 0,
        Category.REVIEW: 0,
    }
    assert (summary.total, summary.issue_rows) == (2, 2)
    assert (summary.left_rows, summary.right_rows) == (3, 3)
