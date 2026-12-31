"""열 짝짓기와 열 종류 제안. 사용자가 바꿀 수 있는 초깃값."""

import datetime as dt
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from heapq import heapify, heappop, heappush
from itertools import takewhile

from app.compare.models import ColumnPair
from app.compare.similarity import similarity
from app.normalize import ColumnKind, parse_amount, parse_date, unify_width
from app.table import CellValue, Table, is_blank

MIN_COLUMN_SIMILARITY = 0.7
# 유사도에 쓰는 이름의 앞부분 길이. 공백과 기호를 뺀 글자 수
MAX_COMPARED_LENGTH = 30
# 유사도를 구하는 횟수. 비슷한 이름이 수백 개여도 오래 걸리지 않게 하고 남은 열은 제안하지 않음
MAX_COMPARISONS = 1000
_SAMPLE_SIZE = 200
_KEY_END_LENGTH = 200
# 글자와 숫자가 아닌 것. str.isalnum과 기준이 같음
_NOT_LETTER = re.compile(r"[\W_]+")
# 미정 같은 값이 조금 섞여도 날짜나 금액 열로 봄
_MIN_VALID_RATIO = 0.8

_ID_WORDS = ("사업자", "전화", "휴대폰", "핸드폰", "연락처", "계좌")
_CODE_WORDS = ("사번", "코드", "번호", "아이디")


def column_name_key(name: str) -> str:
    """이름을 견줄 때만 쓰는 글자. 화면과 결과에는 원래 이름을 씀."""
    # 문장을 통째로 넣은 수만 자 이름은 앞뒤만 봄
    if len(name) > 2 * _KEY_END_LENGTH:
        name = name[:_KEY_END_LENGTH] + name[-_KEY_END_LENGTH:]
    return _NOT_LETTER.sub("", unify_width(name).casefold())


@dataclass(frozen=True, slots=True)
class _Start:
    """이름의 앞부분과, 같은 글자를 몇 번째인지로 구별한 글자 모음."""

    text: str
    letters: frozenset[tuple[str, int]]

    @classmethod
    def of(cls, key: str) -> "_Start":
        text = key[:MAX_COMPARED_LENGTH]
        seen: Counter[str] = Counter()
        letters = []
        for char in text:
            letters.append((char, seen[char]))
            seen[char] += 1
        return cls(text, frozenset(letters))


def _similarity_bound(a: _Start, b: _Start) -> float:
    """겹치는 글자 수로 빠르게 구한 상한. 실제 점수는 이 값을 넘지 못함."""
    bound = 2 * len(a.letters & b.letters) / (len(a.text) + len(b.text))
    return max(bound, MIN_COLUMN_SIMILARITY) if _contains(a.text, b.text) else bound


def _contains(a: str, b: str) -> bool:
    """일자와 거래일자처럼 한쪽이 다른 쪽을 포함하는 이름인지 여부."""
    return min(len(a), len(b)) >= 2 and (a in b or b in a)


def _name_score(a: str, b: str) -> float:
    score = similarity(a, b)
    return max(score, MIN_COLUMN_SIMILARITY) if _contains(a, b) else score


def _common_ending(a: str, b: str) -> int:
    """앞부분만으로 가를 수 없는 긴 이름의 순서를 정하는 끝부분의 같은 글자 수."""
    if max(len(a), len(b)) <= MAX_COMPARED_LENGTH:
        return 0
    ends = zip(a[: -MAX_COMPARED_LENGTH - 1 : -1], b[: -MAX_COMPARED_LENGTH - 1 : -1], strict=False)
    return sum(1 for _ in takewhile(lambda pair: pair[0] == pair[1], ends))


def _match_names(left: Sequence[str], right: Sequence[str]) -> dict[int, int]:
    """왼쪽 열 위치마다 짝지을 오른쪽 열 위치."""
    matched: dict[int, int] = {}
    free_left, free_right = dict(enumerate(left)), dict(enumerate(right))

    def match(i: int, j: int) -> None:
        matched[i] = j
        del free_left[i], free_right[j]

    def match_same() -> None:
        places: dict[str, list[int]] = {}
        for j, name in free_right.items():
            places.setdefault(name, []).append(j)
        for i, name in list(free_left.items()):
            if name and places.get(name):
                match(i, places[name].pop(0))

    # 같은 이름은 유사도를 구하지 않음. 원래 글자가 같은 열이 띄어쓰기만 다른 열보다 먼저
    match_same()
    free_left = {i: column_name_key(name) for i, name in free_left.items()}
    free_right = {j: column_name_key(name) for j, name in free_right.items()}
    match_same()

    # 상한이 높은 쌍부터 실제 점수를 구해, 이미 짝지은 열과 가망 없는 쌍은 계산하지 않음.
    # 값이 같으면 아직 구하지 않은 쌍(0)을 먼저 꺼내 모두 계산한 것과 순서가 같음
    left_starts = {i: _Start.of(key) for i, key in free_left.items() if key}
    right_starts = {j: _Start.of(key) for j, key in free_right.items() if key}
    heap = [
        (-bound, 0, 0, i, j)
        for i, a in left_starts.items()
        for j, b in right_starts.items()
        if (bound := _similarity_bound(a, b)) >= MIN_COLUMN_SIMILARITY
    ]
    heapify(heap)
    compared = 0
    while heap:
        _, scored, _, i, j = heappop(heap)
        if i not in free_left or j not in free_right:
            continue
        if scored:
            match(i, j)
            continue
        a, b = left_starts[i].text, right_starts[j].text
        # 앞부분이 같으면 계산할 것이 없어 횟수에 넣지 않음
        if a == b or compared < MAX_COMPARISONS:
            compared += a != b
            score = _name_score(a, b)
            if score >= MIN_COLUMN_SIMILARITY:
                ending = _common_ending(free_left[i], free_right[j])
                heappush(heap, (-score, 1, -ending, i, j))
    return matched


def suggest_column_pairs(left: Table, right: Table) -> tuple[ColumnPair, ...]:
    """이름이 가장 비슷한 열부터 하나씩 짝지음. 비슷한 열이 없으면 제안하지 않음."""
    pairs = []
    for i, j in sorted(_match_names(left.columns, right.columns).items()):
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
