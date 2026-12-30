from collections.abc import Sequence
from dataclasses import dataclass, field

from app.compare.models import ColumnPair, CompareConfigError, DataIssue, IssueCode
from app.normalize import ColumnKind, NormalizeRules, NormalValue, normalize_value
from app.table import Table

type Key = tuple[NormalValue, ...]


def check_columns(left: Table, right: Table, pairs: Sequence[ColumnPair]) -> None:
    for pair in pairs:
        if pair.left not in left.columns or pair.right not in right.columns:
            raise CompareConfigError("선택한 열을 파일에서 찾을 수 없습니다.")


def check_key_pairs(pairs: Sequence[ColumnPair]) -> None:
    if not pairs:
        raise CompareConfigError("기준 열을 하나 이상 선택해 주세요.")


def normalize_column(
    table: Table, name: str, kind: ColumnKind, rules: NormalizeRules
) -> list[NormalValue]:
    """한 열의 비교용 값을 행 순서대로 반환."""
    index = table.columns.index(name)
    return [
        # 병합으로 채운 금액까지 세면 합계가 부풀므로 빈칸으로 봄
        None
        if kind is ColumnKind.AMOUNT and index in row.filled
        else normalize_value(row.values[index], kind, rules, date_1904=table.date_1904)
        for row in table.rows
    ]


@dataclass(slots=True)
class KeyGroups:
    left: dict[Key, list[int]] = field(default_factory=dict)
    right: dict[Key, list[int]] = field(default_factory=dict)
    issues: list[DataIssue] = field(default_factory=list)

    def all_keys(self) -> list[Key]:
        return list(self.left | self.right)


def group_by_key(
    left: Table, right: Table, pairs: Sequence[ColumnPair], rules: NormalizeRules
) -> KeyGroups:
    """기준 값이 같은 행을 묶음. 하나라도 비어 있는 행은 데이터 문제로 분리."""
    check_key_pairs(pairs)
    check_columns(left, right, pairs)
    result = KeyGroups()
    for table, side, groups in ((left, "left", result.left), (right, "right", result.right)):
        columns = [normalize_column(table, getattr(pair, side), pair.kind, rules) for pair in pairs]
        for index, key in enumerate(zip(*columns, strict=True)):
            blank = tuple(pair for pair, value in zip(pairs, key, strict=True) if value is None)
            if blank:
                rows = {f"{side}_rows": (index,)}
                result.issues.append(DataIssue(IssueCode.BLANK_KEY, blank, **rows))
            else:
                groups.setdefault(key, []).append(index)
    return result


def split_duplicates(groups: KeyGroups, pairs: Sequence[ColumnPair]) -> None:
    """한쪽이라도 중복된 키는 양쪽 행을 모두 데이터 문제로 옮김."""
    for key in groups.all_keys():
        left_rows = groups.left.get(key, [])
        right_rows = groups.right.get(key, [])
        if len(left_rows) > 1 or len(right_rows) > 1:
            groups.issues.append(
                DataIssue(
                    IssueCode.DUPLICATE_KEY, tuple(pairs), tuple(left_rows), tuple(right_rows)
                )
            )
            groups.left.pop(key, None)
            groups.right.pop(key, None)
