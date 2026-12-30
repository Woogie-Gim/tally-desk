from enum import StrEnum


class ReadErrorCode(StrEnum):
    UNSUPPORTED_FORMAT = "unsupported_format"
    FORMAT_MISMATCH = "format_mismatch"
    FILE_TOO_LARGE = "file_too_large"
    UNCOMPRESSED_TOO_LARGE = "uncompressed_too_large"
    TOO_MANY_ROWS = "too_many_rows"
    TOO_MANY_COLUMNS = "too_many_columns"
    ENCRYPTED_FILE = "encrypted_file"
    CORRUPT_FILE = "corrupt_file"
    UNKNOWN_ENCODING = "unknown_encoding"
    SHEET_NOT_FOUND = "sheet_not_found"
    EMPTY_SHEET = "empty_sheet"
    HEADER_NOT_FOUND = "header_not_found"
    NO_DATA_ROWS = "no_data_rows"
    FORMULA_NOT_CALCULATED = "formula_not_calculated"


class ReadError(Exception):
    """사용자에게 그대로 보여줄 수 있는 읽기 오류. 셀 값은 메시지에 넣지 않음."""

    def __init__(self, code: ReadErrorCode, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
