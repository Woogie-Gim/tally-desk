"""상세 결과를 csv 한 파일로 저장."""

import csv
import datetime as dt
import io
from decimal import Decimal

from app.report.cells import Cell, Changed, Percent, csv_text
from app.report.model import Report
from app.report.tables import build_detail_table
from app.table import cell_to_text


def write_csv(report: Report, *, include_matches: bool) -> bytes:
    table = build_detail_table(report, include_matches=include_matches)
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow([csv_text(name) for name in table.columns])
    writer.writerows([_to_text(cell) for cell in row] for row in table.rows)
    # BOM이 있어야 엑셀이 UTF-8로 엶
    return buffer.getvalue().encode("utf-8-sig")


def _to_text(cell: Cell) -> str:
    match cell:
        case None:
            return ""
        case Changed(value):
            return _to_text(value)
        case Percent(value):
            return f"{value}%"
        case int() | Decimal() | dt.date():
            return str(cell) if isinstance(cell, int) else cell_to_text(cell)
        case _:
            return csv_text(cell)
