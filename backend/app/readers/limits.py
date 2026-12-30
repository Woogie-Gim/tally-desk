from collections.abc import Iterable

from app.readers.errors import ReadError, ReadErrorCode
from app.table import Row, is_blank

MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_DATA_ROWS = 50_000
MAX_COLUMNS = 200
# 헤더 추정에 쓰는 행 수. 제목 행이 있어도 데이터 5만 행을 읽도록 여유로도 씀
HEADER_SCAN_ROWS = 20


def file_too_large() -> ReadError:
    return ReadError(
        ReadErrorCode.FILE_TOO_LARGE,
        "파일이 10MB를 넘습니다.",
        "필요한 시트나 기간만 남겨 다시 저장해 주세요.",
    )


def too_many_rows() -> ReadError:
    return ReadError(
        ReadErrorCode.TOO_MANY_ROWS,
        f"데이터가 {MAX_DATA_ROWS:,}행을 넘습니다.",
        "필요한 기간이나 부서만 남기고 파일을 나눠 주세요.",
    )


def collect_rows(rows: Iterable[Row]) -> tuple[Row, ...]:
    """빈 행과 오른쪽 빈칸을 빼고 모으면서 제한을 넘으면 바로 멈춤."""
    collected: list[Row] = []
    for row in rows:
        width = len(row.values)
        while width and is_blank(row.values[width - 1]):
            width -= 1
        # 병합으로 채운 값만 있는 행은 위 행의 일부
        if all(i in row.filled or is_blank(row.values[i]) for i in range(width)):
            continue
        if width > MAX_COLUMNS:
            raise ReadError(
                ReadErrorCode.TOO_MANY_COLUMNS,
                f"열이 {MAX_COLUMNS}개를 넘습니다.",
                "비교에 필요한 열만 남겨 다시 저장해 주세요.",
            )
        if len(collected) >= MAX_DATA_ROWS + HEADER_SCAN_ROWS:
            raise too_many_rows()
        collected.append(Row(row.number, row.values[:width], row.filled))
    if not collected:
        raise ReadError(
            ReadErrorCode.EMPTY_SHEET,
            "시트에 내용이 없습니다.",
            "다른 시트를 고르거나 내용이 있는 파일을 올려 주세요.",
        )
    return tuple(collected)
