from decimal import Decimal

import pytest
from compare_helpers import table

from app.compare.models import ColumnPair, CompareMode, SingleAmount, SplitAmount
from app.compare.money import MoneyTotals, OneSidedTotals, total_money
from app.compare.settings import CompareSettings, run_compare
from app.normalize import ColumnKind
from app.table import Table

KEY = ColumnPair("코드", "코드", ColumnKind.CODE)
PRICE = ColumnPair("단가", "단가", ColumnKind.AMOUNT)
COUNT = ColumnPair("수량", "수량", ColumnKind.AMOUNT)
AMOUNT = {"left_amount": SingleAmount("금액"), "right_amount": SingleAmount("금액")}


def totals(left: Table, right: Table, settings: CompareSettings) -> tuple[MoneyTotals, ...]:
    return total_money(left, right, settings, run_compare(left, right, settings))


def numbers(item: MoneyTotals) -> tuple[Decimal, ...]:
    return (item.net, item.increase, item.decrease, item.left_only.net, item.right_only.net)


def test_금액_열마다_순_차이와_증가와_감소를_따로_계산한다() -> None:
    left = table(
        "코드 단가 수량",
        ("A", "1,000", 1),
        ("B", 2000, 5),
        ("C", 300, 7),
        ("D", 40, 9),
        ("F", 1, 1),
        ("F", 2, 2),
    )
    right = table(
        "코드 단가 수량",
        ("A", 1500, 1),
        ("B", "1,800원", 8),
        ("C", 300, 7),
        ("E", 70, 11),
        (None, 9, 9),
    )
    settings = CompareSettings(CompareMode.CHANGES, (KEY,), (PRICE, COUNT))

    price, count = totals(left, right, settings)

    # 중복된 F와 기준 값이 빈 행은 데이터 문제라 빠짐
    assert numbers(price) == (300, 500, -200, 40, 70)
    assert numbers(count) == (3, 3, 0, 9, 11)
    assert (price.column, count.column) == (PRICE, COUNT)
    assert (price.unknown, count.unknown) == (0, 0)


def test_금액을_알_수_없는_항목은_더하지_않고_센다() -> None:
    left = table("코드 단가", ("A", None), ("B", 5), ("C", None), ("D", None), ("E", 10))
    right = table("코드 단가", ("A", 100), ("B", "미정"), ("C", None), ("E", 11))

    (price,) = totals(left, right, CompareSettings(CompareMode.CHANGES, (KEY,), (PRICE,)))

    # A와 B는 한쪽을 알 수 없고 D는 왼쪽에만 있는데 비어 있음. 양쪽 다 빈 C는 차이가 없음
    assert numbers(price) == (1, 1, 0, 0, 0)
    assert price.unknown == 3


def test_금액_대조는_허용_오차_안의_차이만_더하고_확인_필요는_뺀다() -> None:
    left = table(
        "일자 금액",
        ("2026-01-05", 1000),
        ("2026-01-06", 500),
        ("2026-01-07", 70),
        ("2026-01-07", 70),
        ("2026-01-09", 8),
    )
    right = table(
        "일자 금액",
        ("2026-01-05", 1003),
        ("2026-01-06", 498),
        ("2026-01-07", 70),
        ("2026-01-10", 90),
    )
    settings = CompareSettings(
        CompareMode.AMOUNTS,
        left_date="일자",
        right_date="일자",
        amount_tolerance=Decimal(5),
        **AMOUNT,
    )

    (total,) = totals(left, right, settings)

    assert numbers(total) == (1, 3, -2, 8, 90)


def test_합산_대조는_양쪽에_모두_있는_묶음만_더한다() -> None:
    left = table(
        "코드 입금 출금", ("A", 100, None), ("A", None, 30), ("B", 5, None), ("C", 9, None)
    )
    right = table("코드 금액", ("A", 50), ("A", 40), ("D", 7), ("C", 1), ("C", "미정"))
    settings = CompareSettings(
        CompareMode.SUMS,
        (KEY,),
        left_amount=SplitAmount("입금", "출금"),
        right_amount=SingleAmount("금액"),
    )

    (total,) = totals(left, right, settings)

    # A는 70과 90. C는 금액을 모르는 행이 있어 확인 필요라 빠짐
    assert numbers(total) == (20, 20, 0, 5, 7)


def one_sided(plus: int, minus: int, split: bool) -> OneSidedTotals:
    return OneSidedTotals(Decimal(plus), Decimal(minus), split)


@pytest.mark.parametrize("mode", [CompareMode.AMOUNTS, CompareMode.SUMS])
def test_한쪽에만_있는_입금과_출금은_금액이_같아도_상쇄하지_않는다(mode: CompareMode) -> None:
    bank = table(
        "코드 일자 입금 출금",
        ("A", "2026-01-05", 330, None),
        ("A", "2026-01-06", 0, 330),
        ("B", "2026-01-07", None, 5),
    )
    book = table(
        "코드 일자 차변 대변", ("C", "2026-03-01", 70, None), ("C", "2026-03-02", None, 70)
    )
    settings = CompareSettings(
        mode,
        (KEY,),
        left_amount=SplitAmount("입금", "출금"),
        right_amount=SplitAmount("차변", "대변"),
        left_date="일자",
        right_date="일자",
    )

    (total,) = totals(bank, book, settings)

    assert total.left_only == one_sided(330, 335, split=True)
    assert total.right_only == one_sided(70, 70, split=True)
    assert (total.left_only.net, total.right_only.net) == (-5, 0)


@pytest.mark.parametrize("mode", [CompareMode.CHANGES, CompareMode.SUMS])
def test_한_열에_섞인_양수와_음수도_나눠_더한다(mode: CompareMode) -> None:
    left = table("코드 금액", ("A", 500), ("B", -500), ("C", "(20)"))
    right = table("코드 금액", ("D", 9))
    pair = ColumnPair("금액", "금액", ColumnKind.AMOUNT)

    (total,) = totals(left, right, CompareSettings(mode, (KEY,), (pair,), **AMOUNT))

    assert total.left_only == one_sided(500, -520, split=False)
    assert total.right_only == one_sided(9, 0, split=False)


def test_금액_열이_없으면_합계도_없다() -> None:
    source = table("코드 이름", ("A", "가"))
    name = ColumnPair("이름", "이름")

    assert totals(source, source, CompareSettings(CompareMode.ROSTER, (KEY,))) == ()
    assert totals(source, source, CompareSettings(CompareMode.CHANGES, (KEY,), (name,))) == ()
