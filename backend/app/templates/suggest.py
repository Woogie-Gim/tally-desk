"""템플릿과 열 이름으로 비교 설정의 초깃값을 채움. 사용자가 모두 바꿀 수 있음."""

from collections.abc import Collection, Sequence

from app.compare.columns import column_name_key, suggest_column_pairs, suggest_kind
from app.compare.models import (
    AmountSource,
    ColumnPair,
    CompareMode,
    SingleAmount,
    SplitAmount,
)
from app.compare.settings import CompareSettings
from app.normalize import ColumnKind
from app.table import Table
from app.templates import AmountNames, Template, default_names

# 금액처럼 보이지만 거래 금액이 아닌 열
_NOT_AMOUNT = ("잔액", "잔고")


def suggest_settings(
    left: Table, right: Table, mode: CompareMode, template: Template | None = None
) -> CompareSettings:
    tolerances = (
        {
            "amount_tolerance": template.amount_tolerance,
            "day_tolerance": template.day_tolerance,
            "change_rate": template.change_rate,
        }
        if template
        else {}
    )
    if mode is CompareMode.AMOUNTS:
        partner = [_find_role(table, "partner", template) for table in (left, right)]
        if None in partner:
            partner = [None, None]
        return CompareSettings(
            mode,
            left_amount=_find_amount(left, template),
            right_amount=_find_amount(right, template),
            left_date=_find_role(left, "date", template),
            right_date=_find_role(right, "date", template),
            left_partner=partner[0],
            right_partner=partner[1],
            **tolerances,
        )

    pairs = suggest_column_pairs(left, right)
    key = _find_key(left, right, pairs, template)
    keys = (key,) if key else ()
    if mode is CompareMode.SUMS:
        used = {(0, key.left), (1, key.right)} if key else set()
        return CompareSettings(
            mode,
            key_pairs=keys,
            left_amount=_find_amount(left, template, {name for side, name in used if side == 0}),
            right_amount=_find_amount(right, template, {name for side, name in used if side == 1}),
            **tolerances,
        )
    values = _find_values(left, right, pairs, key, template) if mode is CompareMode.CHANGES else ()
    return CompareSettings(mode, key_pairs=keys, value_pairs=values, **tolerances)


def _kind_of(table: Table, name: str) -> ColumnKind:
    index = table.columns.index(name)
    return suggest_kind(name, [row.values[index] for row in table.rows])


def _find_column(
    table: Table,
    names: Sequence[str],
    kind: ColumnKind | None = None,
    exclude: Collection[str] = (),
) -> str | None:
    """이름이 같은 열을 먼저, 없으면 이름을 포함하는 열을 찾음.

    포함만 하는 이름은 입금일이 입금 금액으로 잡힐 수 있어 kind가 있으면 값도 확인.
    """
    columns = {name: column_name_key(name) for name in table.columns if name not in exclude}
    wanted = [column_name_key(name) for name in names]
    for target in wanted:
        for name, key in columns.items():
            if key == target:
                return name
    for target in wanted:
        for name, key in columns.items():
            if target in key and (kind is None or _kind_of(table, name) is kind):
                return name
    return None


def _find_role(table: Table, role: str, template: Template | None) -> str | None:
    names = (*(getattr(template, role) if template else ()), *getattr(default_names(), role))
    if role != "date":
        return _find_column(table, names)
    found = _find_column(table, names, ColumnKind.DATE)
    if found:
        return found
    return next((name for name in table.columns if _kind_of(table, name) is ColumnKind.DATE), None)


def _find_amount(
    table: Table, template: Template | None, exclude: Collection[str] = ()
) -> AmountSource | None:
    default = default_names().amount
    own = template.amount if template else AmountNames()
    # 템플릿이 금액 한 열만 정했으면 입출금 두 열은 찾지 않음
    if own.deposit or not own.single:
        deposit = _find_column(table, own.deposit or default.deposit, ColumnKind.AMOUNT, exclude)
        withdrawal = _find_column(
            table, own.withdrawal or default.withdrawal, ColumnKind.AMOUNT, exclude
        )
        if deposit and withdrawal and deposit != withdrawal:
            return SplitAmount(deposit, withdrawal)
    found = _find_column(table, (*own.single, *default.single), ColumnKind.AMOUNT, exclude)
    if found is None:
        found = next(
            (
                name
                for name in table.columns
                if name not in exclude
                and not any(word in name for word in _NOT_AMOUNT)
                and _kind_of(table, name) is ColumnKind.AMOUNT
            ),
            None,
        )
    return SingleAmount(found) if found else None


def _find_key(
    left: Table, right: Table, pairs: Sequence[ColumnPair], template: Template | None
) -> ColumnPair | None:
    for rule in template.keys if template else ():
        left_name = _find_column(left, rule.names)
        right_name = _find_column(right, rule.names)
        if left_name and right_name:
            return ColumnPair(left_name, right_name, rule.kind)
    for kind in (ColumnKind.CODE, ColumnKind.ID_NUMBER, ColumnKind.TEXT):
        for pair in pairs:
            if pair.kind is kind:
                return pair
    return None


def _find_values(
    left: Table,
    right: Table,
    pairs: Sequence[ColumnPair],
    key: ColumnPair | None,
    template: Template | None,
) -> tuple[ColumnPair, ...]:
    """템플릿이 정한 짝을 먼저 넣고, 기준 열을 뺀 나머지 비슷한 열도 모두 비교 대상으로 추천."""
    chosen: list[ColumnPair] = []
    used_left = {key.left} if key else set()
    used_right = {key.right} if key else set()

    def add(pair: ColumnPair) -> None:
        if pair.left not in used_left and pair.right not in used_right:
            used_left.add(pair.left)
            used_right.add(pair.right)
            chosen.append(pair)

    for rule in template.values if template else ():
        left_name = _find_column(left, rule.left, rule.kind, used_left)
        right_name = _find_column(right, rule.right, rule.kind, used_right)
        if left_name and right_name:
            add(ColumnPair(left_name, right_name, rule.kind))
    for pair in pairs:
        add(pair)
    return tuple(chosen)
