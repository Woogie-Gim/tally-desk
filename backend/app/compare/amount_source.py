"""금액 열 하나 또는 입금과 출금 열 두 개를 부호 있는 금액으로 바꿈."""

from decimal import Decimal

from app.compare.keys import check_columns, normalize_column
from app.compare.models import AmountPair, CompareConfigError, IssueCode, SplitAmount
from app.normalize import ColumnKind, NormalizeRules, NormalValue
from app.table import Table


def read_amounts(
    left: Table, right: Table, pair: AmountPair, rules: NormalizeRules
) -> tuple[list[Decimal | IssueCode], list[Decimal | IssueCode]]:
    """행마다 금액을 반환하고, 금액을 정할 수 없으면 그 원인을 대신 넣음."""
    results = []
    for table, source in ((left, pair.left), (right, pair.right)):
        if len(set(source.columns)) != len(source.columns):
            raise CompareConfigError(
                "입금과 출금에 같은 열을 골랐습니다.",
                "입금 열과 출금 열을 서로 다르게 골라 주세요.",
            )
        check_columns(table, source.columns)
        columns = [
            normalize_column(table, name, ColumnKind.AMOUNT, rules) for name in source.columns
        ]
        if isinstance(source, SplitAmount):
            results.append([_net_amount(*values) for values in zip(*columns, strict=True)])
        else:
            results.append([_single_amount(value) for value in columns[0]])
    return results[0], results[1]


def _single_amount(value: NormalValue) -> Decimal | IssueCode:
    if value is None:
        return IssueCode.BLANK_KEY
    return value if isinstance(value, Decimal) else IssueCode.INVALID_VALUE


def _net_amount(deposit: NormalValue, withdrawal: NormalValue) -> Decimal | IssueCode:
    # 통장은 쓰지 않는 쪽을 빈칸이나 0으로 두므로 둘을 같게 봄
    plus = Decimal(0) if deposit is None else deposit
    minus = Decimal(0) if withdrawal is None else withdrawal
    if not isinstance(plus, Decimal) or not isinstance(minus, Decimal):
        return IssueCode.INVALID_VALUE
    if plus and minus:
        return IssueCode.BOTH_AMOUNTS
    if not plus and not minus:
        return IssueCode.NO_AMOUNT
    return plus - minus
