import datetime as dt
from dataclasses import replace
from decimal import Decimal

import pytest
from compare_helpers import assert_each_row_once, rows_in, table

from app.compare.keyed import compare_changes, compare_roster
from app.compare.models import (
    Category,
    CellChange,
    ColumnPair,
    CompareConfigError,
    DataIssue,
    IssueCode,
)
from app.normalize import ColumnKind, NormalizeRules

EMP = ColumnPair("사번", "사번", ColumnKind.CODE)
NAME = ColumnPair("이름", "이름")
PAY = ColumnPair("금액", "금액", ColumnKind.AMOUNT)


def test_추가와_삭제와_수정_셀을_찾는다() -> None:
    left = table("사번 이름 금액", ("001", "가", "1,000"), ("002", "나", "2,000"), ("003", "다", 0))
    right = table(
        "사번 이름 금액", ("004", "라", "1"), ("002", "나", "2,500원"), ("001", "가", "1000")
    )

    result = compare_changes(left, right, [EMP], [NAME, PAY])

    # 표기만 다른 001은 일치
    assert rows_in(result, Category.MATCH) == [((0,), (2,))]
    assert rows_in(result, Category.LEFT_ONLY) == [((2,), ())]
    assert rows_in(result, Category.RIGHT_ONLY) == [((), (0,))]
    changed = [item for item in result.items if item.category is Category.CHANGED]
    assert [(item.left_rows, item.right_rows) for item in changed] == [((1,), (1,))]
    # 결과에는 표기 통일 전 원본 값이 남음
    assert changed[0].changes == (CellChange(PAY, "2,000", "2,500원", Decimal(500)),)
    assert_each_row_once(result, left, right)


def test_사번_00123과_123은_다른_사람이다() -> None:
    left = table("사번", ("00123",))
    right = table("사번", (Decimal(123),))

    for result in (compare_changes(left, right, [EMP], []), compare_roster(left, right, [EMP])):
        assert rows_in(result, Category.LEFT_ONLY) == [((0,), ())]
        assert rows_in(result, Category.RIGHT_ONLY) == [((), (0,))]


def test_빈칸과_0은_수정으로_표시한다() -> None:
    left = table("사번 금액", ("001", None), ("002", "0"))
    right = table("사번 금액", ("001", Decimal(0)), ("002", "0원"))

    result = compare_changes(left, right, [EMP], [PAY])

    assert rows_in(result, Category.CHANGED) == [((0,), (0,))]
    assert result.items[0].changes == (CellChange(PAY, None, Decimal(0)),)
    assert rows_in(result, Category.MATCH) == [((1,), (1,))]


def test_날짜_일련번호와_표기가_다른_날짜는_일치한다() -> None:
    date = ColumnPair("입사일", "입사일", ColumnKind.DATE)
    left = table("사번 입사일", ("1", Decimal(46027)), ("2", dt.datetime(2026, 1, 5)))
    right = table("사번 입사일", ("1", "2026-01-05"), ("2", "2026.1.5"))

    result = compare_changes(left, right, [EMP], [date])

    assert rows_in(result, Category.MATCH) == [((0,), (0,)), ((1,), (1,))]


@pytest.mark.parametrize("mode", ["변경", "명단"])
def test_기준_값이_중복되면_행을_늘리지_않고_데이터_문제로_분리한다(mode: str) -> None:
    left = table("사번 이름", ("001", "가"), ("001", "나"), ("002", "다"), ("003", "라"))
    right = table(
        "사번 이름", ("001", "가"), ("001", "나"), ("001", "다"), ("003", "라"), ("003", "마")
    )

    result = (
        compare_changes(left, right, [EMP], [NAME])
        if mode == "변경"
        else compare_roster(left, right, [EMP])
    )

    assert result.issues == (
        DataIssue(IssueCode.DUPLICATE_KEY, (EMP,), (0, 1), (0, 1, 2)),
        # 한쪽만 중복돼도 어느 행과 맞출지 알 수 없음
        DataIssue(IssueCode.DUPLICATE_KEY, (EMP,), (3,), (3, 4)),
    )
    assert [(item.category, item.left_rows) for item in result.items] == [
        (Category.LEFT_ONLY, (2,))
    ]
    assert_each_row_once(result, left, right)


def test_표기를_통일한_뒤_같아지는_기준_값도_중복이다() -> None:
    company = ColumnPair("거래처", "거래처")
    left = table("거래처", ("㈜한빛",), ("주식회사 한빛",))
    right = table("거래처", ("(주)한빛",))

    result = compare_roster(left, right, [company])

    assert result.issues == (DataIssue(IssueCode.DUPLICATE_KEY, (company,), (0, 1), (0,)),)
    assert result.items == ()


def test_기준_열이_여러_개면_모두_같아야_같은_행이다() -> None:
    left = table("사번 이름", ("001", "가"), ("001", "나"), ("002", None))
    right = table("사번 이름", ("001", "나"), ("001", "다"), (None, None))

    result = compare_roster(left, right, [EMP, NAME])

    assert rows_in(result, Category.MATCH) == [((1,), (0,))]
    assert rows_in(result, Category.LEFT_ONLY) == [((0,), ())]
    assert rows_in(result, Category.RIGHT_ONLY) == [((), (1,))]
    # 하나라도 비면 분리하고 어느 열이 비었는지 남김
    assert result.issues == (
        DataIssue(IssueCode.BLANK_KEY, (NAME,), left_rows=(2,)),
        DataIssue(IssueCode.BLANK_KEY, (EMP, NAME), right_rows=(2,)),
    )
    assert_each_row_once(result, left, right)


def test_이름이_다른_열도_짝지어_비교한다() -> None:
    left = table("사번", ("001",))
    right = table("직원번호", ("001",))

    result = compare_roster(left, right, [ColumnPair("사번", "직원번호", ColumnKind.CODE)])

    assert rows_in(result, Category.MATCH) == [((0,), (0,))]


def test_규칙을_끄면_표기_차이도_수정으로_본다() -> None:
    left = table("사번 금액", ("001", "1,000"))
    right = table("사번 금액", ("001", "1000"))

    result = compare_changes(left, right, [EMP], [PAY], NormalizeRules(amount=False))

    assert rows_in(result, Category.CHANGED) == [((0,), (0,))]


def test_잘못된_열_설정을_거부한다() -> None:
    source = table("사번", ("001",))

    with pytest.raises(CompareConfigError):
        compare_roster(source, source, [])
    with pytest.raises(CompareConfigError):
        compare_roster(source, source, [ColumnPair("없음", "사번")])
    with pytest.raises(CompareConfigError):
        compare_changes(source, source, [EMP], [NAME])


def test_계산값_없는_수식은_비교에_쓰는_열에_있을_때만_막는다() -> None:
    source = table("사번 이름 금액", ("001", "가", None))
    broken = replace(source, uncalculated={"금액": (2,)})

    assert compare_changes(source, broken, [EMP], [NAME]).items[0].category is Category.MATCH
    with pytest.raises(CompareConfigError) as error:
        compare_changes(source, broken, [EMP], [NAME, PAY])
    assert "금액 열의 2행" in error.value.message
