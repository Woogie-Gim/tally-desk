import datetime as dt
from decimal import Decimal

import pytest

from app.normalize import ColumnKind, NormalizeRules, normalize_value

TEXT, CODE, AMOUNT, DATE, ID = (
    ColumnKind.TEXT,
    ColumnKind.CODE,
    ColumnKind.AMOUNT,
    ColumnKind.DATE,
    ColumnKind.ID_NUMBER,
)
JAN_5 = dt.date(2026, 1, 5)


def test_사번의_앞자리_0을_보존하고_123과_구분한다() -> None:
    assert normalize_value("00123", CODE) == "00123"
    assert normalize_value(Decimal(123), CODE) == "123"
    assert normalize_value("00123", CODE) != normalize_value("123", CODE)
    # 열 종류를 글자로 골라도 0은 사라지지 않음
    assert normalize_value("00123", TEXT) == "00123"


@pytest.mark.parametrize("kind", list(ColumnKind))
@pytest.mark.parametrize("value", [None, "", "  ", "\u3000"])
def test_빈칸은_종류와_관계없이_None이다(kind: ColumnKind, value: str | None) -> None:
    assert normalize_value(value, kind) is None


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("(1,000)", "-1000"),
        ("-1,000", "-1000"),
        ("1,000원", "1000"),
        ("0", "0"),
        (Decimal(0), "0"),
        ("0원", "0"),
        ("₩1,000", "1000"),
        ("￦1,000", "1000"),
        ("\\1,000", "1000"),
        ("-₩1,000", "-1000"),
        ("₩-1,000", "-1000"),
        ("(₩1,000)", "-1000"),
        ("(1,000원)", "-1000"),
        ("(1,000)원", "-1000"),
        ("（１，０００）", "-1000"),
        ("+1,000", "1000"),
        (" 1,234,567.89 ", "1234567.89"),
        ("0.1", "0.1"),
    ],
)
def test_금액_표기를_Decimal로_통일한다(value: str | Decimal, expected: str) -> None:
    result = normalize_value(value, AMOUNT)

    assert isinstance(result, Decimal)
    assert result == Decimal(expected)


def test_금액의_빈칸과_0은_다르다() -> None:
    assert normalize_value("", AMOUNT) != normalize_value("0", AMOUNT)


@pytest.mark.parametrize("value", ["1,00,0", "1,0000", "(-1,000)", "-", "미정", "10%", "1000만원"])
def test_뜻이_분명하지_않은_금액은_숫자로_추측하지_않는다(value: str) -> None:
    assert normalize_value(value, AMOUNT) == value


@pytest.mark.parametrize(
    "value",
    [
        Decimal(46027),
        "46027",
        Decimal("46027.75"),
        dt.date(2026, 1, 5),
        dt.datetime(2026, 1, 5, 13, 30),
        "2026-01-05",
        "2026.1.5",
        "2026. 1. 5.",
        "2026/01/05",
        "2026년 1월 5일",
        "20260105",
        Decimal(20260105),
        "2026-01-05(월)",
        "2026-01-05 13:30:00",
        "２０２６-０１-０５",
    ],
)
def test_날짜_표기와_엑셀_일련번호를_통일한다(value: object) -> None:
    assert normalize_value(value, DATE) == JAN_5


def test_1904_날짜_체계의_일련번호를_맞춘다() -> None:
    # 1904 체계는 같은 날짜의 일련번호가 1462만큼 작음
    assert normalize_value(Decimal(46027 - 1462), DATE, date_1904=True) == JAN_5


@pytest.mark.parametrize("value", ["2026-02-30", "26.1.5", "01/05/2026", "미정", "123"])
def test_날짜로_확정할_수_없는_값은_글자로_둔다(value: str) -> None:
    assert normalize_value(value, DATE) == value


def test_날짜_열이_아니면_일련번호로_해석하지_않는다() -> None:
    assert normalize_value(Decimal(46027), AMOUNT) == Decimal(46027)
    assert normalize_value(Decimal(46027), CODE) == "46027"


@pytest.mark.parametrize(
    ("left", "right"),
    [
        ("123-45-67890", "1234567890"),
        ("010-1234-5678", "01012345678"),
        ("110 - 123 - 456789", "110123456789"),
    ],
)
def test_번호의_하이픈을_없앤다(left: str, right: str) -> None:
    assert normalize_value(left, ID) == right == normalize_value(right, ID)


def test_하이픈만_있는_번호는_글자로_남긴다() -> None:
    assert normalize_value("-", ID) == "-"


def test_코드의_하이픈은_유지한다() -> None:
    assert normalize_value("A-001", CODE) == "A-001"


@pytest.mark.parametrize(
    "value", ["(주)한빛", "㈜한빛", "주식회사 한빛", "(주) 한빛", "（주）한빛", "( 주 )한빛"]
)
def test_주식회사_표기를_통일한다(value: str) -> None:
    assert normalize_value(value, TEXT) == "(주)한빛"


def test_주식회사가_뒤에_붙은_이름은_앞에_붙은_이름과_구분한다() -> None:
    assert normalize_value("한빛 주식회사", TEXT) == "한빛(주)"


def test_공백과_전각_문자를_통일한다() -> None:
    assert normalize_value("  김  하늘\u3000", TEXT) == "김 하늘"
    assert normalize_value("ＡＢＣ－１２", CODE) == "ABC-12"
    assert normalize_value("ｶﾞ", TEXT) == "ガ"
    # 전각 반각과 무관한 특수 문자는 바꾸지 않음
    assert normalize_value("㎡ ½ ①", TEXT) == "㎡ ½ ①"


def test_맥에서_풀어_쓴_한글을_같은_글자로_본다() -> None:
    assert normalize_value("\u1100\u1161", TEXT) == "가"


@pytest.mark.parametrize(
    ("rule", "value", "kind"),
    [
        ("whitespace", "김  하늘", TEXT),
        ("width", "ＡＢＣ", TEXT),
        ("amount", "1,000", AMOUNT),
        ("date", "2026.1.5", DATE),
        ("id_hyphen", "010-1234-5678", ID),
        ("company", "㈜한빛", TEXT),
    ],
)
def test_끈_규칙은_적용하지_않는다(rule: str, value: str, kind: ColumnKind) -> None:
    off = NormalizeRules(**{rule: False})

    assert normalize_value(value, kind, off) == value
    assert normalize_value(value, kind) != value


def test_규칙을_꺼도_통일이_필요_없는_금액과_날짜는_계산할_수_있다() -> None:
    off = NormalizeRules(amount=False, date=False)

    assert normalize_value("-1000", AMOUNT, off) == Decimal(-1000)
    assert normalize_value("2026-01-05", DATE, off) == JAN_5
    assert normalize_value(dt.datetime(2026, 1, 5), DATE, off) == JAN_5
    assert normalize_value(Decimal(46027), DATE, off) == "46027"


@pytest.mark.parametrize("value", ["-", " - ", "－", "–"])
def test_줄표만_적힌_금액은_규칙을_켰을_때만_0이다(value: str) -> None:
    assert normalize_value(value, AMOUNT) != Decimal(0)
    assert normalize_value(value, AMOUNT, NormalizeRules(dash_zero=True)) == Decimal(0)


def test_줄표_규칙은_다른_금액과_다른_열_종류에_영향이_없다() -> None:
    on = NormalizeRules(dash_zero=True)

    assert normalize_value("-1,000", AMOUNT, on) == Decimal(-1000)
    assert normalize_value("", AMOUNT, on) is None
    assert normalize_value("-", TEXT, on) == "-"
