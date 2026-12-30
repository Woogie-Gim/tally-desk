"""저장한 파일을 다시 읽는 도우미. 앱의 읽기 코드를 쓰지 않음."""

import csv
import datetime as dt
import io

from openpyxl import load_workbook
from openpyxl.workbook import Workbook

from app.compare.money import total_money
from app.compare.settings import CompareSettings, run_compare
from app.compare.summary import summarize
from app.compare.view import ResultView
from app.report.csv_file import write_csv
from app.report.model import Report, SourceNote
from app.report.names import make_names
from app.report.xlsx_file import write_xlsx
from app.table import Table
from app.templates import find_template

COMPARED_AT = dt.datetime(2026, 1, 31, 9, 5, 7)
SAVED_AT = dt.datetime(2026, 1, 31, 9, 20, 0)


def make_report(
    left: Table, right: Table, settings: CompareSettings, template_id: str | None = None
) -> Report:
    result = run_compare(left, right, settings)
    template = find_template(template_id) if template_id else None
    return Report(
        left,
        right,
        SourceNote("왼쪽.xlsx", "1월", 1),
        SourceNote("오른쪽.csv", "CSV", 3),
        settings,
        result,
        summarize(result, left, right),
        total_money(left, right, settings, result),
        make_names(settings.mode, template, "왼쪽.xlsx", "오른쪽.csv"),
        ResultView(left, right, settings, result),
        COMPARED_AT,
    )


def read_xlsx(report: Report, *, include_matches: bool = False) -> Workbook:
    data = write_xlsx(report, include_matches=include_matches, saved_at=SAVED_AT)
    return load_workbook(io.BytesIO(data))


def records(sheet) -> list[dict]:
    """첫 행을 이름으로 한 행 목록."""
    header, *rows = sheet.iter_rows(values_only=True)
    return [dict(zip(header, row, strict=True)) for row in rows]


def parse_csv(data: bytes) -> list[dict[str, str]]:
    assert data.startswith(b"\xef\xbb\xbf")
    return list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline="")))


def read_csv(report: Report, *, include_matches: bool = False) -> list[dict[str, str]]:
    return parse_csv(write_csv(report, include_matches=include_matches))


def summary_values(book: Workbook) -> dict:
    return {row[0]: row[1] for row in book["요약"].iter_rows(values_only=True) if row[0]}
