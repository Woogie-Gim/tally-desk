from collections import Counter
from decimal import Decimal

from app.compare.models import Category, CompareResult
from app.table import CellValue, Row, Table


def table(columns: str, *rows: tuple[CellValue | int, ...]) -> Table:
    """첫 데이터 행이 2번 행인 표를 만듦. 숫자는 파일을 읽을 때처럼 Decimal로 바꿈."""
    return Table(
        tuple(columns.split()),
        tuple(
            Row(number, tuple(Decimal(v) if type(v) is int else v for v in values))
            for number, values in enumerate(rows, start=2)
        ),
    )


def rows_in(result: CompareResult, category: Category) -> list[tuple[tuple, tuple]]:
    return [(item.left_rows, item.right_rows) for item in result.items if item.category is category]


def assert_each_row_once(result: CompareResult, left: Table, right: Table) -> None:
    """모든 입력 행이 결과와 데이터 문제를 통틀어 정확히 한 번 나오는지 확인."""
    entries = (*result.items, *result.issues)
    for source, attribute in ((left, "left_rows"), (right, "right_rows")):
        counts = Counter(row for entry in entries for row in getattr(entry, attribute))
        assert counts == dict.fromkeys(range(len(source.rows)), 1)
