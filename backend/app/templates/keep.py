"""시트나 헤더를 바꿨을 때 사용자가 고친 설정을 최대한 유지."""

from collections.abc import Collection, Sequence
from dataclasses import replace

from app.compare.models import AmountSource, ColumnPair
from app.compare.settings import CompareSettings
from app.table import Table


def keep_settings(
    previous: CompareSettings,
    previous_columns: tuple[Collection[str], Collection[str]],
    suggested: CompareSettings,
    left: Table,
    right: Table,
) -> CompareSettings:
    """이름이 같은 열의 설정은 두고 사라진 열만 추천값으로 채움.

    사용자가 일부러 뺀 열이 되살아나지 않도록, 전에도 있던 열은 새로 넣지 않음.
    """
    old_left, old_right = previous_columns
    keys = _keep_pairs(
        previous.key_pairs, suggested.key_pairs, suggested, left, right, previous_columns
    )
    return replace(
        previous,
        key_pairs=keys or suggested.key_pairs,
        value_pairs=_keep_pairs(
            previous.value_pairs, suggested.value_pairs, suggested, left, right, previous_columns
        ),
        left_amount=_keep_amount(previous.left_amount, suggested.left_amount, left, old_left),
        right_amount=_keep_amount(previous.right_amount, suggested.right_amount, right, old_right),
        left_date=_keep_column(previous.left_date, suggested.left_date, left, old_left),
        right_date=_keep_column(previous.right_date, suggested.right_date, right, old_right),
        left_partner=_keep_column(previous.left_partner, suggested.left_partner, left, old_left),
        right_partner=_keep_column(
            previous.right_partner, suggested.right_partner, right, old_right
        ),
    )


def _keep_column(
    name: str | None, suggestion: str | None, table: Table, old: Collection[str]
) -> str | None:
    if name in table.columns:
        return name
    # 비워 둔 항목은 새로 생긴 열일 때만 채움
    if name is None and suggestion in old:
        return None
    return suggestion


def _keep_amount(
    source: AmountSource | None,
    suggestion: AmountSource | None,
    table: Table,
    old: Collection[str],
) -> AmountSource | None:
    if source is None:
        if suggestion and all(name in old for name in suggestion.columns):
            return None
        return suggestion
    return source if set(source.columns) <= set(table.columns) else suggestion


def _keep_pairs(
    pairs: Sequence[ColumnPair],
    same_role: Sequence[ColumnPair],
    suggested: CompareSettings,
    left: Table,
    right: Table,
    previous_columns: tuple[Collection[str], Collection[str]],
) -> tuple[ColumnPair, ...]:
    old_left, old_right = previous_columns
    kept = [pair for pair in pairs if pair.left in left.columns and pair.right in right.columns]
    used_left = {pair.left for pair in kept}
    used_right = {pair.right for pair in kept}
    fallback = [*same_role, *suggested.key_pairs, *suggested.value_pairs]
    result: list[ColumnPair] = []
    for pair in pairs:
        if pair in kept:
            result.append(pair)
            continue
        left_stays, right_stays = pair.left in left.columns, pair.right in right.columns
        if left_stays or right_stays:
            # 남은 쪽 열은 그대로 두고 사라진 쪽만 다시 찾음
            found = next(
                (
                    item
                    for item in fallback
                    if (item.left == pair.left if left_stays else item.right == pair.right)
                    and (item.right not in used_right if left_stays else item.left not in used_left)
                ),
                None,
            )
            if found:
                found = replace(found, kind=pair.kind)
            else:
                # 대신할 열을 찾지 못하면 사라진 칸만 비워 사용자가 고르게 함
                found = replace(pair, **{"right" if left_stays else "left": ""})
        else:
            found = next(
                (
                    item
                    for item in same_role
                    if item.left not in used_left
                    and item.right not in used_right
                    and (item.left not in old_left or item.right not in old_right)
                ),
                None,
            )
        if found:
            used_left.add(found.left)
            used_right.add(found.right)
            result.append(found)
    return tuple(result)
