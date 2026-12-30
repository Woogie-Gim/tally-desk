import io
import re
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal

# 표준 expat이 엔터티 폭탄을 막고 외부 엔터티를 읽지 않으며, 해제 크기는 따로 제한함
from xml.etree.ElementTree import iterparse

from openpyxl import load_workbook
from openpyxl.utils.cell import coordinate_to_tuple, range_boundaries
from openpyxl.utils.datetime import CALENDAR_MAC_1904
from openpyxl.workbook import Workbook

from app.readers.errors import ReadError, ReadErrorCode
from app.readers.limits import DEFAULT_LIMITS, MAX_COLUMNS, ReadLimits, collect_rows
from app.table import CellValue, Row, Sheet

# 00000, 000-00-00000처럼 자릿수를 0으로 채우는 표시 형식
_ZERO_PADDED_FORMAT = re.compile(r"0[0-]*0")


def _corrupt() -> ReadError:
    return ReadError(
        ReadErrorCode.CORRUPT_FILE,
        "파일이 손상되었거나 엑셀(xlsx) 형식이 아닙니다.",
        "엑셀에서 열리는지 확인하고 xlsx로 다시 저장해 주세요.",
    )


@contextmanager
def _open_workbook(data: bytes, limits: ReadLimits) -> Iterator[Workbook]:
    """통합 문서를 열고, 읽는 중 생긴 라이브러리 오류를 손상 파일 오류로 바꿈."""
    workbook = None
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            total = sum(info.file_size for info in archive.infolist())
        if total > limits.uncompressed_bytes:
            raise ReadError(
                ReadErrorCode.UNCOMPRESSED_TOO_LARGE,
                "파일의 압축을 푼 크기가 너무 큽니다.",
                "필요한 시트만 남겨 다시 저장해 주세요.",
            )
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        yield workbook
    except ReadError:
        raise
    except Exception:
        # 깨진 위치에 따라 예외 종류가 제각각. 셀 값이 로그에 남지 않도록 원인 예외는 끊음
        raise _corrupt() from None
    finally:
        if workbook is not None:
            workbook.close()


def list_xlsx_sheets(data: bytes, limits: ReadLimits = DEFAULT_LIMITS) -> tuple[str, ...]:
    with _open_workbook(data, limits) as workbook:
        return tuple(sheet.title for sheet in workbook.worksheets)


type Merge = tuple[int, int, int, int]


def _formula_error(message: str) -> ReadError:
    return ReadError(
        ReadErrorCode.FORMULA_NOT_CALCULATED, message, "엑셀에서 열어 저장한 뒤 다시 올려 주세요."
    )


def _scan_xml(source: io.BufferedIOBase) -> tuple[list[Merge], dict[int, tuple[int, ...]]]:
    """읽기 전용 모드가 알려주지 않는 병합 범위와 계산값 없는 수식의 위치(열별 행 번호)를 찾음."""
    merges: list[Merge] = []
    uncalculated: dict[int, list[int]] = {}
    sheet_data = None
    for event, element in iterparse(source, events=("start", "end")):  # noqa: S314
        tag = element.tag.rpartition("}")[2]
        if event == "start":
            if tag == "sheetData":
                sheet_data = element
            continue
        if tag == "c":
            children = {child.tag.rpartition("}")[2]: child for child in element}
            value = children.get("v")
            # t="str"이면 빈 문자열이 계산 결과인 정상 수식
            if "f" in children and (value is None or not value.text) and element.get("t") != "str":
                if element.get("r") is None:
                    raise _formula_error("계산된 값이 없는 수식이 있습니다.")
                row, column = coordinate_to_tuple(element.get("r"))
                uncalculated.setdefault(column - 1, []).append(row)
        elif tag == "row" and sheet_data is not None:
            sheet_data.clear()
        elif tag == "mergeCell":
            merges.append(range_boundaries(element.get("ref")))
    return merges, {column: tuple(rows) for column, rows in uncalculated.items()}


def _convert(value: object, number_format: str) -> CellValue:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return value or None if isinstance(value, str) else value
    # 엑셀 유효 자릿수인 15자리로 맞춰 float 꼬리값 제거
    number = Decimal(value) if isinstance(value, int) else Decimal(format(value, ".15g"))
    pattern = re.sub(r'[\\"]', "", number_format.split(";")[0])
    if number >= 0 and number == int(number) and _ZERO_PADDED_FORMAT.fullmatch(pattern):
        return _apply_zero_padding(int(number), pattern)
    return number


def _apply_zero_padding(number: int, pattern: str) -> str:
    slots = pattern.count("0")
    digits = str(number).zfill(slots)
    # 자릿수보다 긴 숫자는 엑셀처럼 맨 앞에 붙임
    extra = len(digits) - slots
    rest = iter(digits[extra:])
    return digits[:extra] + "".join(next(rest) if char == "0" else char for char in pattern)


def _iter_rows(sheet, merges: list[Merge]) -> Iterator[Row]:
    # 가로 병합은 첫 칸 값만 의미가 있으므로 세로로만 채움
    starts: dict[int, list[tuple[int, int]]] = {}
    for min_col, min_row, _, max_row in merges:
        if max_row > min_row and min_col <= MAX_COLUMNS:
            starts.setdefault(min_row, []).append((min_col - 1, max_row))

    active: dict[int, tuple[int, CellValue]] = {}
    # 제한보다 한 열 더 읽어 초과 여부를 확인
    for number, cells in enumerate(sheet.iter_rows(max_col=MAX_COLUMNS + 1), start=1):
        values = [
            None if cell.value is None else _convert(cell.value, cell.number_format)
            for cell in cells
        ]
        active = {column: merge for column, merge in active.items() if merge[0] >= number}
        for column, (_, value) in active.items():
            values[column] = value
        yield Row(number, tuple(values), frozenset(active))
        for column, last_row in starts.get(number, ()):
            active[column] = (last_row, values[column])


def read_xlsx(data: bytes, sheet_name: str | None, limits: ReadLimits = DEFAULT_LIMITS) -> Sheet:
    with _open_workbook(data, limits) as workbook:
        sheets = {sheet.title: sheet for sheet in workbook.worksheets}
        if not sheets:
            raise ReadError(
                ReadErrorCode.EMPTY_SHEET,
                "표가 들어 있는 시트가 없습니다.",
                "내용이 있는 파일을 올려 주세요.",
            )
        name = next(iter(sheets)) if sheet_name is None else sheet_name
        if name not in sheets:
            raise ReadError(
                ReadErrorCode.SHEET_NOT_FOUND,
                "선택한 시트를 찾을 수 없습니다.",
                "시트를 다시 골라 주세요.",
            )
        sheet = sheets[name]
        # 파일에 적힌 크기 정보가 틀린 경우가 있어 실제 셀을 끝까지 읽음
        sheet.reset_dimensions()
        # 시트 XML 경로는 공개 API가 없어 내부 메서드 사용
        with sheet._get_source() as source:
            merges, uncalculated = _scan_xml(source)
        try:
            rows = collect_rows(_iter_rows(sheet, merges), limits)
        except ReadError as error:
            if error.code == ReadErrorCode.EMPTY_SHEET and uncalculated:
                raise _formula_error("시트의 모든 값이 계산되지 않은 수식입니다.") from None
            raise
        return Sheet(name, rows, workbook.epoch == CALENDAR_MAC_1904, uncalculated)
