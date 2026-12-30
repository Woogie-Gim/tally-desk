from decimal import Decimal

import pytest
from compare_helpers import table

from app.compare.models import ColumnPair, CompareMode, SingleAmount, SplitAmount
from app.normalize import ColumnKind
from app.templates import all_templates, find_template
from app.templates.suggest import suggest_settings

C, T, A = ColumnKind.CODE, ColumnKind.TEXT, ColumnKind.AMOUNT


def suggest(template_id: str, left, right):
    template = find_template(template_id)
    return suggest_settings(left, right, template.mode, template)


def test_스펙의_템플릿_8종과_비교_방식이_모두_있다() -> None:
    assert [(item.name, item.mode) for item in all_templates()] == [
        ("통장과 장부", CompareMode.AMOUNTS),
        ("전산 재고와 실사 재고", CompareMode.CHANGES),
        ("지난달과 이번 달 급여대장", CompareMode.CHANGES),
        ("재직자 명단과 시스템 계정", CompareMode.ROSTER),
        ("이전 단가표와 새 단가표", CompareMode.CHANGES),
        ("신청자와 제출자 명단", CompareMode.ROSTER),
        ("발주와 분할 입고", CompareMode.SUMS),
        ("쇼핑몰 정산서와 자체 매출", CompareMode.SUMS),
    ]


def test_통장은_입출금_두_열과_장부는_차변_대변을_추천한다() -> None:
    bank = table(
        "거래일시 적요 입금액 출금액 잔액 입금일",
        ("2026-01-05 10:00", "한빛", "1,000", None, "9,000", "2026-01-05"),
    )
    book = table("전표번호 일자 거래처명 차변 대변", ("1", "2026-01-05", "한빛", 1000, None))

    settings = suggest("bank-ledger", bank, book)

    assert settings.left_amount == SplitAmount("입금액", "출금액")
    assert settings.right_amount == SplitAmount("차변", "대변")
    assert (settings.left_date, settings.right_date) == ("거래일시", "일자")
    assert (settings.left_partner, settings.right_partner) == ("적요", "거래처명")
    assert (settings.amount_tolerance, settings.day_tolerance) == (Decimal(0), 3)


def test_금액이_한_열이면_한_열로_추천하고_잔액은_고르지_않는다() -> None:
    left = table("일자 잔액 금액", ("2026-01-05", 5000, 1000))
    right = table("일자 잔액 거래액", ("2026-01-05", 5000, 1000))

    settings = suggest("bank-ledger", left, right)

    assert settings.left_amount == SingleAmount("금액")
    assert settings.right_amount == SingleAmount("거래액")
    assert (settings.left_partner, settings.right_partner) == (None, None)


@pytest.mark.parametrize(
    ("template_id", "left", "right", "key", "values"),
    [
        (
            "stock-count",
            table("품번 품명 전산수량", ("001", "볼펜", 3)),
            table("품번 품명 실사수량", ("001", "볼펜", 2)),
            ColumnPair("품번", "품번", C),
            (ColumnPair("전산수량", "실사수량", A), ColumnPair("품명", "품명", T)),
        ),
        (
            "payroll",
            table("사번 성명 기본급 식대", ("001", "가", 100, 10)),
            table("직원번호 성명 기본급 식대", ("001", "가", 100, 10)),
            ColumnPair("사번", "직원번호", C),
            (
                ColumnPair("성명", "성명", T),
                ColumnPair("기본급", "기본급", A),
                ColumnPair("식대", "식대", A),
            ),
        ),
        (
            "price-list",
            table("품목명 단가", ("볼펜", 100)),
            table("품목명 새단가", ("볼펜", 110)),
            ColumnPair("품목명", "품목명", T),
            (ColumnPair("단가", "새단가", A),),
        ),
        (
            "employees-accounts",
            table("성명 이메일", ("가", "a@example.com")),
            table("계정 email 권한", ("a", "a@example.com", "일반")),
            ColumnPair("이메일", "email", C),
            (),
        ),
        (
            "applicants-submitters",
            table("이름 연락처", ("가", "010-0000-0000")),
            table("이름 휴대폰", ("가", "01000000000")),
            ColumnPair("연락처", "휴대폰", ColumnKind.ID_NUMBER),
            (),
        ),
    ],
)
def test_템플릿이_기준_열과_비교_열을_추천한다(template_id, left, right, key, values) -> None:
    settings = suggest(template_id, left, right)

    assert settings.key_pairs == (key,)
    assert settings.value_pairs == values


@pytest.mark.parametrize(
    ("template_id", "left", "right", "key", "amounts"),
    [
        (
            "order-receipt",
            table("발주번호 발주일 발주수량", ("P1", "2026-01-05", 10)),
            table("발주번호 입고일 입고수량", ("P1", "2026-01-06", 10)),
            "발주번호",
            ("발주수량", "입고수량"),
        ),
        (
            "mall-settlement",
            table("주문번호 정산금액 수수료", ("1", 900, 100)),
            table("주문번호 매출액", ("1", 900)),
            "주문번호",
            ("정산금액", "매출액"),
        ),
    ],
)
def test_합산_템플릿이_묶을_열과_금액_열을_추천한다(template_id, left, right, key, amounts) -> None:
    settings = suggest(template_id, left, right)

    assert settings.key_pairs == (ColumnPair(key, key, C),)
    assert (settings.left_amount, settings.right_amount) == tuple(map(SingleAmount, amounts))


def test_템플릿_없이도_코드_열을_기준으로_추천한다() -> None:
    source = table("이름 사번 금액", ("가", "001", 5))

    settings = suggest_settings(source, source, CompareMode.CHANGES)

    assert settings.key_pairs == (ColumnPair("사번", "사번", C),)
    assert settings.value_pairs == (ColumnPair("이름", "이름", T), ColumnPair("금액", "금액", A))


def test_맞는_열이_없으면_비워_둔다() -> None:
    source = table("메모", (None,))

    settings = suggest("bank-ledger", source, source)

    assert (settings.left_amount, settings.left_date) == (None, None)
