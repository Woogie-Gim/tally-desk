import datetime as dt
from decimal import Decimal

import pytest
from compare_helpers import table

from app.compare.columns import suggest_column_pairs, suggest_kind
from app.normalize import ColumnKind


def test_이름이_같거나_비슷한_열을_짝짓고_나머지는_제안하지_않는다() -> None:
    left = table("사번 거래처 금액 비고", ("001", "한빛", 1, "x"))
    right = table("금액 거래처명 사번 전표번호", (1, "한빛", "001", "9"))

    pairs = suggest_column_pairs(left, right)

    assert [(pair.left, pair.right) for pair in pairs] == [
        ("사번", "사번"),
        ("거래처", "거래처명"),
        ("금액", "금액"),
    ]


def test_열_하나를_두_번_짝짓지_않고_같은_이름을_우선한다() -> None:
    left = table("거래처명 거래처", ("가", "나"))
    right = table("거래처", ("가",))

    assert [(p.left, p.right) for p in suggest_column_pairs(left, right)] == [("거래처", "거래처")]


def test_공백과_전각_차이는_같은_이름으로_본다() -> None:
    left = table("입사일(양력)", ("2026-01-05",))
    right = table("입사일（양력）", ("2026-01-05",))

    assert len(suggest_column_pairs(left, right)) == 1


@pytest.mark.parametrize(
    ("name", "values", "kind"),
    [
        ("사번", ["1001", "1002"], ColumnKind.CODE),
        ("상품코드", [Decimal(1)], ColumnKind.CODE),
        ("사업자번호", ["123-45-67890"], ColumnKind.ID_NUMBER),
        ("입금계좌", ["110-123-4567"], ColumnKind.ID_NUMBER),
        ("입금일", [Decimal(46027), None], ColumnKind.DATE),
        ("기준", ["2026.1.5", dt.datetime(2026, 1, 6)], ColumnKind.DATE),
        ("금액", ["1,000", "(500)"], ColumnKind.AMOUNT),
        ("3월", [Decimal(10), Decimal(20)], ColumnKind.AMOUNT),
        ("입금자", ["김하늘"], ColumnKind.TEXT),
        ("금액", [*["1,000"] * 4, "미정"], ColumnKind.AMOUNT),
        ("비고", ["1,000", "미정"], ColumnKind.TEXT),
        ("직원", ["1001", "00123"], ColumnKind.CODE),
        ("비고", [None, None], ColumnKind.TEXT),
    ],
)
def test_열_이름과_값으로_종류를_추정한다(name: str, values: list, kind: ColumnKind) -> None:
    assert suggest_kind(name, values) is kind


def test_뒤쪽에_한_번만_나오는_앞자리_0도_놓치지_않는다() -> None:
    assert suggest_kind("직원", [*["1001"] * 1000, "00123"]) is ColumnKind.CODE
