"""올린 파일 하나의 원본과 읽은 시트를 묶어 다룸."""

import threading
from sys import getsizeof

from app.readers import ReadLimits, build_table, inspect_file, read_sheet
from app.store import Parts
from app.table import Sheet, Table

# Row 객체와 튜플 칸 외의 부가 크기 어림값
_ROW_OVERHEAD = 80


def estimate_bytes(sheet: Sheet) -> int:
    """시트가 차지하는 메모리 추정. 같은 글자를 함께 쓰는 경우는 빼지 않아 실제보다 큼."""
    return sum(
        _ROW_OVERHEAD
        + getsizeof(row.values)
        + sum(getsizeof(value) for value in row.values if value is not None)
        for row in sheet.rows
    )


class SourceFile:
    def __init__(
        self, filename: str, data: bytes, label: str | None = None, limits: ReadLimits | None = None
    ) -> None:
        self._limits = limits or ReadLimits()
        info = inspect_file(filename, data, self._limits)
        self.label = label or filename
        self.format = info.format
        self.sheet_names = info.sheet_names
        self._filename = filename
        self._data: bytes | None = data
        self._sheets: dict[str, Sheet] = {}
        self._sizes: dict[str, int] = {}
        # 같은 시트를 동시에 두 번 읽지 않게 함
        self._lock = threading.Lock()

    def sheet(self, name: str | None = None) -> Sheet:
        """시트를 한 번만 읽고 다음부터는 읽어둔 것을 씀."""
        name = self.sheet_names[0] if name is None and self.sheet_names else name
        with self._lock:
            if name not in self._sheets:
                # 원본을 버린 뒤에는 유일한 시트가 이미 읽혀 있음
                sheet = read_sheet(self._filename, self._data or b"", name, self._limits)
                self._sizes[sheet.name] = estimate_bytes(sheet)
                self._sheets[sheet.name] = sheet
                if set(self._sheets) >= set(self.sheet_names):
                    self._data = None
                return sheet
            return self._sheets[name]

    def forget(self, name: str) -> None:
        """보관 공간이 모자랄 때 방금 읽은 시트를 내려놓음."""
        with self._lock:
            if self._data is not None:
                self._sheets.pop(name, None)
                self._sizes.pop(name, None)

    def has_sheet(self, name: str | None) -> bool:
        with self._lock:
            return name in self._sheets

    def table(self, sheet_name: str | None, header_row: int | None) -> Table:
        return build_table(self.sheet(sheet_name), header_row, self._limits)

    def parts(self) -> Parts:
        with self._lock:
            parts = {id(sheet): self._sizes[name] for name, sheet in self._sheets.items()}
            if self._data is not None:
                parts[id(self._data)] = len(self._data)
            return parts

    def sheet_parts(self, name: str | None) -> Parts:
        sheet = self.sheet(name)
        with self._lock:
            return {id(sheet): self._sizes[sheet.name]}
