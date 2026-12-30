"""비교 설정과 결과 자료형. 네 방식이 같은 결과 모양을 써서 화면과 저장이 방식별로 갈라지지 않음."""

from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum

from app.normalize import ColumnKind
from app.table import CellValue


class CompareConfigError(ValueError):
    """열 선택이나 허용 범위가 잘못됨. 메시지는 사용자에게 보여줄 수 있음."""


class CompareLimitError(ValueError):
    """설정은 맞지만 계산량이 너무 많음. 메시지는 사용자에게 보여줄 수 있음."""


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


class IssueCode(StrEnum):
    # 기준 값이 비어 있음
    BLANK_KEY = "blank_key"
    # 같은 기준 값이 한쪽에 여러 번 나옴
    DUPLICATE_KEY = "duplicate_key"
    # 금액이나 날짜로 해석할 수 없음. 합산할 금액이 빈칸인 경우도 포함
    INVALID_VALUE = "invalid_value"


@dataclass(frozen=True, slots=True)
class ColumnPair:
    left: str
    right: str
    kind: ColumnKind = ColumnKind.TEXT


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

    @property
    def amount_diff(self) -> Decimal | None:
        if self.left_amount is None or self.right_amount is None:
            return None
        return self.right_amount - self.left_amount


@dataclass(frozen=True, slots=True)
class DataIssue:
    code: IssueCode
    # 문제가 있는 열
    columns: tuple[ColumnPair, ...]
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
