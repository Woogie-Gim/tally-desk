"""파일 형식 확인과 읽기. HTTP와 무관한 순수 함수만 둠."""

from dataclasses import dataclass
from pathlib import PurePath

from app.readers.csv import CSV_SHEET_NAME, read_csv
from app.readers.errors import ReadError, ReadErrorCode
from app.readers.header import build_table, guess_header_row
from app.readers.limits import DEFAULT_LIMITS, ReadLimits, file_too_large
from app.readers.xlsx import list_xlsx_sheets, read_xlsx
from app.table import Sheet

__all__ = [
    "FileInfo",
    "ReadError",
    "ReadErrorCode",
    "ReadLimits",
    "build_table",
    "guess_header_row",
    "inspect_file",
    "read_sheet",
]

_ZIP_MAGIC = b"PK\x03\x04"
_OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
# 암호가 걸린 xlsx는 OLE 문서 안에 이 이름의 스트림으로 들어 있음
_ENCRYPTED_STREAM = "EncryptedPackage".encode("utf-16-le")


@dataclass(frozen=True, slots=True)
class FileInfo:
    format: str
    sheet_names: tuple[str, ...]


def _check_format(filename: str, data: bytes, limits: ReadLimits) -> str:
    """확장자와 실제 내용을 함께 확인해 xlsx 또는 csv를 반환."""
    if len(data) > limits.file_bytes:
        raise file_too_large(limits)
    extension = PurePath(filename).suffix.lower()
    if extension not in (".xlsx", ".csv"):
        raise ReadError(
            ReadErrorCode.UNSUPPORTED_FORMAT,
            "xlsx와 csv가 아닌 파일입니다.",
            "엑셀에서 xlsx 형식으로 저장한 뒤 올려 주세요.",
        )
    if data.startswith(_OLE_MAGIC):
        if _ENCRYPTED_STREAM in data:
            raise ReadError(
                ReadErrorCode.ENCRYPTED_FILE,
                "암호가 걸린 파일입니다.",
                "엑셀에서 암호를 해제하고 저장한 뒤 다시 올려 주세요.",
            )
        raise ReadError(
            ReadErrorCode.FORMAT_MISMATCH,
            "예전 엑셀(xls) 형식의 파일입니다.",
            "엑셀에서 xlsx 형식으로 저장한 뒤 올려 주세요.",
        )
    if extension == ".csv" and data.startswith(_ZIP_MAGIC):
        raise ReadError(
            ReadErrorCode.FORMAT_MISMATCH,
            "확장자는 csv지만 실제 내용은 csv가 아닙니다.",
            "엑셀 파일이면 확장자를 xlsx로 바꿔 올려 주세요.",
        )
    return extension.removeprefix(".")


def inspect_file(filename: str, data: bytes, limits: ReadLimits = DEFAULT_LIMITS) -> FileInfo:
    """시트 선택에 필요한 형식과 시트 이름을 반환."""
    file_format = _check_format(filename, data, limits)
    names = (CSV_SHEET_NAME,) if file_format == "csv" else list_xlsx_sheets(data, limits)
    return FileInfo(file_format, names)


def read_sheet(
    filename: str,
    data: bytes,
    sheet_name: str | None = None,
    limits: ReadLimits = DEFAULT_LIMITS,
) -> Sheet:
    """시트 하나를 읽음. sheet_name이 없으면 첫 시트. csv는 sheet_name을 쓰지 않음."""
    if _check_format(filename, data, limits) == "csv":
        return read_csv(data, limits)
    return read_xlsx(data, sheet_name, limits)
