"""저장할 칸의 값. 금액은 숫자, 날짜는 날짜, 코드는 글자로 정함."""

import datetime as dt
import re
from dataclasses import dataclass
from decimal import Decimal

from app.normalize import ColumnKind, NormalValue
from app.table import CellValue, cell_to_text, is_blank

# XML에 넣을 수 없는 제어 문자와 짝 없는 대리 문자
_FORBIDDEN = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
# 엑셀 한 칸에 들어가는 글자 수
_MAX_TEXT = 32_767
_CUT_MARK = " (이하 생략)"
# 이 글자로 시작하면 엑셀이 수식으로 볼 수 있음. 전각은 한글 엑셀에서 반각처럼 풀릴 수 있음
FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r", "\n", "＝", "＋", "－", "＠")
_NEGATIVE_NUMBER = re.compile(r"-(\d+|\d{1,3}(,\d{3})+)(\.\d+)?")
_SERIAL_TIME = re.compile(r"\d{5}(\.\d+)")
_CLOCK = re.compile(r"(\d{1,2}):(\d{2})(?::(\d{2}))?")


@dataclass(frozen=True, slots=True)
class Percent:
    """백분율. 10은 10퍼센트."""

    value: Decimal


@dataclass(frozen=True, slots=True)
class Changed:
    """바뀐 칸. 색으로 이전 값과 새 값을 구분."""

    value: "Cell"
    is_new: bool


# 정수는 행 번호와 건수, Decimal은 금액과 수량
type Cell = str | int | Decimal | dt.date | dt.datetime | Percent | Changed | None


def typed_value(value: CellValue, kind: ColumnKind, normal: NormalValue) -> Cell:
    if is_blank(value):
        return None
    if kind is ColumnKind.AMOUNT and isinstance(normal, Decimal):
        return normal
    if kind is ColumnKind.DATE and isinstance(normal, dt.date):
        time = value.time() if isinstance(value, dt.datetime) else _find_time(cell_to_text(value))
        return _join_time(normal, time)
    # 종류를 정하지 않은 열의 엑셀 숫자와 날짜는 그대로 둠
    if kind is ColumnKind.TEXT and isinstance(value, dt.datetime):
        return _join_time(value.date(), value.time())
    if kind is ColumnKind.TEXT and isinstance(value, Decimal | dt.date):
        return value
    return cell_to_text(value)


def _join_time(date: dt.date, time: dt.time | None) -> dt.date:
    """0시 정각은 시각이 없는 날짜로 봄. 초보다 작은 값은 표시하지 않으므로 버림."""
    # 0시도 참으로 치므로 값을 직접 견줌
    if time is None or time.replace(microsecond=0) == dt.time():
        return date
    return dt.datetime.combine(date, time)


def _find_time(text: str) -> dt.time | None:
    """날짜와 함께 적힌 시각을 잃지 않게 찾음."""
    if found := _SERIAL_TIME.fullmatch(text.strip()):
        # 서식 없는 엑셀 날짜는 소수 부분이 하루 중 시각
        seconds = min(round(Decimal(found[1]) * 86_400), 86_399)
        return dt.time(seconds // 3600, seconds // 60 % 60, seconds % 60)
    if not (found := _CLOCK.search(text)):
        return None
    try:
        return dt.time(*(int(part or 0) for part in found.groups()))
    except ValueError:
        return None


def clean_text(text: str) -> str:
    text = _FORBIDDEN.sub("", text.replace("\r\n", "\n").replace("\r", "\n"))
    if len(text) > _MAX_TEXT:
        return text[: _MAX_TEXT - len(_CUT_MARK)] + _CUT_MARK
    return text


def csv_text(text: str) -> str:
    """수식으로 볼 수 있는 글자 앞에 작은따옴표를 붙임. 음수 금액은 숫자로 남김."""
    # 지우고 나면 수식이 되는 경우가 없도록 먼저 정리
    text = clean_text(text)
    if text.startswith(FORMULA_STARTS) and not _NEGATIVE_NUMBER.fullmatch(text):
        return f"'{text}"
    return text
