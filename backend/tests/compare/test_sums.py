from decimal import Decimal

from compare_helpers import assert_each_row_once, rows_in, table

from app.compare.models import (
    AmountPair,
    Category,
    ColumnPair,
    DataIssue,
    IssueCode,
    SingleAmount,
    SplitAmount,
)
from app.compare.sums import compare_sums
from app.normalize import ColumnKind
from app.table import Row, Table

ORDER = ColumnPair("발주번호", "발주번호", ColumnKind.CODE)
QTY = AmountPair(SingleAmount("수량"), SingleAmount("수량"))


def test_분할_입고_합계를_비교하고_원본_행을_남긴다() -> None:
    orders = table("발주번호 수량", ("P-01", 100), ("P-02", "1,000"), ("P-03", 5), ("P-05", 0))
    receipts = table(
        "발주번호 수량",
        ("P-01", 30),
        ("P-02", 400),
        ("P-01", "50"),
        ("P-04", 7),
        ("P-01", 20),
        ("P-02", 500),
        ("P-05", 0),
    )

    result = compare_sums(orders, receipts, [ORDER], QTY)

    assert [
        (i.category, i.left_rows, i.right_rows, i.left_amount, i.right_amount, i.amount_diff)
        for i in result.items
    ] == [
        (Category.MATCH, (0,), (0, 2, 4), Decimal(100), Decimal(100), Decimal(0)),
        (Category.CHANGED, (1,), (1, 5), Decimal(1000), Decimal(900), Decimal(-100)),
        (Category.LEFT_ONLY, (2,), (), Decimal(5), None, None),
        (Category.MATCH, (3,), (6,), Decimal(0), Decimal(0), Decimal(0)),
        (Category.RIGHT_ONLY, (), (3,), None, Decimal(7), None),
    ]
    # 결과의 위치로 원본 행 번호까지 추적
    first = result.items[0]
    assert [receipts.rows[index].number for index in first.right_rows] == [2, 4, 6]
    assert result.issues == ()
    assert_each_row_once(result, orders, receipts)


def test_소수_합계에_오차가_없다() -> None:
    left = table("발주번호 수량", ("1", "0.3"))
    right = table("발주번호 수량", ("1", "0.1"), ("1", "0.1"), ("1", "0.1"))

    assert rows_in(compare_sums(left, right, [ORDER], QTY), Category.MATCH) == [((0,), (0, 1, 2))]


def test_음수를_더하고_앞자리_0이_다른_키는_따로_묶는다() -> None:
    left = table("발주번호 수량", ("001", "1,000"), ("001", "(300)"), ("1", 5))
    right = table("발주번호 수량", ("001", 700))

    result = compare_sums(left, right, [ORDER], QTY)

    assert rows_in(result, Category.MATCH) == [((0, 1), (0,))]
    assert rows_in(result, Category.LEFT_ONLY) == [((2,), ())]


def test_기준_열_여러_개로_묶는다() -> None:
    item = ColumnPair("품목", "품목")
    left = table("발주번호 품목 수량", ("1", "볼펜", 3), ("1", "연필", 4))
    right = table("발주번호 품목 수량", ("1", "연필", 4), ("1", "볼펜", 1), ("1", "볼펜", 2))

    result = compare_sums(left, right, [ORDER, item], QTY)

    assert rows_in(result, Category.MATCH) == [((0,), (1, 2)), ((1,), (0,))]


def test_금액을_알_수_없는_행이_섞인_묶음은_확인_필요로_둔다() -> None:
    left = table("발주번호 수량", ("1", 10), ("2", 10), ("3", "미정"))
    right = table("발주번호 수량", ("1", 10), ("1", None), ("2", "미정"), ("3", "미정"), (None, 1))

    result = compare_sums(left, right, [ORDER], QTY)

    # 남은 행만 더해 일치로 확정하면 안 됨
    assert [(i.category, i.left_rows, i.right_rows, i.amount_diff) for i in result.items] == [
        (Category.REVIEW, (0,), (0,), None),
        (Category.REVIEW, (1,), (), None),
    ]
    assert result.issues == (
        DataIssue(IssueCode.INVALID_VALUE, (QTY,), left_rows=(2,)),
        DataIssue(IssueCode.INVALID_VALUE, (QTY,), right_rows=(1,)),
        DataIssue(IssueCode.INVALID_VALUE, (QTY,), right_rows=(2,)),
        DataIssue(IssueCode.INVALID_VALUE, (QTY,), right_rows=(3,)),
        DataIssue(IssueCode.BLANK_KEY, (ORDER,), right_rows=(4,)),
    )
    assert_each_row_once(result, left, right)


def test_세로로_병합한_금액을_여러_번_더하지_않는다() -> None:
    left = table("발주번호 수량", ("1", 100))
    merged = Table(
        ("발주번호", "수량"),
        (Row(2, ("1", Decimal(100))), Row(3, ("1", Decimal(100)), frozenset({0, 1}))),
    )

    result = compare_sums(left, merged, [ORDER], QTY)

    # 병합으로 채운 100은 별도 금액이 아니라 빈칸
    assert rows_in(result, Category.REVIEW) == [((0,), (0,))]
    assert result.issues == (DataIssue(IssueCode.INVALID_VALUE, (QTY,), right_rows=(1,)),)


def test_입금에서_출금을_뺀_금액을_합산한다() -> None:
    left = table("발주번호 입금 출금", ("1", 1000, 0), ("1", 0, 300), ("2", 5, 5), ("2", 10, None))
    right = table("발주번호 수량", ("1", 700), ("2", 10))
    pair = AmountPair(SplitAmount("입금", "출금"), SingleAmount("수량"))

    result = compare_sums(left, right, [ORDER], pair)

    assert rows_in(result, Category.MATCH) == [((0, 1), (0,))]
    assert rows_in(result, Category.REVIEW) == [((3,), (1,))]
    assert result.issues == (DataIssue(IssueCode.BOTH_AMOUNTS, (pair,), left_rows=(2,)),)
    assert_each_row_once(result, left, right)
