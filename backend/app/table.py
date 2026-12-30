"""파일 읽기, 표기 통일, 비교가 함께 쓰는 표 자료형."""

import datetime as dt
from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal

# 숫자는 모두 Decimal로 통일. bool은 엑셀 논리값
type CellValue = str | Decimal | bool | dt.date | dt.datetime | dt.time | dt.timedelta | None


@dataclass(frozen=True, slots=True)
class Row:
    # 원본 파일의 행 번호(1부터)
    number: int
    values: tuple[CellValue, ...]
    # 세로 병합 때문에 위 셀의 값으로 채운 열 위치
    filled: frozenset[int] = frozenset()


@dataclass(frozen=True, slots=True)
class Sheet:
    name: str
    # 빈 행은 빠져 있음
    rows: tuple[Row, ...] = field(repr=False)
    # 1904 날짜 체계를 쓰는 엑셀 파일인지 여부
    date_1904: bool = False
    # 계산값 없는 수식이 있는 행 번호. 열 위치별로 모음
    uncalculated: Mapping[int, tuple[int, ...]] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Table:
    # 이름은 서로 겹치지 않음
    columns: tuple[str, ...]
    # 모든 행의 길이는 열 수와 같음
    rows: tuple[Row, ...] = field(repr=False)
    date_1904: bool = False
    # 데이터 행에 있는 것만 열 이름별로 모음
    uncalculated: Mapping[str, tuple[int, ...]] = field(default_factory=dict)


def is_blank(value: CellValue) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def cell_to_text(value: CellValue) -> str:
    """원본 값을 화면 표시와 글자 비교에 쓸 문자열로 바꿈."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, Decimal):
        text = format(value, "f")
        return text.rstrip("0").rstrip(".") if "." in text else text
    if isinstance(value, dt.datetime):
        # 엑셀 날짜 셀은 시각이 0시로 붙어 오므로 날짜만 표시
        if value.time() == dt.time():
            return value.date().isoformat()
        return value.isoformat(sep=" ", timespec="seconds")
    return str(value)
