from math import ceil

from openpyxl.utils import get_column_letter

from app.readers.errors import ReadError, ReadErrorCode
from app.readers.limits import (
    DEFAULT_LIMITS,
    HEADER_SCAN_ROWS,
    MAX_COLUMNS,
    ReadLimits,
    too_many_rows,
)
from app.table import CellValue, Row, Sheet, Table, cell_to_text, is_blank

# 가장 넓은 행 대비 이 비율 이상 채워져야 헤더 후보로 봄
_MIN_WIDTH_RATIO = 0.6


def _count_cells(row: Row) -> int:
    return sum(not is_blank(value) for value in row.values)


def _is_label(value: CellValue) -> bool:
    # 글자가 하나도 없는 값(숫자, 날짜, 금액)은 열 이름으로 보지 않음
    return isinstance(value, str) and any(char.isalpha() for char in value)


def _is_label_row(row: Row) -> bool:
    return all(is_blank(value) or _is_label(value) for value in row.values)


def guess_header_row(sheet: Sheet) -> int:
    """헤더로 보이는 행의 원본 행 번호를 반환. 사용자가 바꿀 수 있는 제안값."""
    rows = sheet.rows[:HEADER_SCAN_ROWS]
    min_cells = ceil(max(_count_cells(row) for row in rows) * _MIN_WIDTH_RATIO)
    wide = [i for i, row in enumerate(rows) if _count_cells(row) >= min_cells]
    index = next((i for i in wide if _is_label_row(rows[i])), wide[0])
    # 두 줄 헤더면 더 자세한 아래 줄을 선택
    while (
        index + 1 < len(rows)
        and _is_label_row(rows[index])
        and _is_label_row(rows[index + 1])
        and _count_cells(rows[index + 1]) > _count_cells(rows[index])
    ):
        index += 1
    return rows[index].number


def _column_names(header: Row, width: int) -> tuple[str, ...]:
    names: list[str] = []
    used: set[str] = set()
    for index in range(width):
        value = header.values[index] if index < len(header.values) else None
        base = " ".join(cell_to_text(value).split()) or f"열 {get_column_letter(index + 1)}"
        name, suffix = base, 2
        while name in used:
            name, suffix = f"{base} ({suffix})", suffix + 1
        used.add(name)
        names.append(name)
    return tuple(names)


def build_table(
    sheet: Sheet, header_row: int | None = None, limits: ReadLimits = DEFAULT_LIMITS
) -> Table:
    """헤더 행을 기준으로 열 이름과 데이터 행을 나눔. header_row는 원본 행 번호."""
    number = guess_header_row(sheet) if header_row is None else header_row
    header = next((row for row in sheet.rows if row.number == number), None)
    if header is None:
        raise ReadError(
            ReadErrorCode.HEADER_NOT_FOUND,
            "선택한 헤더 행에 내용이 없습니다.",
            "열 이름이 있는 행 번호를 골라 주세요.",
        )
    data = [row for row in sheet.rows if row.number > number]
    if not data:
        raise ReadError(
            ReadErrorCode.NO_DATA_ROWS,
            "헤더 행 아래에 데이터가 없습니다.",
            "헤더 행을 더 위쪽으로 바꾸거나 다른 시트를 골라 주세요.",
        )
    if len(data) > limits.data_rows:
        raise too_many_rows(limits)

    # 계산값 없는 수식뿐인 열도 목록에 남겨 사용자가 알 수 있게 함
    formula_columns = [column + 1 for column in sheet.uncalculated if column < MAX_COLUMNS]
    width = max(len(header.values), *(len(row.values) for row in data), *formula_columns)
    names = _column_names(header, width)
    return Table(
        names,
        tuple(
            Row(row.number, row.values + (None,) * (width - len(row.values)), row.filled)
            for row in data
        ),
        sheet.date_1904,
        {
            names[column]: rows
            for column, all_rows in sheet.uncalculated.items()
            if column < width and (rows := tuple(row for row in all_rows if row > number))
        },
    )
