"""금액 대조. 금액과 날짜가 허용 범위 안인 행을 1대1로 맞추고 애매하면 확정하지 않음."""

import datetime as dt
from bisect import bisect_left, bisect_right
from collections import deque
from dataclasses import dataclass, field
from decimal import Decimal
from typing import NamedTuple

from app.compare.amount_source import read_amounts
from app.compare.keys import check_pairs, normalize_column
from app.compare.models import (
    AmountPair,
    Category,
    ColumnPair,
    CompareConfigError,
    CompareLimitError,
    CompareMode,
    CompareResult,
    DataIssue,
    IssueCode,
    ResultItem,
    ReviewReason,
    row_order,
)
from app.compare.similarity import partner_name_key, similarity
from app.normalize import DEFAULT_RULES, ColumnKind, NormalizeRules
from app.table import Table, cell_to_text

# 이름으로 고르려면 이 정도는 닮아야 하고, 다른 후보보다 이만큼 더 닮아야 함
MIN_NAME_SIMILARITY = 0.5
MIN_NAME_MARGIN = 0.1
# 이보다 낮은 유사도는 정확한 값이 달라도 후보 선택 결과가 같음
_NAME_CUTOFF = MIN_NAME_SIMILARITY - MIN_NAME_MARGIN
# 후보 쌍이 이보다 많으면 메모리와 시간이 과도해지므로 중단
MAX_CANDIDATES = 1_000_000


class _Candidate(NamedTuple):
    node: "_Node"
    day_gap: int
    similarity: float


@dataclass(slots=True, eq=False)
class _Node:
    """금액, 날짜, 거래처명이 모두 같아 서로 구별할 수 없는 행 묶음."""

    amount: Decimal
    date: dt.date
    name: str
    rows: list[int] = field(default_factory=list)
    confirmed: bool = False
    # 날짜 차이가 작은 순, 같으면 이름이 닮은 순
    candidates: list[_Candidate] = field(default_factory=list)
    # 이름이 닮은 순
    by_name: list[_Candidate] = field(default_factory=list)
    # 확정된 후보를 건너뛰며 앞으로만 움직이는 위치(최선, 차선, 이름 최선)
    first: int = 0
    second: int = 1
    first_name: int = 0


def compare_amounts(
    left: Table,
    right: Table,
    amount_pair: AmountPair,
    date_pair: ColumnPair,
    partner_pair: ColumnPair | None = None,
    rules: NormalizeRules = DEFAULT_RULES,
    *,
    amount_tolerance: Decimal = Decimal(0),
    day_tolerance: int = 0,
) -> CompareResult:
    """허용 오차와 허용 일수는 경계값을 포함."""
    if date_pair.kind is not ColumnKind.DATE:
        raise CompareConfigError("날짜 열의 종류가 날짜가 아닙니다.", "날짜 열을 다시 골라 주세요.")
    if not amount_tolerance.is_finite() or amount_tolerance < 0 or day_tolerance < 0:
        raise CompareConfigError(
            "허용 오차나 허용 일수가 음수입니다.", "0 이상의 숫자를 입력해 주세요."
        )
    check_pairs(left, right, [date_pair, *([partner_pair] if partner_pair else [])])
    left_amounts, right_amounts = read_amounts(left, right, amount_pair, rules)

    issues: list[DataIssue] = []
    columns = (amount_pair, date_pair, partner_pair)
    left_nodes = _build_nodes(left, "left", left_amounts, columns, rules, issues)
    right_nodes = _build_nodes(right, "right", right_amounts, columns, rules, issues)
    _link_candidates(left_nodes, right_nodes, amount_tolerance, day_tolerance)

    items = _confirm_matches(left_nodes)
    items += _classify_rest(left_nodes, right_nodes)
    return CompareResult(
        CompareMode.AMOUNTS,
        tuple(sorted(items, key=row_order)),
        tuple(sorted(issues, key=row_order)),
    )


def _build_nodes(
    table: Table,
    side: str,
    amounts: list[Decimal | IssueCode],
    columns: tuple[AmountPair, ColumnPair, ColumnPair | None],
    rules: NormalizeRules,
    issues: list[DataIssue],
) -> list[_Node]:
    amount_pair, date_pair, partner_pair = columns
    dates = normalize_column(table, getattr(date_pair, side), ColumnKind.DATE, rules)
    names = [""] * len(table.rows)
    if partner_pair:
        index = table.columns.index(getattr(partner_pair, side))
        names = [partner_name_key(cell_to_text(row.values[index])) for row in table.rows]

    nodes: dict[tuple, _Node] = {}
    for row, (amount, date, name) in enumerate(zip(amounts, dates, names, strict=True)):
        problems: list[tuple[IssueCode, AmountPair | ColumnPair]] = []
        if isinstance(amount, IssueCode):
            problems.append((amount, amount_pair))
        if not isinstance(date, dt.date):
            code = IssueCode.BLANK_KEY if date is None else IssueCode.INVALID_VALUE
            problems.append((code, date_pair))
        if problems:
            # 원인이 둘이면 빈칸을 우선하고 한 행을 한 번만 기록
            codes = [code for code, _ in problems]
            code = IssueCode.BLANK_KEY if IssueCode.BLANK_KEY in codes else codes[0]
            pairs = tuple(pair for problem, pair in problems if problem is code)
            issues.append(DataIssue(code, pairs, **{f"{side}_rows": (row,)}))
            continue
        node = nodes.setdefault((amount, date, name), _Node(amount, date, name))
        node.rows.append(row)
    return list(nodes.values())


def _link_candidates(
    left_nodes: list[_Node], right_nodes: list[_Node], amount_tolerance: Decimal, days: int
) -> None:
    """날짜로 먼저 나누고 금액순 이분 탐색으로 허용 범위 안의 쌍만 찾음."""
    by_date: dict[dt.date, list[_Node]] = {}
    for node in sorted(right_nodes, key=lambda node: node.amount):
        by_date.setdefault(node.date, []).append(node)
    dates = sorted(by_date)
    amounts = {date: [node.amount for node in nodes] for date, nodes in by_date.items()}

    total = 0
    # 처리 중에만 쓰고 버림. 전역 캐시는 거래처명이 메모리에 남음
    scores: dict[tuple[str, str], float] = {}
    ordinals = [date.toordinal() for date in dates]
    for left in left_nodes:
        day = left.date.toordinal()
        for date in dates[bisect_left(ordinals, day - days) : bisect_right(ordinals, day + days)]:
            start = bisect_left(amounts[date], left.amount - amount_tolerance)
            end = bisect_right(amounts[date], left.amount + amount_tolerance)
            total += end - start
            if total > MAX_CANDIDATES:
                raise CompareLimitError(
                    "금액과 날짜가 비슷한 행이 너무 많습니다.",
                    "허용 오차나 허용 일수를 줄여 주세요.",
                )
            for right in by_date[date][start:end]:
                names = (left.name, right.name)
                if names not in scores:
                    scores[names] = similarity(*names, _NAME_CUTOFF) if all(names) else 0.0
                gap = abs(date.toordinal() - day)
                left.candidates.append(_Candidate(right, gap, scores[names]))
                right.candidates.append(_Candidate(left, gap, scores[names]))
    for node in (*left_nodes, *right_nodes):
        node.by_name = sorted(node.candidates, key=lambda c: -c.similarity)
        node.candidates.sort(key=lambda c: (c.day_gap, -c.similarity))


def _clearly_closer_name(a: _Candidate, b: _Candidate) -> bool:
    return a.similarity >= MIN_NAME_SIMILARITY and a.similarity - b.similarity >= MIN_NAME_MARGIN


def _next_open(candidates: list[_Candidate], index: int) -> int:
    while index < len(candidates) and candidates[index].node.confirmed:
        index += 1
    return index


def _clear_winner(node: _Node) -> _Node | None:
    """다른 모든 후보보다 분명히 나은 후보. 구별할 수 없는 행이 있으면 없음.

    승자는 날짜가 가장 가까운 후보 중 이름이 가장 닮은 것뿐이므로 정렬된 앞쪽만 확인.
    """
    node.first = _next_open(node.candidates, node.first)
    if node.first == len(node.candidates):
        return None
    best = node.candidates[node.first]
    if len(best.node.rows) > 1:
        return None
    node.second = _next_open(node.candidates, max(node.second, node.first + 1))
    if node.second < len(node.candidates):
        runner_up = node.candidates[node.second]
        if runner_up.day_gap == best.day_gap and not _clearly_closer_name(best, runner_up):
            return None
        # 날짜는 더 멀지만 이름이 분명히 더 닮은 후보가 있으면 근거가 엇갈림
        node.first_name = _next_open(node.by_name, node.first_name)
        if _clearly_closer_name(node.by_name[node.first_name], best):
            return None
    return best.node


def _names_differ(left: str, right: str) -> bool:
    # 한쪽이 비어 있으면 다르다고 볼 근거가 없음
    return bool(left and right) and similarity(left, right) < MIN_NAME_SIMILARITY


def _confirm_matches(left_nodes: list[_Node]) -> list[ResultItem]:
    """서로가 서로의 분명한 최선일 때만 확정하고, 확정된 행을 빼며 반복."""
    items = []
    queue = deque(left_nodes)
    waiting = set(left_nodes)
    while queue:
        left = queue.popleft()
        waiting.discard(left)
        if left.confirmed or len(left.rows) > 1:
            continue
        right = _clear_winner(left)
        if right is None or _clear_winner(right) is not left:
            continue
        items.append(
            ResultItem(
                Category.MATCH,
                (left.rows[0],),
                (right.rows[0],),
                left_amount=left.amount,
                right_amount=right.amount,
                day_diff=(right.date - left.date).days,
                partner_mismatch=_names_differ(left.name, right.name),
            )
        )
        left.confirmed = right.confirmed = True
        # 확정으로 후보가 줄어든 왼쪽 행을 다시 확인
        affected = [candidate.node for candidate in right.candidates]
        affected += [
            _clear_winner(candidate.node)
            for candidate in left.candidates
            if not candidate.node.confirmed
        ]
        for node in affected:
            if node is not None and not node.confirmed and node not in waiting:
                waiting.add(node)
                queue.append(node)
    return items


def _review_reason(node: _Node) -> ReviewReason:
    if len(node.rows) > 1:
        return ReviewReason.SAME_ROWS
    best = node.candidates[_next_open(node.candidates, node.first)]
    closest_name = node.by_name[_next_open(node.by_name, node.first_name)]
    if closest_name.day_gap > best.day_gap and _clearly_closer_name(closest_name, best):
        return ReviewReason.DATE_NAME_CONFLICT
    return ReviewReason.NO_CLEAR_WINNER


def _classify_rest(left_nodes: list[_Node], right_nodes: list[_Node]) -> list[ResultItem]:
    """후보가 남은 행은 서로 얽힌 것끼리 묶어 확인 필요로, 나머지는 한쪽에만 있음으로 분류."""
    items = []
    lefts = set(left_nodes)
    visited: set[_Node] = set()
    for start in (*left_nodes, *right_nodes):
        if start in visited or start.confirmed:
            continue
        if _next_open(start.candidates, start.first) == len(start.candidates):
            for row in start.rows:
                items.append(
                    ResultItem(Category.LEFT_ONLY, (row,), left_amount=start.amount)
                    if start in lefts
                    else ResultItem(
                        Category.RIGHT_ONLY, right_rows=(row,), right_amount=start.amount
                    )
                )
            continue
        visited.add(start)
        stack = [start]
        left_rows: list[int] = []
        right_rows: list[int] = []
        reasons: set[ReviewReason] = set()
        while stack:
            node = stack.pop()
            reasons.add(_review_reason(node))
            (left_rows if node in lefts else right_rows).extend(node.rows)
            for candidate in node.candidates:
                if not candidate.node.confirmed and candidate.node not in visited:
                    visited.add(candidate.node)
                    stack.append(candidate.node)
        items.append(
            ResultItem(
                Category.REVIEW,
                tuple(sorted(left_rows)),
                tuple(sorted(right_rows)),
                # 이유가 섞이면 정의 순서가 앞선 것을 대표로 씀
                review_reason=next(reason for reason in ReviewReason if reason in reasons),
            )
        )
    return items
