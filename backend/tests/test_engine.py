import io
import subprocess
import sys
from decimal import Decimal

from openpyxl import Workbook

from app.compare.columns import suggest_column_pairs
from app.compare.keyed import compare_changes
from app.compare.models import Category
from app.readers import build_table, read_sheet


def test_CP949_csv와_제목이_있는_엑셀을_읽어_변경을_찾는다() -> None:
    csv_data = (
        "사번,이름,입사일,기본급\n"
        '00123,김하늘,2026-01-05,"3,000,000원"\n'
        "123,이바다,2026.1.5,2000000\n"
    ).encode("cp949")
    workbook = Workbook()
    for row in (
        ["2월 급여대장"],
        [],
        ["사번", "이름", "입사일", "기본급"],
        ["00123", "김하늘", 46027, 3_100_000],
        ["123", "이바다", 46027, 2_000_000],
    ):
        workbook.active.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    left = build_table(read_sheet("1월.csv", csv_data))
    right = build_table(read_sheet("2월.xlsx", buffer.getvalue()))

    key, *values = suggest_column_pairs(left, right)
    result = compare_changes(left, right, [key], values)

    assert [(item.category, item.left_rows, item.right_rows) for item in result.items] == [
        (Category.CHANGED, (0,), (0,)),
        (Category.MATCH, (1,), (1,)),
    ]
    change = result.items[0].changes[0]
    assert (change.column.left, change.before, change.after, change.amount_diff) == (
        "기본급",
        "3,000,000원",
        Decimal(3_100_000),
        Decimal(100_000),
    )


def test_엔진은_FastAPI를_가져오지_않는다() -> None:
    code = (
        "import sys, app.readers, app.normalize, app.compare.columns, app.compare.keyed, "
        "app.compare.amounts, app.compare.sums, app.report.csv_file, app.report.xlsx_file; "
        "sys.exit(any(name.split('.')[0] in ('fastapi', 'starlette') for name in sys.modules))"
    )

    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0  # noqa: S603
