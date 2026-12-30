"""비교 설정과 결과 자료형. 네 방식이 같은 결과 모양을 써서 화면과 저장이 방식별로 갈라지지 않음."""

from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum

from app.errors import UserError
from app.normalize import ColumnKind
from app.table import CellValue


class CompareConfigError(UserError):
    """열 선택이나 허용 범위가 잘못됨."""

    def __init__(self, message: str, solution: str) -> None:
        super().__init__("invalid_settings", message, solution)


class CompareLimitError(UserError):
    """설정은 맞지만 계산량이 너무 많음."""

    def __init__(self, message: str, solution: str) -> None:
        super().__init__("too_many_candidates", message, solution)


class CompareMode(StrEnum):
    CHANGES = "changes"
    ROSTER = "roster"
    AMOUNTS = "amounts"
    SUMS = "sums"


class Category(StrEnum):
    MATCH = "match"
    CHANGED = "changed"
    LEFT_ONLY = "left_only"
    RIGHT_ONLY = "right_only"
    REVIEW = "review"


class ReviewReason(StrEnum):
    """확인 필요로 둔 이유."""

    # 금액, 날짜, 거래처명이 같아 구별할 수 없는 행이 여러 건
    SAME_ROWS = "same_rows"
    # 날짜가 가까운 후보와 거래처명이 비슷한 후보가 다름
    DATE_NAME_CONFLICT = "date_name_conflict"
    # 날짜와 거래처명으로 후보 하나를 고를 수 없음
    NO_CLEAR_WINNER = "no_clear_winner"
    # 금액을 알 수 없는 행이 있어 합계를 믿을 수 없음
    INCOMPLETE_SUM = "incomplete_sum"


class IssueCode(StrEnum):
    # 기준 값이 비어 있음
    BLANK_KEY = "blank_key"
    # 같은 기준 값이 한쪽에 여러 번 나옴
    DUPLICATE_KEY = "duplicate_key"
    # 금액이나 날짜로 해석할 수 없음. 합산할 금액이 빈칸인 경우도 포함
    INVALID_VALUE = "invalid_value"
    # 입금과 출금이 모두 0이 아님
    BOTH_AMOUNTS = "both_amounts"
    # 입금과 출금이 모두 비었거나 0
    NO_AMOUNT = "no_amount"


@dataclass(frozen=True, slots=True)
class ColumnPair:
    left: str
    right: str
    kind: ColumnKind = ColumnKind.TEXT


@dataclass(frozen=True, slots=True)
class SingleAmount:
    column: str

    @property
    def columns(self) -> tuple[str, ...]:
        return (self.column,)


@dataclass(frozen=True, slots=True)
class SplitAmount:
    """입금과 출금(장부는 차변과 대변)이 다른 열. 입금에서 출금을 뺀 값으로 계산."""

    deposit: str
    withdrawal: str

    @property
    def columns(self) -> tuple[str, ...]:
        return (self.deposit, self.withdrawal)


type AmountSource = SingleAmount | SplitAmount


@dataclass(frozen=True, slots=True)
class AmountPair:
    left: AmountSource
    right: AmountSource


@dataclass(frozen=True, slots=True)
class CellChange:
    column: ColumnPair
    # 표기 통일 전 원본 값
    before: CellValue
    after: CellValue
    # 금액 열이고 양쪽 모두 숫자일 때만 오른쪽에서 왼쪽을 뺀 값
    amount_diff: Decimal | None = None


@dataclass(frozen=True, slots=True)
class ResultItem:
    """결과 한 건. 행은 Table.rows의 위치(0부터)로 가리킴."""

    category: Category
    left_rows: tuple[int, ...] = ()
    right_rows: tuple[int, ...] = ()
    changes: tuple[CellChange, ...] = ()
    left_amount: Decimal | None = None
    right_amount: Decimal | None = None
    # 오른쪽 날짜에서 왼쪽 날짜를 뺀 일수
    day_diff: int | None = None
    # 금액과 날짜로 맞췄지만 거래처명이 많이 다름
    partner_mismatch: bool = False
    review_reason: ReviewReason | None = None

    @property
    def amount_diff(self) -> Decimal | None:
        if self.left_amount is None or self.right_amount is None:
            return None
        return self.right_amount - self.left_amount


@dataclass(frozen=True, slots=True)
class DataIssue:
    code: IssueCode
    # 문제가 있는 열
    columns: tuple[ColumnPair | AmountPair, ...]
    left_rows: tuple[int, ...] = ()
    right_rows: tuple[int, ...] = ()


@dataclass(frozen=True, slots=True)
class CompareResult:
    mode: CompareMode
    items: tuple[ResultItem, ...] = field(repr=False)
    issues: tuple[DataIssue, ...] = field(repr=False)


def row_order(entry: ResultItem | DataIssue) -> tuple[bool, tuple[int, ...], tuple[int, ...]]:
    """왼쪽 파일 순서대로, 오른쪽에만 있는 것은 뒤에 두는 정렬 기준."""
    return (not entry.left_rows, entry.left_rows, entry.right_rows)
