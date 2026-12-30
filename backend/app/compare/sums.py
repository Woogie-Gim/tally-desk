"""합산 대조. 기준 열로 묶은 합계를 비교하고 묶인 원본 행을 남김."""

from collections.abc import Sequence
from decimal import Decimal

import pandas as pd

from app.compare.keys import Key, check_columns, group_by_key, normalize_column
from app.compare.models import (
    Category,
    ColumnPair,
    CompareConfigError,
    CompareMode,
    CompareResult,
    DataIssue,
    IssueCode,
    ResultItem,
    row_order,
)
from app.normalize import DEFAULT_RULES, ColumnKind, NormalizeRules, NormalValue
from app.table import Table


def compare_sums(
    left: Table,
    right: Table,
    key_pairs: Sequence[ColumnPair],
    amount_pair: ColumnPair,
    rules: NormalizeRules = DEFAULT_RULES,
) -> CompareResult:
    """한 키에 여러 행이 있는 것이 정상이므로 중복을 데이터 문제로 보지 않음."""
    if amount_pair.kind is not ColumnKind.AMOUNT:
        raise CompareConfigError("합산할 열의 종류를 금액으로 선택해 주세요.")
    check_columns(left, right, [amount_pair])
    groups = group_by_key(left, right, key_pairs, rules)
    issues = groups.issues

    keys = groups.all_keys()
    key_ids = {key: index for index, key in enumerate(keys)}
    # 더하지 못한 행이 있어 합계를 믿을 수 없는 묶음
    incomplete: set[int] = set()
    frames = []
    for table, side, rows_by_key in (
        (left, "left", groups.left),
        (right, "right", groups.right),
    ):
        amounts = normalize_column(table, getattr(amount_pair, side), ColumnKind.AMOUNT, rules)
        valid = _valid_rows(rows_by_key, key_ids, amounts)
        frames.append(_sum_by_key(valid, side))
        added = {row for _, row, _ in valid}
        for key, rows in rows_by_key.items():
            for row in rows:
                if row not in added:
                    incomplete.add(key_ids[key])
                    issues.append(
                        DataIssue(
                            IssueCode.INVALID_VALUE, (amount_pair,), **{f"{side}_rows": (row,)}
                        )
                    )

    items = [
        _to_item(key_id in incomplete, *values)
        for key_id, *values in frames[0].join(frames[1], how="outer").itertuples()
    ]
    return CompareResult(
        CompareMode.SUMS,
        tuple(sorted(items, key=row_order)),
        tuple(sorted(issues, key=row_order)),
    )


def _valid_rows(
    rows_by_key: dict[Key, list[int]], key_ids: dict[Key, int], amounts: list[NormalValue]
) -> list[tuple[int, int, Decimal]]:
    return [
        (key_ids[key], row, amount)
        for key, rows in rows_by_key.items()
        for row in rows
        if isinstance(amount := amounts[row], Decimal)
    ]


def _sum_by_key(rows: list[tuple[int, int, Decimal]], side: str) -> pd.DataFrame:
    # object로 두어야 Decimal이 float로 바뀌지 않음
    frame = pd.DataFrame(rows, columns=["key", "row", "amount"], dtype=object)
    grouped = frame.groupby("key")
    return pd.DataFrame(
        {f"{side}_rows": grouped["row"].agg(tuple), f"{side}_amount": grouped["amount"].sum()},
        dtype=object,
    )


def _to_item(
    incomplete: bool, left_rows: object, left_sum: object, right_rows: object, right_sum: object
) -> ResultItem:
    # 외부 조인에서 짝이 없는 쪽은 결측값으로 옴
    left = left_rows if isinstance(left_rows, tuple) else ()
    right = right_rows if isinstance(right_rows, tuple) else ()
    if incomplete:
        return ResultItem(Category.REVIEW, left, right)
    if not right:
        return ResultItem(Category.LEFT_ONLY, left, left_amount=left_sum)
    if not left:
        return ResultItem(Category.RIGHT_ONLY, right_rows=right, right_amount=right_sum)
    category = Category.MATCH if left_sum == right_sum else Category.CHANGED
    return ResultItem(category, left, right, left_amount=left_sum, right_amount=right_sum)
