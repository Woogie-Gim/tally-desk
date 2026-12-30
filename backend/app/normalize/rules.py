from dataclasses import dataclass
from enum import StrEnum


class ColumnKind(StrEnum):
    """열 종류. 종류에 맞는 규칙만 적용해 코드의 0이나 하이픈이 사라지지 않게 함."""

    TEXT = "text"
    CODE = "code"
    AMOUNT = "amount"
    DATE = "date"
    # 사업자번호, 전화번호, 계좌번호
    ID_NUMBER = "id_number"


@dataclass(frozen=True, slots=True)
class NormalizeRules:
    whitespace: bool = True
    width: bool = True
    amount: bool = True
    date: bool = True
    id_hyphen: bool = True
    company: bool = True


DEFAULT_RULES = NormalizeRules()
