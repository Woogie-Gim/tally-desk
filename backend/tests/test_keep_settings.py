from dataclasses import replace
from decimal import Decimal

from compare_helpers import table

from app.compare.models import ColumnPair, CompareMode, SingleAmount, SplitAmount
from app.normalize import ColumnKind, NormalizeRules
from app.table import Table
from app.templates.keep import keep_settings
from app.templates.suggest import suggest_settings

C, T, A = ColumnKind.CODE, ColumnKind.TEXT, ColumnKind.AMOUNT


def keep(previous, before: tuple[Table, Table], after: tuple[Table, Table]):
    old_columns = (before[0].columns, before[1].columns)
    suggested = suggest_settings(*after, previous.mode)
    return keep_settings(previous, old_columns, suggested, *after)


def test_이름이_같은_열의_설정과_규칙은_그대로_둔다() -> None:
    source = table("사번 이름 금액 비고", ("001", "가", 5, "x"))
    # 이름을 기준으로 바꾸고 종류를 고치고 비고는 일부러 뺀 상태
    edited = replace(
        suggest_settings(source, source, CompareMode.CHANGES),
        key_pairs=(ColumnPair("이름", "이름", C),),
        value_pairs=(ColumnPair("금액", "금액", T),),
        rules=NormalizeRules(company=False, dash_zero=True),
        change_rate=True,
    )
    other_sheet = table("이름 금액 사번 비고 부서", ("나", 7, "002", "y", "영업"))

    assert keep(edited, (source, source), (other_sheet, source)) == edited


def test_사라진_열만_다시_추천한다() -> None:
    before = table("사번 기본급 식대", ("001", 5, 1))
    previous = replace(
        suggest_settings(before, before, CompareMode.CHANGES),
        value_pairs=(ColumnPair("기본급", "기본급", T), ColumnPair("식대", "식대", A)),
    )
    left = table("사번 기본급여 식대", ("001", 5, 1))

    settings = keep(previous, (before, before), (left, before))

    assert settings.key_pairs == (ColumnPair("사번", "사번", C),)
    # 남은 쪽 열과 고친 종류는 유지
    assert settings.value_pairs == (
        ColumnPair("기본급여", "기본급", T),
        ColumnPair("식대", "식대", A),
    )


def test_대신할_열이_없으면_사라진_칸만_비워_둔다() -> None:
    before = table("사번 금액 메모", ("001", 5, "x"))
    previous = replace(
        suggest_settings(before, before, CompareMode.CHANGES),
        key_pairs=(ColumnPair("사번", "사번", T),),
        value_pairs=(ColumnPair("금액", "금액", A), ColumnPair("메모", "메모", T)),
    )
    left = table("가나 금액 다라", ("001", 5, "x"))

    settings = keep(previous, (before, before), (left, before))

    assert settings.key_pairs == (ColumnPair("", "사번", T),)
    assert settings.value_pairs == (ColumnPair("금액", "금액", A), ColumnPair("", "메모", T))
    # 시트를 되돌리면 비었던 칸이 다시 채워짐
    assert keep(settings, (left, before), (before, before)) == previous


def test_양쪽에서_사라진_짝은_새로_생긴_열로만_채운다() -> None:
    before = table("사번 1월급여 비고", ("001", 5, "x"))
    previous = replace(
        suggest_settings(before, before, CompareMode.CHANGES),
        value_pairs=(ColumnPair("1월급여", "1월급여", A),),
    )
    after = table("사번 2월급여 비고", ("001", 5, "x"))

    settings = keep(previous, (before, before), (after, after))

    # 일부러 뺀 비고가 되살아나지 않음
    assert settings.value_pairs == (ColumnPair("2월급여", "2월급여", A),)


def test_금액_대조의_열도_남은_것은_유지하고_허용_범위도_둔다() -> None:
    bank = table("거래일자 적요 입금 출금 금액", ("2026-01-05", "한빛", 5, None, 5))
    book = table("일자 거래처 금액", ("2026-01-05", "한빛", 5))
    previous = replace(
        suggest_settings(bank, book, CompareMode.AMOUNTS),
        left_amount=SingleAmount("금액"),
        left_partner=None,
        right_partner=None,
        day_tolerance=9,
        amount_tolerance=Decimal(3),
    )
    new_book = table("전표일자 거래처 차변 대변", ("2026-01-05", "한빛", 5, None))

    settings = keep(previous, (bank, book), (bank, new_book))

    assert settings.left_amount == SingleAmount("금액")
    assert settings.right_amount == SplitAmount("차변", "대변")
    assert (settings.left_date, settings.right_date) == ("거래일자", "전표일자")
    # 사용 안 함으로 둔 거래처는 다시 켜지지 않음
    assert (settings.left_partner, settings.right_partner) == (None, None)
    assert (settings.day_tolerance, settings.amount_tolerance) == (9, 3)
