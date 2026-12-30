"""확인 필요, 데이터 문제, 인상률 계산 불가의 이유를 쉬운 문장으로 바꿈."""

from app.compare.models import DataIssue, IssueCode, ResultItem, ReviewReason
from app.compare.rate import RateProblem
from app.report.names import side_columns

_REVIEW_REASONS = {
    ReviewReason.SAME_ROWS: (
        "금액과 날짜가 같은 행이 여러 건이라 어느 것끼리 짝인지 정할 수 없습니다."
    ),
    ReviewReason.DATE_NAME_CONFLICT: (
        "날짜가 가장 가까운 후보와 거래처명이 가장 비슷한 후보가 서로 달라 "
        "하나로 정하지 않았습니다."
    ),
    ReviewReason.NO_CLEAR_WINNER: (
        "금액과 날짜가 맞는 후보가 여러 건이라 하나를 고를 수 없습니다."
    ),
    ReviewReason.INCOMPLETE_SUM: "금액을 알 수 없는 행이 섞여 있어 합계를 확정할 수 없습니다.",
}
_ISSUE_REASONS = {
    IssueCode.BLANK_KEY: "{} 값이 비어 있어 짝을 찾을 수 없습니다.",
    IssueCode.DUPLICATE_KEY: (
        "{} 값이 같은 행이 여러 번 나와 어느 행끼리 비교할지 정할 수 없습니다."
    ),
    IssueCode.INVALID_VALUE: "{} 값이 비었거나 금액, 날짜로 읽을 수 없습니다.",
    IssueCode.BOTH_AMOUNTS: ("{}에 모두 금액이 있어 들어온 돈인지 나간 돈인지 알 수 없습니다."),
    IssueCode.NO_AMOUNT: "{}에 적힌 금액이 없거나 0입니다.",
}
RATE_PROBLEMS = {
    RateProblem.PREVIOUS_ZERO: "이전 값이 0입니다",
    RateProblem.PREVIOUS_BLANK: "이전 값이 비어 있습니다",
    RateProblem.NEW_BLANK: "새 값이 비어 있습니다",
    RateProblem.NOT_NUMBER: "숫자가 아닌 값이 있습니다",
}


def reason_of(entry: ResultItem | DataIssue) -> str | None:
    if isinstance(entry, ResultItem):
        return _REVIEW_REASONS[entry.review_reason] if entry.review_reason else None
    side = "left" if entry.left_rows else "right"
    names = [name for column in entry.columns for name in side_columns(column, side)]
    return _ISSUE_REASONS[entry.code].format(", ".join(names))
