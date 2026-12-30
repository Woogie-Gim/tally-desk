import csv
import io
from collections.abc import Iterator

from app.readers.errors import ReadError, ReadErrorCode
from app.readers.limits import DEFAULT_LIMITS, ReadLimits, collect_rows
from app.table import Row, Sheet

CSV_SHEET_NAME = "CSV"


def _decode(data: bytes) -> str:
    # CP949는 UTF-8 한글도 다른 글자로 읽어버릴 수 있어 엄격한 UTF-8부터 시도
    for encoding in ("utf-8-sig", "cp949"):
        try:
            text = data.decode(encoding)
        except UnicodeDecodeError:
            continue
        if "\0" not in text:
            return text
    raise ReadError(
        ReadErrorCode.UNKNOWN_ENCODING,
        "csv의 글자 인코딩을 알 수 없습니다.",
        "엑셀에서 CSV UTF-8 형식으로 다시 저장해 주세요.",
    )


def _iter_rows(text: str) -> Iterator[Row]:
    # strict: 닫히지 않은 따옴표가 뒤 행을 삼키는 것을 오류로 처리
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    for number, values in enumerate(reader, start=1):
        # 빈 줄만 수백만 개인 파일도 빨리 끝나도록 행을 만들기 전에 건너뜀
        if values:
            yield Row(number, tuple(value or None for value in values))


def read_csv(data: bytes, limits: ReadLimits = DEFAULT_LIMITS) -> Sheet:
    text = _decode(data)
    try:
        return Sheet(CSV_SHEET_NAME, collect_rows(_iter_rows(text), limits))
    except csv.Error:
        raise ReadError(
            ReadErrorCode.CORRUPT_FILE,
            "csv 형식이 올바르지 않습니다.",
            "따옴표가 제대로 닫혔는지 확인하거나 엑셀에서 다시 저장해 주세요.",
        ) from None
