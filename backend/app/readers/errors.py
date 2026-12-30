from enum import StrEnum

from app.errors import UserError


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


class ReadError(UserError):
    """파일을 읽을 수 없는 원인."""
