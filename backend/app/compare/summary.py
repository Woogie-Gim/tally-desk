"""요약 카드에 쓰는 건수."""

from collections import Counter
from dataclasses import dataclass

from app.compare.models import Category, CompareResult
from app.table import Table


@dataclass(frozen=True, slots=True)
class Summary:
    # 결과 항목 기준. 맞춘 한 쌍, 한쪽에만 있는 한 행, 묶음 하나가 각각 1건
    counts: dict[Category, int]
    # 데이터 문제로 분리한 행 수. 전체 건수에 넣지 않음
    issue_rows: int
    left_rows: int
    right_rows: int
    partner_mismatches: int

    @property
    def total(self) -> int:
        return sum(self.counts.values())


def summarize(result: CompareResult, left: Table, right: Table) -> Summary:
    counts = Counter(item.category for item in result.items)
    return Summary(
        counts={category: counts[category] for category in Category},
        issue_rows=sum(len(issue.left_rows) + len(issue.right_rows) for issue in result.issues),
        left_rows=len(left.rows),
        right_rows=len(right.rows),
        partner_mismatches=sum(item.partner_mismatch for item in result.items),
    )
