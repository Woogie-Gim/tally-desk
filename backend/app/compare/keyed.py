"""기준 열로 행을 1대1로 맞추는 변경 비교와 명단 대조."""

from collections.abc import Sequence
from decimal import Decimal

from app.compare.keys import check_columns, group_by_key, normalize_column, split_duplicates
from app.compare.models import (
    Category,
    CellChange,
    ColumnPair,
    CompareMode,
    CompareResult,
    ResultItem,
    row_order,
)
from app.normalize import DEFAULT_RULES, ColumnKind, NormalizeRules
from app.table import Table


def compare_changes(
    left: Table,
    right: Table,
    key_pairs: Sequence[ColumnPair],
    value_pairs: Sequence[ColumnPair],
    rules: NormalizeRules = DEFAULT_RULES,
) -> CompareResult:
    """왼쪽을 이전, 오른쪽을 새 자료로 보고 추가, 삭제, 수정된 셀을 찾음."""
    return _compare(CompareMode.CHANGES, left, right, key_pairs, value_pairs, rules)


def compare_roster(
    left: Table,
    right: Table,
    key_pairs: Sequence[ColumnPair],
    rules: NormalizeRules = DEFAULT_RULES,
) -> CompareResult:
    """기준 값이 양쪽에 있는지만 봄."""
    return _compare(CompareMode.ROSTER, left, right, key_pairs, (), rules)


def _compare(
    mode: CompareMode,
    left: Table,
    right: Table,
    key_pairs: Sequence[ColumnPair],
    value_pairs: Sequence[ColumnPair],
    rules: NormalizeRules,
) -> CompareResult:
    check_columns(left, right, value_pairs)
    groups = group_by_key(left, right, key_pairs, rules)
    split_duplicates(groups, key_pairs)
    values = [
        (
            pair,
            normalize_column(left, pair.left, pair.kind, rules),
            normalize_column(right, pair.right, pair.kind, rules),
            left.columns.index(pair.left),
            right.columns.index(pair.right),
        )
        for pair in value_pairs
    ]

    items = []
    for key in groups.all_keys():
        left_rows = tuple(groups.left.get(key, ()))
        right_rows = tuple(groups.right.get(key, ()))
        changes: tuple[CellChange, ...] = ()
        if not right_rows:
            category = Category.LEFT_ONLY
        elif not left_rows:
            category = Category.RIGHT_ONLY
        else:
            i, j = left_rows[0], right_rows[0]
            changes = tuple(
                CellChange(
                    pair,
                    left.rows[i].values[left_index],
                    right.rows[j].values[right_index],
                    _amount_diff(pair, before[i], after[j]),
                )
                for pair, before, after, left_index, right_index in values
                if before[i] != after[j]
            )
            category = Category.CHANGED if changes else Category.MATCH
        items.append(ResultItem(category, left_rows, right_rows, changes))
    return CompareResult(
        mode, tuple(sorted(items, key=row_order)), tuple(sorted(groups.issues, key=row_order))
    )


def _amount_diff(pair: ColumnPair, before: object, after: object) -> Decimal | None:
    if (
        pair.kind is ColumnKind.AMOUNT
        and isinstance(before, Decimal)
        and isinstance(after, Decimal)
    ):
        return after - before
    return None
