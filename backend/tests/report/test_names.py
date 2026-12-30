from decimal import Decimal

import pytest

from app.compare.models import (
    AmountPair,
    Category,
    ColumnPair,
    CompareMode,
    SingleAmount,
    SplitAmount,
)
from app.compare.money import MoneyTotals, OneSidedTotals
from app.normalize import ColumnKind
from app.report.names import make_names, money_lines, unique_sheet_names, with_subject
from app.templates import find_template


def one_sided(plus: int, minus: int = 0, split: bool = False) -> OneSidedTotals:
    return OneSidedTotals(Decimal(plus), Decimal(minus), split)


def lines_of(template_id: str, totals: MoneyTotals) -> list[tuple[str, int]]:
    template = find_template(template_id)
    names = make_names(template.mode, template, "a.xlsx", "b.xlsx")
    return [(line.label, int(line.value)) for line in money_lines(totals, names)]


def test_통장과_장부는_입금과_출금_차변과_대변으로_나눠_부른다() -> None:
    column = AmountPair(SplitAmount("입금액", "출금액"), SplitAmount("차변", "대변"))
    totals = MoneyTotals(
        column, Decimal(3), Decimal(-2), one_sided(330, 330, True), one_sided(7, 0, True), 0
    )

    assert lines_of("bank-ledger", totals) == [
        ("순 차이", 1),
        ("장부가 더 큰 금액", 3),
        ("통장이 더 큰 금액", 2),
        ("통장에만 있는 입금", 330),
        ("통장에만 있는 출금", 330),
        ("장부에만 있는 차변", 7),
        ("장부에만 있는 대변", 0),
    ]


def test_전후_비교_템플릿만_증가와_감소로_부른다() -> None:
    pay = ColumnPair("기본급", "기본급", ColumnKind.AMOUNT)
    totals = MoneyTotals(pay, Decimal(3), Decimal(-2), one_sided(5), one_sided(5, -5), 0)

    assert lines_of("payroll", totals) == [
        ("순 차이", 1),
        ("증가 합계", 3),
        ("감소 합계", -2),
        ("지난달에만 있는 금액", 5),
        ("이번 달에만 있는 양수 금액", 5),
        ("이번 달에만 있는 음수 금액", -5),
    ]


def test_수량_열은_수량으로_부른다() -> None:
    column = AmountPair(SingleAmount("발주수량"), SingleAmount("입고수량"))
    totals = MoneyTotals(column, Decimal(0), Decimal(-2), one_sided(5), one_sided(0), 0)

    assert [label for label, _ in lines_of("order-receipt", totals)] == [
        "순 차이",
        "입고가 더 큰 수량",
        "발주가 더 큰 수량",
        "발주에만 있는 수량",
        "입고에만 있는 수량",
    ]


@pytest.mark.parametrize(
    ("word", "expected"),
    [
        ("통장", "통장이"),
        ("장부", "장부가"),
        ("자료 (왼쪽)", "자료 (왼쪽)이"),
        ("2월_3", "2월_3이"),
        ("A5", "A5가"),
        ("ledger", "ledger이"),
        ("data", "data가"),
    ],
)
def test_받침에_맞는_조사를_붙인다(word: str, expected: str) -> None:
    assert with_subject(word) == expected


def test_템플릿이_없으면_파일_이름을_쓰고_같으면_어느_쪽인지_붙인다() -> None:
    names = make_names(CompareMode.SUMS, None, "주문.csv", "정산.XLSX")
    same = make_names(CompareMode.ROSTER, None, "명단.csv", "명단.xlsx")

    assert (names.left, names.right, names.title) == ("주문", "정산", "합산 대조")
    assert names.categories[Category.CHANGED] == "합계 다름"
    assert (same.left, same.right) == ("명단 (왼쪽)", "명단 (오른쪽)")


def test_시트_이름은_엑셀_규칙에_맞추고_겹치지_않는다() -> None:
    long = "가" * 40

    names = unique_sheet_names(
        ["요약", f"{long}에만 있음", f"{long}에만 있음", "a/b", "A_B", "'x'"]
    )

    assert names == [
        "요약",
        "가" * 26 + "에만 있음",
        "가" * 23 + "(2)에만 있음",
        "a_b",
        "A_B(2)",
        "x",
    ]
    assert all(len(name) <= 31 for name in names)
