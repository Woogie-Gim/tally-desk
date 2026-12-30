import datetime as dt
import tempfile
from decimal import Decimal

import pytest
from compare_helpers import table
from export_helpers import (
    COMPARED_AT,
    SAVED_AT,
    make_report,
    read_csv,
    read_xlsx,
    records,
    summary_values,
)

from app.compare.models import ColumnPair, CompareMode, SingleAmount, SplitAmount
from app.compare.settings import CompareSettings
from app.normalize import ColumnKind
from app.report import xlsx_file
from app.report.model import file_name
from app.report.xlsx_file import ExportTooLargeError

KEY = ColumnPair("사번", "사번", ColumnKind.CODE)
PAY = ColumnPair("기본급", "기본급", ColumnKind.AMOUNT)
DAY = ColumnPair("입사일", "입사일", ColumnKind.DATE)
TEAM = ColumnPair("부서", "부서", ColumnKind.TEXT)
BANK = CompareSettings(
    CompareMode.AMOUNTS,
    left_amount=SplitAmount("입금", "출금"),
    right_amount=SplitAmount("차변", "대변"),
    left_date="일자",
    right_date="일자",
    left_partner="적요",
    right_partner="적요",
    day_tolerance=1,
)


@pytest.fixture
def payroll():
    columns = "사번 성명 부서 기본급 입사일"
    joined = dt.date(2020, 3, 2)
    left = table(
        columns,
        ("0012", "김가상", "영업", 1000, joined),
        ("0013", "이예시", "영업", "2,000", "2021.4.5"),
        ("0014", "박가상", "총무", 300, joined),
        ("", "번호없음", "총무", 1, joined),
    )
    right = table(
        columns,
        ("0012", "김가상", "영업", -1500, joined),
        ("0013", "이예시", "영업", 2000, dt.date(2021, 4, 5)),
        ("0015", "최예시", "=1+1", "3,000원", "2026-01-02"),
    )
    settings = CompareSettings(CompareMode.CHANGES, (KEY,), (TEAM, PAY, DAY), change_rate=True)
    return make_report(left, right, settings, "payroll")


def test_해당하는_시트만_템플릿_이름으로_만든다(payroll) -> None:
    assert read_xlsx(payroll).sheetnames == [
        "요약",
        "변경",
        "지난달에만 있음",
        "이번 달에만 있음",
        "데이터 문제",
    ]
    assert read_xlsx(payroll, include_matches=True).sheetnames[-1] == "일치"


def test_변경_칸을_이전_값과_새_값으로_나누고_색을_다르게_한다(payroll) -> None:
    sheet = read_xlsx(payroll)["변경"]

    (row,) = records(sheet)
    assert row == {
        "지난달 행": 2,
        "이번 달 행": 2,
        "사번": "0012",
        "바뀐 열": "기본급",
        # 이 결과에서 한 번도 바뀌지 않은 열은 한 칸만 둠
        "부서": "영업",
        "기본급 (지난달)": 1000,
        "기본급 (이번 달)": -1500,
        "기본급 차이": -2500,
        "기본급 인상률": -2.5,
        "입사일": dt.datetime(2020, 3, 2),
    }
    before, after = sheet["F2"], sheet["G2"]
    assert before.fill.fgColor.rgb != after.fill.fgColor.rgb
    assert before.font.strike
    assert after.font.bold
    assert (after.data_type, after.number_format) == ("n", "#,##0")
    assert sheet["C2"].number_format == "@"
    assert sheet["J2"].number_format == "yyyy-mm-dd"


def test_금액은_숫자_날짜는_날짜_코드는_글자로_저장한다(payroll) -> None:
    book = read_xlsx(payroll, include_matches=True)

    (added,) = records(book["이번 달에만 있음"])
    assert added == {
        "행": 4,
        "사번": "0015",
        "성명": "최예시",
        "부서": "=1+1",
        "기본급": 3000,
        "입사일": dt.datetime(2026, 1, 2),
    }
    (match,) = records(book["일치"])
    assert (match["사번"], match["기본급 (지난달)"]) == ("0013", 2000)
    assert match["입사일 (지난달)"] == match["입사일 (이번 달)"] == dt.datetime(2021, 4, 5)


def test_요약에_파일과_조건과_건수와_금액을_적는다(payroll) -> None:
    book = read_xlsx(payroll)
    values = summary_values(book)

    assert values["지난달"] == "왼쪽.xlsx"
    assert values["이번 달"] == "오른쪽.csv"
    assert values["비교 방식"] == "변경 비교"
    assert values["기준 열"] == "사번 (코드)"
    assert values["허용 오차"] == "없음 (값이 같아야 일치)"
    assert "주식회사 표기 통일" in values["적용한 표기 통일 규칙"]
    assert values["끈 표기 통일 규칙"] == "- 만 적힌 금액을 0으로 보기"
    assert (values["비교 실행 시각"], values["파일 저장 시각"]) == (COMPARED_AT, SAVED_AT)
    assert [values[name] for name in ("전체", "일치", "변경")] == [4, 1, 1]
    assert values["데이터 문제 (전체에 넣지 않음)"] == 1
    assert (values["순 차이"], values["감소 합계"]) == (-2500, -2500)
    assert (values["지난달에만 있는 금액"], values["이번 달에만 있는 금액"]) == (300, 3000)
    assert "일치 항목은 이 파일에 넣지 않았습니다." in values


def test_첫_행_고정과_필터와_인쇄를_설정한다(payroll) -> None:
    for sheet in read_xlsx(payroll).worksheets[1:]:
        assert sheet.freeze_panes == "A2"
        assert sheet.auto_filter.ref == sheet.dimensions
        assert sheet.print_title_rows == "$1:$1"
        assert (sheet.page_setup.orientation, sheet.page_setup.paperSize) == ("landscape", 9)
        assert sheet.page_setup.fitToHeight == 0
        assert sheet.sheet_properties.pageSetUpPr.fitToPage
        widths = [sheet.column_dimensions[c.column_letter].width for c in sheet[1]]
        assert all(8 <= width <= 46 for width in widths)


def test_csv는_분류_열이_있는_한_파일이고_음수는_숫자로_둔다(payroll) -> None:
    rows = read_csv(payroll)

    assert [row["분류"] for row in rows] == [
        "변경",
        "지난달에만 있음",
        "이번 달에만 있음",
        "데이터 문제",
    ]
    changed, _, added, issue = rows
    assert (changed["기본급 (지난달)"], changed["기본급 (이번 달)"]) == ("1000", "-1500")
    assert (changed["기본급 차이"], changed["기본급 인상률"]) == ("-2500", "-250.00%")
    assert changed["입사일 (지난달)"] == "2020-03-02"
    assert changed["사번 (지난달)"] == "0012"
    assert added["부서 (이번 달)"] == "'=1+1"
    assert (added["기본급 (이번 달)"], added["그 밖의 값"]) == ("3000", "성명: 최예시")
    assert "사번 값이 비어" in issue["이유"]
    assert len(read_csv(payroll, include_matches=True)) == 5


DANGEROUS = ["=1+1", "+82-10", "-2+3", "@SUM(A1)", "＝1+1", "\t=1", "-", "-1,000", "a\x00\x0b\x1fb"]


def test_수식으로_볼_수_있는_글자와_제어_문자를_막는다() -> None:
    left = table("이름 =메모", *((f"이름{i}", text) for i, text in enumerate(DANGEROUS)))
    right = table("이름", ("없음",))
    name = ColumnPair("이름", "이름", ColumnKind.TEXT)
    report = make_report(left, right, CompareSettings(CompareMode.ROSTER, (name,)))

    sheet = read_xlsx(report)["왼쪽에만 있음"]
    cells = [row[2] for row in sheet.iter_rows(min_row=2)]
    assert [cell.value for cell in cells] == [*DANGEROUS[:-1], "ab"]
    assert {cell.data_type for cell in (*cells, sheet["C1"])} == {"s"}
    # 칸을 고쳐 다시 입력해도 글자로 남음
    assert all(cell.quotePrefix for cell in cells[:-1])

    notes = [row["그 밖의 값"] for row in read_csv(report)][:-1]
    assert notes[0] == "'=메모: =1+1"
    assert all(note.startswith("'") for note in notes)


def test_csv_칸의_수식은_막고_음수_글자는_그대로_둔다() -> None:
    left = table("코드 메모", *((f"A{i}", text) for i, text in enumerate(DANGEROUS)))
    right = table("코드 메모", *((f"A{i}", "x") for i in range(len(DANGEROUS))))
    pair = ColumnPair("메모", "메모", ColumnKind.TEXT)
    code = ColumnPair("코드", "코드", ColumnKind.CODE)
    report = make_report(left, right, CompareSettings(CompareMode.CHANGES, (code,), (pair,)))

    texts = [row["메모 (왼쪽)"] for row in read_csv(report)]

    assert texts == [*(f"'{text}" for text in DANGEROUS[:-2]), "-1,000", "ab"]


def test_글자를_지운_뒤_수식이_되는_값도_막는다() -> None:
    left = table("코드", ("\x01=1+1",))
    code = ColumnPair("코드", "코드", ColumnKind.CODE)
    report = make_report(left, table("코드", ("B",)), CompareSettings(CompareMode.ROSTER, (code,)))

    assert read_csv(report)[0]["코드 (왼쪽)"] == "'=1+1"
    assert read_xlsx(report)["왼쪽에만 있음"]["B2"].quotePrefix


def test_정확히_담을_수_없는_수와_날짜는_글자로_남긴다() -> None:
    values = ["9007199254740993", Decimal("0.1234567890123456"), Decimal("1E+400"), 12.5]
    left = table("코드 금액 일자", *((f"A{i}", v, "1899-12-31") for i, v in enumerate(values)))
    code = ColumnPair("코드", "코드", ColumnKind.CODE)
    pair = ColumnPair("금액", "금액", ColumnKind.AMOUNT)
    day = ColumnPair("일자", "일자", ColumnKind.DATE)
    right = table("코드 금액 일자", ("B", 1, "2026-01-05 14:30"))
    report = make_report(left, right, CompareSettings(CompareMode.CHANGES, (code,), (pair, day)))
    book = read_xlsx(report)

    rows = records(book["왼쪽에만 있음"])
    assert [row["금액"] for row in rows[:2]] == ["9007199254740993", "0.1234567890123456"]
    assert rows[2]["금액"] == "1" + "0" * 400
    assert rows[3]["금액"] == 12.5
    assert rows[0]["일자"] == "1899-12-31"
    # 적혀 있던 시각도 남김
    assert records(book["오른쪽에만 있음"])[0]["일자"] == dt.datetime(2026, 1, 5, 14, 30)


def test_입금과_출금이_같아도_따로_더하고_행마다_원본_열을_적는다() -> None:
    columns = "일자 적요 입금 출금"
    bank = table(
        columns,
        ("2026-01-05", "가상상사", 330, None),
        ("2026-01-06", "예시물산", None, 330),
        ("2026-01-09", "가상상사", 1000, None),
        ("2026-02-01", "이자", 7, None),
        ("2026-02-01", "이자", 7, None),
        ("2026-02-02", "모름", None, None),
    )
    book = table(
        columns.replace("입금", "차변").replace("출금", "대변"),
        ("2026-01-10", "(주)가상상사", 1000, None),
        ("2026-02-01", "이자", 7, None),
    )
    report = make_report(bank, book, BANK, "bank-ledger")
    file = read_xlsx(report, include_matches=True)
    values = summary_values(file)

    assert (values["통장에만 있는 입금"], values["통장에만 있는 출금"]) == (330, 330)
    assert (values["장부에만 있는 차변"], values["장부에만 있는 대변"]) == (0, 0)
    assert values["허용 오차"] == "금액 0, 날짜 1일"
    only = records(file["통장에만 있음"])
    assert [(row["입금"], row["출금"]) for row in only] == [(330, None), (None, 330)]
    # 확인 필요는 원본 한 행씩 두고 같은 건은 번호가 같음
    review = records(file["확인 필요"])
    assert [(r["번호"], r["파일"], r["행"], r["금액"]) for r in review] == [
        (1, "통장", 5, 7),
        (1, "통장", 6, 7),
        (1, "장부", 3, 7),
    ]
    assert records(file["데이터 문제"])[0]["금액"] is None
    (match,) = records(file["일치"])
    assert match["날짜 차이(일)"] == 1
    assert match["금액 (통장, 출금은 음수)"] == 1000


def test_합산은_묶음마다_합계와_행_번호를_적는다() -> None:
    left = table("번호 금액", ("007", 500), ("008", -5), ("008", 5), ("009", 1))
    right = table("번호 금액", ("007", 200), ("007", 250), ("009", 1))
    code = ColumnPair("번호", "번호", ColumnKind.CODE)
    single = SingleAmount("금액")
    settings = CompareSettings(CompareMode.SUMS, (code,), left_amount=single, right_amount=single)
    report = make_report(left, right, settings, "mall-settlement")
    book = read_xlsx(report)

    (changed,) = records(book["합계 다름"])
    assert changed == {
        "번호": "007",
        "합계 (쇼핑몰 정산서)": 500,
        "합계 (자체 매출)": 450,
        "합계 차이": -50,
        "쇼핑몰 정산서 행 수": 1,
        "자체 매출 행 수": 2,
        "쇼핑몰 정산서 행 번호": 2,
        "자체 매출 행 번호": "2, 3",
    }
    (only,) = records(book["쇼핑몰 정산서에만 있음"])
    assert (only["합계"], only["행 수"]) == (0, 2)
    values = summary_values(book)
    assert values["쇼핑몰 정산서에만 있는 양수 금액"] == 5
    assert values["쇼핑몰 정산서에만 있는 음수 금액"] == -5


def test_차이가_없으면_요약만_만들고_0건임을_적는다() -> None:
    same = table("코드", ("A",))
    code = ColumnPair("코드", "코드", ColumnKind.CODE)
    book = read_xlsx(make_report(same, same, CompareSettings(CompareMode.ROSTER, (code,))))

    assert book.sheetnames == ["요약"]
    places = {row[0]: row[2] for row in book["요약"].iter_rows(values_only=True)}
    assert places["왼쪽에만 있음"] == "0건이라 만들지 않음"
    assert places["일치"] == "저장할 때 제외함"


def test_칸이_너무_많으면_만들기_전에_알린다(payroll) -> None:
    with pytest.raises(ExportTooLargeError, match=r"\d+칸이라 .* 10칸까지"):
        xlsx_file.write_xlsx(payroll, include_matches=False, saved_at=SAVED_AT, max_cells=10)


def test_파일_이름에_템플릿과_시각을_넣는다(payroll) -> None:
    assert file_name(payroll, "xlsx", SAVED_AT) == (
        "tallydesk_지난달과이번달급여대장_20260131_092000.xlsx"
    )


def test_저장하면서_디스크에_임시_파일을_만들지_않는다(
    payroll, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_: object, **__: object) -> None:
        raise AssertionError("임시 파일을 만듦")

    for name in ("mkstemp", "TemporaryFile", "NamedTemporaryFile", "SpooledTemporaryFile"):
        monkeypatch.setattr(tempfile, name, refuse)

    data = xlsx_file.write_xlsx(payroll, include_matches=True, saved_at=SAVED_AT)

    assert data.startswith(b"PK")


def test_엑셀과_글자로_적힌_0시_정각은_빼고_실제_시각은_남긴다() -> None:
    day = ColumnPair("일자", "일자", ColumnKind.DATE)
    code = ColumnPair("코드", "코드", ColumnKind.CODE)
    values = [
        dt.datetime(2026, 1, 5),
        dt.datetime(2026, 1, 5, 0, 0, 0, 400),
        "2026-01-05 00:00:00",
        "2026.1.5 0:00",
        dt.datetime(2026, 1, 5, 9, 30),
        "2026-01-05 00:00:01",
        "46027.5",
    ]
    left = table("코드 일자", *((f"A{i}", value) for i, value in enumerate(values)))
    report = make_report(
        left, table("코드 일자", ("B", "x")), CompareSettings(CompareMode.CHANGES, (code,), (day,))
    )

    cells = [row[2] for row in read_xlsx(report)["왼쪽에만 있음"].iter_rows(min_row=2)]
    assert [cell.number_format for cell in cells] == [
        *["yyyy-mm-dd"] * 4,
        *["yyyy-mm-dd hh:mm:ss"] * 3,
    ]
    assert [row["일자 (왼쪽)"] for row in read_csv(report)][:-1] == [
        *["2026-01-05"] * 4,
        "2026-01-05 09:30:00",
        "2026-01-05 00:00:01",
        "2026-01-05 12:00:00",
    ]


def test_긴_이유와_낱말은_필요한_줄만큼_높이를_잡는다() -> None:
    count = xlsx_file._count_lines
    assert count("", 12) == count("가나다라마", 12) == 1
    # 낱말을 나누지 않으므로 글자 수만으로 센 것보다 많아짐
    assert count("가나다 가나다 가나다", 12) == 3
    assert count("가" * 11, 12) == 3
    assert count("가\n나", 12) == 2
