"""열 짝짓기와 열 종류 제안. 사용자가 바꿀 수 있는 초깃값."""

import datetime as dt
from collections.abc import Sequence
from decimal import Decimal

from app.compare.models import ColumnPair
from app.compare.similarity import similarity
from app.normalize import ColumnKind, parse_amount, parse_date, unify_width
from app.table import CellValue, Table, is_blank

MIN_COLUMN_SIMILARITY = 0.7
_SAMPLE_SIZE = 200
# 미정 같은 값이 조금 섞여도 날짜나 금액 열로 봄
_MIN_VALID_RATIO = 0.8

_ID_WORDS = ("사업자", "전화", "휴대폰", "핸드폰", "연락처", "계좌")
_CODE_WORDS = ("사번", "코드", "번호", "아이디")


def column_name_key(name: str) -> str:
    return "".join(char for char in unify_width(name).casefold() if char.isalnum())


def _name_score(left: str, right: str) -> float:
    a, b = column_name_key(left), column_name_key(right)
    if not a or not b:
        # 기호뿐인 이름은 원래 글자가 같을 때만 짝지음
        return float(left == right)
    score = similarity(a, b)
    # 일자와 거래일자처럼 한쪽이 다른 쪽을 포함하는 이름
    if min(len(a), len(b)) >= 2 and (a in b or b in a):
        return max(score, MIN_COLUMN_SIMILARITY)
    return score


def suggest_column_pairs(left: Table, right: Table) -> tuple[ColumnPair, ...]:
    """이름이 가장 비슷한 열부터 하나씩 짝지음. 비슷한 열이 없으면 제안하지 않음."""
    scored = sorted(
        (-_name_score(a, b), i, j)
        for i, a in enumerate(left.columns)
        for j, b in enumerate(right.columns)
    )
    matched: dict[int, int] = {}
    for negative_score, i, j in scored:
        if -negative_score < MIN_COLUMN_SIMILARITY:
            break
        if i not in matched and j not in matched.values():
            matched[i] = j
    pairs = []
    for i, j in sorted(matched.items()):
        values = [row.values[i] for row in left.rows] + [row.values[j] for row in right.rows]
        kind = suggest_kind(left.columns[i], values)
        pairs.append(ColumnPair(left.columns[i], right.columns[j], kind))
    return tuple(pairs)


def _is_date(value: CellValue, *, allow_serial: bool) -> bool:
    if isinstance(value, dt.date):
        return True
    if isinstance(value, Decimal):
        return allow_serial and parse_date(str(value)) is not None
    if not isinstance(value, str) or (value.strip().isdigit() and not allow_serial):
        return False
    return parse_date(value) is not None


def _is_amount(value: CellValue) -> bool:
    return isinstance(value, Decimal) or (
        isinstance(value, str) and parse_amount(unify_width(value)) is not None
    )


def _has_leading_zero(value: CellValue) -> bool:
    return isinstance(value, str) and len(value) > 1 and value[0] == "0" and value.isdigit()


def suggest_kind(name: str, values: Sequence[CellValue]) -> ColumnKind:
    """이름으로 번호와 코드를 먼저 가려내고, 날짜와 금액은 값까지 확인."""
    key = column_name_key(name)
    if any(word in key for word in _ID_WORDS):
        return ColumnKind.ID_NUMBER
    if any(word in key for word in _CODE_WORDS):
        return ColumnKind.CODE
    # 양쪽 파일 값이 이어져 있으므로 앞뒤에서 고르게 뽑음
    filled = [value for value in values if not is_blank(value)]
    step = max(1, len(filled) // _SAMPLE_SIZE)
    sample = filled[::step]
    if not sample:
        return ColumnKind.TEXT
    # 숫자만으로는 일련번호와 금액을 가를 수 없어 이름에 날짜 표현이 있을 때만 일련번호로 봄
    named_date = "날짜" in key or key.endswith(("일", "일자", "일시"))
    needed = len(sample) * _MIN_VALID_RATIO
    if sum(_is_date(value, allow_serial=named_date) for value in sample) >= needed:
        return ColumnKind.DATE
    if sum(_is_amount(value) for value in sample) >= needed:
        # 앞자리 0이 하나라도 있으면 금액이 아니라 코드
        has_zero = any(_has_leading_zero(value) for value in filled)
        return ColumnKind.CODE if has_zero else ColumnKind.AMOUNT
    return ColumnKind.TEXT
