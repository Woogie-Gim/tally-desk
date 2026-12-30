from decimal import Decimal

import pytest
from compare_helpers import table

from app.compare.models import ColumnPair, CompareMode, SplitAmount
from app.compare.settings import CompareSettings, run_compare
from app.compare.view import FieldStatus, ResultView
from app.normalize import ColumnKind
from app.report.lines import DisplayLine, field_lines, format_number, format_signed, item_lines
from app.report.names import make_names
from app.templates import find_template

KEY = ColumnPair("코드", "코드", ColumnKind.CODE)
PRICE = ColumnPair("단가", "단가", ColumnKind.AMOUNT)


@pytest.mark.parametrize(
    ("value", "text"),
    [
        ("1234567.50", "1,234,567.5"),
        ("-1000", "-1,000"),
        ("-0.5", "-0.5"),
        ("9007199254740993000", "9,007,199,254,740,993,000"),
        ("0", "0"),
    ],
)
def test_금액에_천_단위_쉼표를_붙인다(value: str, text: str) -> None:
    assert format_number(Decimal(value)) == text


def test_늘어난_값에만_더하기_부호를_붙인다() -> None:
    assert [format_signed(Decimal(n)) for n in (5, 0, -5)] == ["+5", "0", "-5"]


def all_lines(settings, left, right, names):
    result = run_compare(left, right, settings)
    view = ResultView(left, right, settings, result)
    return view, [item_lines(view, entry, names) for entry in result.items]


def test_표의_금액은_쉼표를_붙이고_펼친_화면은_원본_그대로_둔다() -> None:
    left = table("코드 단가 메모", ("A", "1000원", None), ("B", 2000, None), ("C", "미정", None))
    right = table("코드 단가 메모", ("A", 1500, None), ("B", "2,000", None), ("D", 1234, "새로"))
    settings = CompareSettings(CompareMode.CHANGES, (KEY,), (PRICE,))
    names = make_names(settings.mode, None, "가", "나")

    view, (changed, notation, left_only, right_only) = all_lines(settings, left, right, names)

    assert changed == [
        DisplayLine("단가", "1,000", "1,500", FieldStatus.DIFFERENT, "+500", numeric=True)
    ]
    # 같다고 본 값도 원본 표기를 알 수 있음
    assert (notation[0].before, notation[0].after) == ("2,000", "2,000")
    assert notation[0].note == "원본 표기: 2000 / 2,000"
    assert left_only == [DisplayLine("단가", before="미정", numeric=True)]
    assert right_only == [
        DisplayLine("단가", after="1,234", numeric=True),
        DisplayLine("메모", after="새로"),
    ]
    raw = field_lines(view.fields(view.entry(False, 0)))
    assert [(line.before, line.after) for line in raw] == [("A", "A"), ("1000원", "1500")]


def test_입금과_출금은_부호_대신_파일의_말로_표시한다() -> None:
    bank = table("일자 입금 출금", ("2026-01-05", None, "2,000"), ("2026-02-05", 70, 0))
    book = table("일자 차변 대변", ("2026-01-06", 0, 2000))
    settings = CompareSettings(
        CompareMode.AMOUNTS,
        left_amount=SplitAmount("입금", "출금"),
        right_amount=SplitAmount("차변", "대변"),
        left_date="일자",
        right_date="일자",
        day_tolerance=1,
    )
    names = make_names(settings.mode, find_template("bank-ledger"), "", "")

    _, (matched, bank_only) = all_lines(settings, bank, book, names)

    date, amount = matched
    assert date.difference == "+1일"
    assert (amount.before, amount.after) == ("출금 2,000", "대변 2,000")
    assert amount.status is FieldStatus.NOTATION
    assert bank_only[0] == DisplayLine("입금", before="70", numeric=True)


def test_표에서는_0시_정각을_빼고_원본_표기를_알린다() -> None:
    day = ColumnPair("일자", "일자", ColumnKind.DATE)
    left = table("코드 일자", ("A", "2026-01-05 00:00:00"), ("B", "2026-01-05 00:00:00"))
    right = table("코드 일자", ("A", "2026-01-05"), ("B", "2026-01-06 09:30"))
    settings = CompareSettings(CompareMode.CHANGES, (KEY,), (day,))
    names = make_names(settings.mode, None, "가", "나")

    view, lines = all_lines(settings, left, right, names)
    shown = {view.key_text(view.entry(False, index)): line for index, (line,) in enumerate(lines)}

    assert (shown["A"].before, shown["A"].after) == ("2026-01-05", "2026-01-05")
    assert shown["A"].note == "원본 표기: 2026-01-05 00:00:00 / 2026-01-05"
    assert (shown["B"].before, shown["B"].after) == ("2026-01-05", "2026-01-06 09:30")
