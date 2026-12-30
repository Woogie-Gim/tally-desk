import datetime as dt
import random
from decimal import Decimal

import pytest
from compare_helpers import assert_each_row_once, rows_in, table

from app.compare import amounts
from app.compare.amounts import compare_amounts
from app.compare.models import (
    Category,
    ColumnPair,
    CompareConfigError,
    CompareLimitError,
    CompareResult,
    DataIssue,
    IssueCode,
)
from app.normalize import ColumnKind
from app.table import Table

DATE = ColumnPair("날짜", "날짜", ColumnKind.DATE)
AMOUNT = ColumnPair("금액", "금액", ColumnKind.AMOUNT)
PARTNER = ColumnPair("거래처", "거래처")


def ledger(*rows: tuple) -> Table:
    return table("날짜 금액 거래처", *((*row, None)[:3] for row in rows))


def match(left: Table, right: Table, won: str = "0", days: int = 0) -> CompareResult:
    result = compare_amounts(
        left,
        right,
        AMOUNT,
        DATE,
        PARTNER,
        amount_tolerance=Decimal(won),
        day_tolerance=days,
    )
    assert_each_row_once(result, left, right)
    return result


def test_금액과_날짜가_같은_행을_맞춘다() -> None:
    left = ledger(("2026-01-05", "(1,000)"), ("2026-01-06", "2,000원"), ("2026-01-07", "3"))
    right = ledger(("2026.1.6", 2000), (Decimal(46027), Decimal(-1000)), ("2026-01-07", "4"))

    result = match(left, right)

    assert rows_in(result, Category.MATCH) == [((0,), (1,)), ((1,), (0,))]
    assert rows_in(result, Category.LEFT_ONLY) == [((2,), ())]
    assert rows_in(result, Category.RIGHT_ONLY) == [((), (2,))]


@pytest.mark.parametrize(
    ("amount", "matched"),
    [
        ("990", True),
        ("990.01", True),
        ("989.99", False),
        ("1010", True),
        ("1009.99", True),
        ("1010.01", False),
    ],
)
def test_금액_허용_오차의_경계(amount: str, matched: bool) -> None:
    left = ledger(("2026-01-05", "1000"))
    right = ledger(("2026-01-05", amount))

    result = match(left, right, won="10")

    assert bool(rows_in(result, Category.MATCH)) is matched
    if matched:
        assert result.items[0].amount_diff == Decimal(amount) - 1000


def test_소수_금액도_오차_없이_경계를_판정한다() -> None:
    # float로는 0.8 - 0.7이 0.1보다 커져 어긋남
    assert rows_in(
        match(ledger(("2026-01-05", "0.7")), ledger(("2026-01-05", "0.8")), won="0.1"),
        Category.MATCH,
    )


@pytest.mark.parametrize(
    ("date", "matched"),
    [
        ("2026-01-03", True),
        ("2026-01-04", True),
        ("2026-01-02", False),
        ("2026-01-07", True),
        ("2026-01-06", True),
        ("2026-01-08", False),
    ],
)
def test_날짜_허용_일수의_경계(date: str, matched: bool) -> None:
    result = match(ledger(("2026-01-05", 1000)), ledger((date, 1000)), days=2)

    assert bool(rows_in(result, Category.MATCH)) is matched
    if matched:
        assert result.items[0].day_diff == int(date[-2:]) - 5


def test_허용_범위가_0이면_하루나_1원_차이도_맞추지_않는다() -> None:
    left = ledger(("2026-01-05", 1000), ("2026-02-05", 5000))
    right = ledger(("2026-01-06", 1000), ("2026-02-05", 5001))

    assert rows_in(match(left, right), Category.MATCH) == []


@pytest.mark.parametrize(
    ("left_count", "right_count"),
    [(2, 2), (2, 1), (1, 2), (3, 2)],
)
def test_같은_날_같은_금액이_여러_건이면_확정하지_않는다(left_count: int, right_count: int) -> None:
    row = ("2026-01-05", 1000, "한빛상사")

    result = match(ledger(*[row] * left_count), ledger(*[row] * right_count), days=3)

    assert [(item.category, item.left_rows, item.right_rows) for item in result.items] == [
        (Category.REVIEW, tuple(range(left_count)), tuple(range(right_count)))
    ]


def test_거래처가_비어_있는_같은_날_같은_금액도_확정하지_않는다() -> None:
    left = ledger(("2026-01-05", 1000), ("2026-01-05", 1000))
    right = ledger(("2026-01-05", 1000), ("2026-01-05", 1000))

    assert rows_in(match(left, right), Category.REVIEW) == [((0, 1), (0, 1))]


def test_같은_날_같은_금액은_거래처명으로_고른다() -> None:
    left = ledger(("2026-01-05", 1000, "㈜한빛상사"), ("2026-01-05", 1000, "세움물산"))
    right = ledger(("2026-01-05", 1000, "세움물산(주)"), ("2026-01-05", 1000, "한빛상사"))

    assert rows_in(match(left, right), Category.MATCH) == [((0,), (1,)), ((1,), (0,))]


def test_거래처명이_서로_비슷하게_닮았으면_확정하지_않는다() -> None:
    left = ledger(("2026-01-05", 1000, "한빛상사"))
    right = ledger(("2026-01-05", 1000, "한빛상사1"), ("2026-01-05", 1000, "한빛상사2"))

    assert rows_in(match(left, right), Category.REVIEW) == [((0,), (0, 1))]


def test_모두_닮지_않은_거래처명으로는_고르지_않는다() -> None:
    left = ledger(("2026-01-05", 1000, "한빛상사"))
    right = ledger(("2026-01-05", 1000, "가온상회"), ("2026-01-05", 1000, "누리마트"))

    assert rows_in(match(left, right), Category.REVIEW) == [((0,), (0, 1))]


def test_날짜가_더_가까운_후보를_고른다() -> None:
    left = ledger(("2026-01-05", 1000))
    right = ledger(("2026-01-07", 1000), ("2026-01-06", 1000))

    result = match(left, right, days=3)

    assert rows_in(result, Category.MATCH) == [((0,), (1,))]
    assert rows_in(result, Category.RIGHT_ONLY) == [((), (0,))]


def test_앞뒤로_같은_날짜_차이면_확정하지_않는다() -> None:
    left = ledger(("2026-01-05", 1000))
    right = ledger(("2026-01-04", 1000), ("2026-01-06", 1000))

    assert rows_in(match(left, right, days=3), Category.REVIEW) == [((0,), (0, 1))]


def test_날짜와_거래처명이_서로_다른_후보를_가리키면_확정하지_않는다() -> None:
    left = ledger(("2026-01-05", 1000, "한빛상사"))
    right = ledger(("2026-01-05", 1000, "누리마트"), ("2026-01-06", 1000, "한빛상사"))

    assert rows_in(match(left, right, days=1), Category.REVIEW) == [((0,), (0, 1))]


def test_다른_쌍이_확정되어_후보가_하나만_남으면_이어서_확정한다() -> None:
    left = ledger(("2026-01-05", 1000, "한빛상사"), ("2026-01-05", 1000, "누리마트"))
    right = ledger(("2026-01-05", 1000, "누리마트"), ("2026-01-06", 1000, "한빛상사"))

    assert rows_in(match(left, right, days=1), Category.MATCH) == [((0,), (1,)), ((1,), (0,))]


def test_후보가_하나뿐이면_거래처명이_달라도_맞춘다() -> None:
    result = match(ledger(("2026-01-05", 1000, "홍길동")), ledger(("2026-01-05", 1000, "한빛상사")))

    assert rows_in(result, Category.MATCH) == [((0,), (0,))]


def test_금액_차이로는_후보를_고르지_않는다() -> None:
    # 스펙의 선택 기준은 날짜 차이와 거래처명뿐
    left = ledger(("2026-01-05", 1000))
    right = ledger(("2026-01-05", 1000), ("2026-01-05", 1001))

    assert rows_in(match(left, right, won="5"), Category.REVIEW) == [((0,), (0, 1))]


def test_금액이나_날짜가_비었거나_해석되지_않으면_데이터_문제로_분리한다() -> None:
    left = ledger((None, 1000), ("2026-01-05", ""), ("2026-01-05", "미정"), ("2026-01-05", 0))
    right = ledger(("2026-01-05", 0), ("언젠가", 1000))

    result = match(left, right)

    assert result.issues == (
        DataIssue(IssueCode.BLANK_KEY, (DATE,), left_rows=(0,)),
        DataIssue(IssueCode.BLANK_KEY, (AMOUNT,), left_rows=(1,)),
        DataIssue(IssueCode.INVALID_VALUE, (AMOUNT,), left_rows=(2,)),
        DataIssue(IssueCode.INVALID_VALUE, (DATE,), right_rows=(1,)),
    )
    # 0원은 빈칸이 아니므로 정상 비교
    assert rows_in(result, Category.MATCH) == [((3,), (0,))]


def test_거래처_열이_없어도_대조한다() -> None:
    left = table("날짜 금액", ("2026-01-05", 1000))

    result = compare_amounts(left, left, AMOUNT, DATE)

    assert rows_in(result, Category.MATCH) == [((0,), (0,))]


def test_행_순서를_바꿔도_같은_결과가_나온다() -> None:
    rng = random.Random(7)  # noqa: S311
    names = ["한빛상사", "한빛물산", "누리마트", None]

    def rows() -> list[tuple]:
        return [
            (dt.date(2026, 1, rng.randint(1, 6)), rng.choice([1000, 1003, 2000]), rng.choice(names))
            for _ in range(25)
        ]

    def outcome(left_rows: list[tuple], right_rows: list[tuple]) -> set:
        result = match(ledger(*left_rows), ledger(*right_rows), won="3", days=1)
        return {
            (
                item.category,
                tuple(sorted(map(str, (left_rows[i] for i in item.left_rows)))),
                tuple(sorted(map(str, (right_rows[i] for i in item.right_rows)))),
            )
            for item in result.items
        }

    for _ in range(30):
        left_rows, right_rows = rows(), rows()
        expected = outcome(left_rows, right_rows)
        rng.shuffle(left_rows)
        rng.shuffle(right_rows)
        assert outcome(left_rows, right_rows) == expected


def test_후보가_지나치게_많으면_허용_범위를_줄이도록_안내한다(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(amounts, "MAX_CANDIDATES", 8)
    rows = [("2026-01-05", amount) for amount in (1, 2, 3)]

    with pytest.raises(CompareLimitError):
        match(ledger(*rows), ledger(*rows), won="10")


def test_음수_허용_범위와_잘못된_열_종류를_거부한다() -> None:
    source = ledger(("2026-01-05", 1000))

    with pytest.raises(CompareConfigError):
        match(source, source, won="-1")
    with pytest.raises(CompareConfigError):
        match(source, source, days=-1)
    with pytest.raises(CompareConfigError):
        compare_amounts(source, source, ColumnPair("금액", "금액"), DATE)
