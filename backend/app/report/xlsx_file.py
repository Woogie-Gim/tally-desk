"""비교 결과를 엑셀 파일로 저장. 디스크 임시 파일을 만들지 않음."""

import datetime as dt
import io
from decimal import Decimal
from itertools import chain, islice
from unicodedata import east_asian_width

import xlsxwriter
from xlsxwriter.format import Format
from xlsxwriter.worksheet import Worksheet

from app.compare.models import Category
from app.errors import UserError
from app.report.cells import FORMULA_STARTS, Cell, Changed, Percent, clean_text
from app.report.model import Report, SourceNote
from app.report.names import ISSUE_NAME, MODE_CATEGORIES, MODE_NAMES, money_lines, money_name
from app.report.names import money_word as word_of
from app.report.tables import ReportTable, build_tables
from app.report.texts import describe_conditions
from app.table import cell_to_text

# 한 파일에 담는 칸 수. 넘으면 서버 메모리를 과도하게 써서 csv를 안내
DEFAULT_MAX_CELLS = 1_500_000
# 엑셀은 1900년 3월 앞의 날짜를 하루 다르게 셈
_FIRST_DATE = dt.date(1900, 3, 1)
# 엑셀 숫자가 정확하게 담는 자릿수
_MAX_DIGITS = 15
_MIN_WIDTH, _MAX_WIDTH = 8, 45
_WIDTH_SAMPLE = 200
# 문장 열의 너비와 글자 한 줄의 높이
_REASON_WIDTH = 45
_LINE_HEIGHT = 17
_SUMMARY_WIDTHS = (34, 46, 40)

_BASE = {"font_name": "맑은 고딕", "font_size": 10, "valign": "top"}
_HEADER = {
    "bold": True,
    "bg_color": "#1D4E79",
    "font_color": "#FFFFFF",
    "text_wrap": True,
    "valign": "vcenter",
    "border": 1,
    "border_color": "#CBD2D9",
}
_STYLES = {
    # 이전 값은 회색 바탕에 취소선, 새 값은 노란 바탕에 굵게
    "before": {"bg_color": "#E4E7EB", "font_strikeout": True},
    "after": {"bg_color": "#FFE699", "bold": True},
    "title": {"bold": True, "font_size": 16},
    "section": {"bold": True, "bg_color": "#E6EEF6"},
    "wrap": {"text_wrap": True},
    # 오른쪽에 붙는 숫자나 날짜 옆의 글자. 가로 정렬이 없으면 LibreOffice가 들여쓰기를 무시
    "indent": {"indent": 1, "align": "left"},
    "summary": {"text_wrap": True, "align": "left"},
    # 사람이 확인해야 하는 건수
    "alert": {
        "text_wrap": True,
        "align": "left",
        "bold": True,
        "bg_color": "#FCE4D6",
        "font_color": "#9C2A00",
    },
}


# 요약에서 눈에 띄게 표시할 분류
_TO_CHECK = (Category.LEFT_ONLY, Category.RIGHT_ONLY, Category.REVIEW)


class ExportTooLargeError(UserError):
    def __init__(self, cells: int, max_cells: int) -> None:
        super().__init__(
            "export_too_large",
            f"결과가 {cells:,}칸이라 엑셀 파일로 만들 수 없습니다. {max_cells:,}칸까지 됩니다.",
            "일치 항목을 빼거나, 비교할 열을 줄이거나, CSV로 저장해 주세요.",
        )


class _Writer:
    def __init__(self, book: xlsxwriter.Workbook) -> None:
        self._book = book
        self._formats: dict[tuple, Format] = {}

    def format(self, style: str = "", number: str = "", *, quote: bool = False) -> Format:
        key = (style, number, quote)
        if key not in self._formats:
            options = {**_BASE, **_HEADER} if style.startswith("header") else {**_BASE}
            # 바뀐 칸이면서 들여쓰는 칸처럼 여러 모양을 함께 쓸 수 있음
            for name in style.split():
                options |= _STYLES.get(name, {})
            if number:
                options["num_format"] = number
            # 칸을 고쳐 다시 입력해도 수식으로 바뀌지 않게 함
            if quote:
                options["quote_prefix"] = True
            self._formats[key] = self._book.add_format(options)
        return self._formats[key]

    def cell(self, sheet: Worksheet, row: int, column: int, value: Cell, style: str = "") -> None:
        match value:
            case Changed(inner, is_new):
                shown = f"{'after' if is_new else 'before'} {style}".strip()
                self.cell(sheet, row, column, inner, shown)
            case None:
                if style:
                    sheet.write_blank(row, column, None, self.format(style))
            case int():
                sheet.write_number(row, column, value, self.format(style, "0"))
            case Percent(percent):
                shown = self.format(style, "+0.00%;-0.00%;0.00%")
                sheet.write_number(row, column, float(percent / 100), shown)
            case Decimal():
                self._decimal(sheet, row, column, value, style)
            case dt.date() if _to_date(value) >= _FIRST_DATE:
                has_time = isinstance(value, dt.datetime)
                shown = "yyyy-mm-dd hh:mm:ss" if has_time else "yyyy-mm-dd"
                sheet.write_datetime(row, column, value, self.format(style, shown))
            case dt.date():
                self.cell(sheet, row, column, value.isoformat(), style)
            case _:
                text = clean_text(value)
                quote = text.startswith(FORMULA_STARTS)
                # write_string은 = 로 시작해도 수식으로 바꾸지 않음
                sheet.write_string(row, column, text, self.format(style, "@", quote=quote))

    def _decimal(self, sheet: Worksheet, row: int, column: int, value: Decimal, style: str) -> None:
        text = cell_to_text(value)
        whole, _, decimals = text.lstrip("-").partition(".")
        # 끝자리가 바뀌는 큰 수는 글자로 남김
        if len(whole) + len(decimals) > _MAX_DIGITS:
            sheet.write_string(row, column, text, self.format(style, "@"))
            return
        shown = "#,##0" + (f".{'0' * len(decimals)}" if decimals else "")
        sheet.write_number(row, column, float(value), self.format(style, shown))


def _to_date(value: dt.date) -> dt.date:
    return value.date() if isinstance(value, dt.datetime) else value


def write_xlsx(
    report: Report,
    *,
    include_matches: bool,
    saved_at: dt.datetime,
    max_cells: int = DEFAULT_MAX_CELLS,
) -> bytes:
    tables = build_tables(report, include_matches=include_matches)
    cells = sum(table.row_count * len(table.columns) for table in tables)
    if cells > max_cells:
        raise ExportTooLargeError(cells, max_cells)
    buffer = io.BytesIO()
    with xlsxwriter.Workbook(buffer, {"in_memory": True}) as book:
        book.set_properties(
            {"title": f"TallyDesk {report.names.title}", "created": saved_at.replace(tzinfo=None)}
        )
        writer = _Writer(book)
        _write_summary(book, writer, report, tables, saved_at, include_matches=include_matches)
        for table in tables:
            _write_table(book, writer, table)
    return buffer.getvalue()


def _set_print(sheet: Worksheet, title: str) -> None:
    sheet.set_paper(9)
    sheet.set_margins(left=0.4, right=0.4, top=0.7, bottom=0.6)
    # &는 머리글에서 명령이라 두 번 적음
    sheet.set_header(f"&L{title.replace('&', '&&')}")
    sheet.set_footer("&C&P / &N")


def _write_table(book: xlsxwriter.Workbook, writer: _Writer, table: ReportTable) -> None:
    sheet = book.add_worksheet(table.name)
    # 앞의 행으로 열 너비와 들여쓸 열을 정한 뒤 처음부터 씀
    sample = list(islice(table.rows, _WIDTH_SAMPLE))
    right_aligned = [any(map(_is_right_aligned, cells)) for cells in zip(*sample, strict=True)]
    indented = [False, *right_aligned[:-1]]

    widths = []
    for column, name in enumerate(table.columns):
        longest = max(_text_width(name), *(_cell_width(cells[column]) for cells in sample))
        # 자동 필터 단추가 제목을 가리지 않게 여유를 둠
        width = min(_MAX_WIDTH, max(_MIN_WIDTH, longest + 3 + indented[column]))
        widths.append(_REASON_WIDTH if column == table.wrapped else width)
        sheet.set_column(column, column, widths[-1])
        style = "header indent" if indented[column] and not right_aligned[column] else "header"
        sheet.write_string(0, column, clean_text(name), writer.format(style))

    for row, cells in enumerate(chain(sample, table.rows), start=1):
        for column, cell in enumerate(cells):
            styles = []
            if indented[column] and not _is_right_aligned(cell):
                styles.append("indent")
            if column == table.wrapped:
                styles.append("wrap")
                lines = _count_lines(cell or "", widths[column] - indented[column] * 2)
                sheet.set_row(row, lines * _LINE_HEIGHT)
            writer.cell(sheet, row, column, cell, " ".join(styles) if cell is not None else "")
    sheet.set_row(0, 30)
    sheet.freeze_panes(1, 0)
    sheet.autofilter(0, 0, table.row_count, len(table.columns) - 1)
    sheet.repeat_rows(0)
    sheet.set_landscape()
    sheet.fit_to_pages(1, 0)
    _set_print(sheet, table.name)


def _is_right_aligned(cell: Cell) -> bool:
    """엑셀이 오른쪽에 붙여 보여주는 숫자와 날짜인지 여부."""
    value = cell.value if isinstance(cell, Changed) else cell
    return isinstance(value, int | Decimal | dt.date | Percent)


def _count_lines(text: str, width: int) -> int:
    """낱말 단위로 줄을 바꿨을 때의 줄 수. 글꼴 차이로 잘리지 않게 두 칸 여유를 둠."""
    room = width - 2
    count = 0
    for paragraph in text.split("\n"):
        count += 1
        used = 0
        for word in paragraph.split(" "):
            size = _full_width(word)
            if used and used + 1 + size > room:
                count += 1
                used = 0
            # 한 줄보다 긴 낱말은 글자 단위로 나뉨
            count += max(0, size - 1) // room
            used = used + 1 + size if used else (size - 1) % room + 1 if size else 0
    return count


def _full_width(text: str) -> int:
    return sum(2 if east_asian_width(char) in "WF" else 1 for char in text)


def _text_width(text: str) -> int:
    longest = max(text.split("\n"), key=len, default="")
    return _full_width(longest[:_MAX_WIDTH])


def _cell_width(cell: Cell) -> int:
    match cell:
        case None:
            return 0
        case Changed(value):
            return _cell_width(value)
        case Decimal():
            return len(f"{cell:,f}")
        case dt.datetime():
            return 19
        case dt.date():
            return 10
        case Percent():
            return 9
        case _:
            return _text_width(str(cell))


def _write_summary(
    book: xlsxwriter.Workbook,
    writer: _Writer,
    report: Report,
    tables: list[ReportTable],
    saved_at: dt.datetime,
    *,
    include_matches: bool,
) -> None:
    sheet = book.add_worksheet("요약")
    for column, width in enumerate(_SUMMARY_WIDTHS):
        sheet.set_column(column, column, width)
    writer.cell(sheet, 0, 0, f"{report.names.title} 비교 결과", "title")
    row = 2

    def section(*titles: str) -> None:
        nonlocal row
        for column in range(3):
            title = titles[column] if column < len(titles) else None
            writer.cell(sheet, row, column, title, "section")
        row += 1

    def line(*cells: Cell, alert: bool = False) -> None:
        nonlocal row
        lines = 1
        for column, cell in enumerate(cells):
            writer.cell(sheet, row, column, cell, "alert" if alert else "summary")
            if isinstance(cell, str):
                lines = max(lines, _count_lines(cell, _SUMMARY_WIDTHS[column]))
        sheet.set_row(row, lines * _LINE_HEIGHT)
        row += 1

    summary, names = report.summary, report.names
    section("비교한 자료", "파일 이름", "시트와 행")
    line(names.left, report.left_source.label, _place(report.left_source, summary.left_rows))
    line(names.right, report.right_source.label, _place(report.right_source, summary.right_rows))
    row += 1

    section("비교 조건", "내용")
    line("비교 방식", MODE_NAMES[report.settings.mode])
    for name, text in describe_conditions(report.settings, names):
        line(name, text)
    line("비교 실행 시각", report.compared_at.replace(tzinfo=None, microsecond=0))
    line("파일 저장 시각", saved_at.replace(tzinfo=None, microsecond=0))
    row += 1

    section("건수", "건", "시트")
    line("전체", summary.total)
    sheets = {table.category: f"{table.name} 시트" for table in tables}
    for category in MODE_CATEGORIES[report.settings.mode]:
        count = summary.counts[category]
        found = sheets.get(category)
        if found is None:
            found = "0건이라 만들지 않음" if count == 0 else "저장할 때 제외함"
        line(names.categories[category], count, found, alert=count > 0 and category in _TO_CHECK)
    if summary.partner_mismatches:
        line("일치 중 거래처명 다름", summary.partner_mismatches)
    issues = len(report.result.issues)
    line(
        f"{ISSUE_NAME} (전체에 넣지 않음)",
        issues,
        f"{ISSUE_NAME} 시트, 원본 {summary.issue_rows:,}행" if issues else "없음",
        alert=issues > 0,
    )

    for totals in report.money:
        row += 1
        section(f"{word_of(totals.column)} 차이: {money_name(totals.column)}", "값")
        for money in money_lines(totals, names):
            line(money.label, money.value)
        if totals.unknown:
            line(f"{word_of(totals.column)}을 알 수 없어 뺀 항목", totals.unknown)
    if report.money:
        line(f"순 차이는 {names.right}에서 {names.left} 값을 뺀 것입니다.")
        line("한쪽에만 있는 항목은 순 차이에 넣지 않고 따로 더했습니다.")
        line("확인 필요와 데이터 문제는 금액 합계에 넣지 않았습니다.")
    if not include_matches:
        line("일치 항목은 이 파일에 넣지 않았습니다.")
    # 한 쪽에 모두 보이게 세로로 맞춤
    sheet.set_portrait()
    sheet.fit_to_pages(1, 1)
    _set_print(sheet, "요약")


def _place(source: SourceNote, rows: int) -> str:
    return f"{source.sheet} 시트, 제목 {source.header_row}행, 데이터 {rows:,}행"
