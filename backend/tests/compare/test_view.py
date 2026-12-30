from decimal import Decimal

import pytest
from compare_helpers import table

from app.compare.models import Category, ColumnPair, CompareMode, SingleAmount, SplitAmount
from app.compare.rate import ChangeRate, RateProblem
from app.compare.settings import CompareSettings, run_compare
from app.compare.view import Field, FieldStatus, ResultView, SortKey, ViewQuery
from app.normalize import ColumnKind

CODE = ColumnPair("코드", "코드", ColumnKind.CODE)
NAME = ColumnPair("이름", "이름")
PRICE = ColumnPair("단가", "단가", ColumnKind.AMOUNT)

LEFT = table(
    "코드 이름 단가",
    ("A", "㈜한빛", "1,000"),
    ("B", "누리", 2000),
    ("C", "가온", 0),
    ("D", "다온", 5),
    ("F", "새별", 7),
)
RIGHT = table(
    "코드 이름 단가",
    ("E", "마루", 9),
    ("C", "가온", 300),
    ("B", "누리마트", 1500),
    ("A", "주식회사 한빛", 1000),
    ("F", "새별", 7),
)


def make_view(settings: CompareSettings, left=LEFT, right=RIGHT) -> ResultView:
    return ResultView(left, right, settings, run_compare(left, right, settings))


@pytest.fixture
def view() -> ResultView:
    return make_view(CompareSettings(CompareMode.CHANGES, (CODE,), (NAME, PRICE), change_rate=True))


def keys(view: ResultView, **query) -> list[str]:
    parsed = ViewQuery(**query)
    return [view.key_text(view.entry(parsed.issues, index)) for index in view.select(parsed)]


def test_기본_순서는_확인할_항목부터이고_일치는_마지막이다(view: ResultView) -> None:
    assert keys(view) == ["B", "C", "D", "E", "A", "F"]


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ({"sort": SortKey.KEY}, ["A", "B", "C", "D", "E", "F"]),
        ({"sort": SortKey.KEY, "descending": True}, ["F", "E", "D", "C", "B", "A"]),
        # 왼쪽에 행이 없는 E는 방향과 관계없이 마지막
        ({"sort": SortKey.LEFT_ROW, "descending": True}, ["F", "D", "C", "B", "A", "E"]),
        ({"sort": SortKey.RIGHT_ROW}, ["E", "C", "B", "A", "F", "D"]),
        # B는 -500, C는 +300. 짝이 없는 D와 E는 차이가 없어 마지막
        ({"sort": SortKey.DIFFERENCE}, ["B", "A", "F", "C", "D", "E"]),
        ({"sort": SortKey.DIFFERENCE, "descending": True}, ["C", "A", "F", "B", "D", "E"]),
    ],
)
def test_열을_기준으로_정렬한다(view: ResultView, query: dict, expected: list[str]) -> None:
    assert keys(view, **query) == expected


@pytest.mark.parametrize(
    ("search", "expected"),
    [
        ("누리", ["B"]),
        ("  마루 ", ["E"]),
        ("ｂ", ["B"]),
        ("1000", ["A"]),
        ("1,500", ["B"]),
        # 옆 칸과 이어진 글자는 찾지 않음
        ("가온0", []),
        ("없는 값", []),
    ],
)
def test_양쪽_원본_값에서_검색한다(view: ResultView, search: str, expected: list[str]) -> None:
    assert keys(view, search=search) == expected


def test_분류와_바뀐_열로_거른다(view: ResultView) -> None:
    assert keys(view, categories=frozenset({Category.CHANGED})) == ["B", "C"]
    assert keys(view, changed_column=0) == ["B"]
    assert keys(view, changed_column=1) == ["B", "C"]
    assert keys(view, changed_column=9) == []


def fields_of(view: ResultView, key: str) -> list[Field]:
    index = next(i for i in range(6) if view.key_text(view.entry(False, i)) == key)
    return view.fields(view.entry(False, index))


def test_표기만_다른_값은_원본을_함께_보여준다(view: ResultView) -> None:
    code, name, price = fields_of(view, "A")

    assert code.status is FieldStatus.SAME
    assert (name.status, name.before, name.after) == (
        FieldStatus.NOTATION,
        "㈜한빛",
        "주식회사 한빛",
    )
    assert (price.status, price.before, price.after) == (FieldStatus.NOTATION, "1,000", "1000")


def test_바뀐_금액에는_차이와_인상률이_붙는다(view: ResultView) -> None:
    price = fields_of(view, "B")[2]
    from_zero = fields_of(view, "C")[2]

    assert (price.status, price.amount_diff) == (FieldStatus.DIFFERENT, Decimal(-500))
    assert price.rate == ChangeRate(percent=Decimal("-25.00"))
    assert from_zero.rate == ChangeRate(problem=RateProblem.PREVIOUS_ZERO)
    assert fields_of(view, "D") == []


def test_인상률은_고른_경우에만_금액_열에_붙는다(view: ResultView) -> None:
    plain = make_view(CompareSettings(CompareMode.CHANGES, (CODE,), (NAME, PRICE)))

    assert [item.rate for item in fields_of(plain, "B")] == [None, None, None]
    assert [item.rate is None for item in fields_of(view, "B")] == [True, True, False]


def test_금액_대조는_날짜와_금액과_거래처의_원본을_견준다() -> None:
    left = table("일자 적요 입금 출금", ("2026-01-05", "㈜한빛", "1,000", None))
    right = table("날짜 거래처 금액", ("2026.1.6", "한빛", 1001))
    view = make_view(
        CompareSettings(
            CompareMode.AMOUNTS,
            left_amount=SplitAmount("입금", "출금"),
            right_amount=SingleAmount("금액"),
            left_date="일자",
            right_date="날짜",
            left_partner="적요",
            right_partner="거래처",
            amount_tolerance=Decimal(1),
            day_tolerance=1,
        ),
        left,
        right,
    )

    date, amount, partner = view.fields(view.entry(False, 0))

    assert date.status is FieldStatus.DIFFERENT
    assert (amount.before, amount.after, amount.amount_diff) == ("입금 1,000", "1001", 1)
    assert partner.status is FieldStatus.NOTATION
    assert view.key_text(view.entry(False, 0)) == "2026-01-05 / ㈜한빛"
    assert (amount.before_value, amount.after_value) == (1000, 1001)


def test_데이터_문제도_검색하고_정렬한다() -> None:
    left = table("코드", ("A",), ("A",), (None,))
    right = table("코드", ("B",), ("B",))
    view = make_view(CompareSettings(CompareMode.ROSTER, (CODE,)), left, right)

    assert keys(view, issues=True) == ["A", "", "B"]
    assert keys(view, issues=True, search="b") == ["B"]
    assert keys(view, issues=True, sort=SortKey.KEY, descending=True) == ["B", "A", ""]
