"""확인 필요, 데이터 문제, 인상률 계산 불가의 이유를 쉬운 문장으로 바꿈."""

from app.compare.models import (
    AmountSource,
    ColumnPair,
    CompareMode,
    DataIssue,
    IssueCode,
    ResultItem,
    ReviewReason,
)
from app.compare.rate import RateProblem
from app.compare.settings import CompareSettings
from app.normalize import ColumnKind, NormalizeRules
from app.report.names import ReportNames, side_columns
from app.table import cell_to_text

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


RULE_NAMES = {
    "whitespace": "공백 정리",
    "width": "전각과 반각 통일",
    "amount": "금액 표기 통일",
    "date": "날짜 표기 통일",
    "id_hyphen": "번호의 하이픈 제거",
    "company": "주식회사 표기 통일",
    "dash_zero": "- 만 적힌 금액을 0으로 보기",
}
_KIND_NAMES = {
    ColumnKind.TEXT: "글자",
    ColumnKind.CODE: "코드",
    ColumnKind.AMOUNT: "금액, 수량",
    ColumnKind.DATE: "날짜",
    ColumnKind.ID_NUMBER: "번호",
}


def describe_conditions(settings: CompareSettings, names: ReportNames) -> list[tuple[str, str]]:
    """저장 파일에 적을 비교 조건. 방식에 쓰지 않은 항목은 뺌."""
    lines = []
    if settings.mode is CompareMode.AMOUNTS:
        lines.append(("기준 열", "금액과 날짜"))
        lines.append(("날짜 열", _join(settings.left_date, settings.right_date)))
        partner = _join(settings.left_partner or "", settings.right_partner or "")
        lines.append(("거래처 열", partner if settings.left_partner else "사용 안 함"))
    else:
        lines.append(("기준 열", _pairs(settings.key_pairs)))
    if settings.mode is CompareMode.CHANGES:
        lines.append(("비교한 열", _pairs(settings.value_pairs)))
    if settings.mode in (CompareMode.AMOUNTS, CompareMode.SUMS):
        lines.append((f"{names.left} 금액 열", _amount(settings.left_amount)))
        lines.append((f"{names.right} 금액 열", _amount(settings.right_amount)))
    if settings.mode is CompareMode.AMOUNTS:
        amount = cell_to_text(settings.amount_tolerance)
        lines.append(("허용 오차", f"금액 {amount}, 날짜 {settings.day_tolerance}일"))
    else:
        lines.append(("허용 오차", "없음 (값이 같아야 일치)"))
    used, unused = _rules(settings.rules)
    lines.append(("적용한 표기 통일 규칙", ", ".join(used) or "없음"))
    lines.append(("끈 표기 통일 규칙", ", ".join(unused) or "없음"))
    return lines


def _join(left: str, right: str) -> str:
    return left if left == right else f"{left} / {right}"


def _pairs(pairs: tuple[ColumnPair, ...]) -> str:
    return ", ".join(f"{_join(p.left, p.right)} ({_KIND_NAMES[p.kind]})" for p in pairs)


def _amount(source: AmountSource) -> str:
    return " - ".join(source.columns)


def _rules(rules: NormalizeRules) -> tuple[list[str], list[str]]:
    used = [name for rule, name in RULE_NAMES.items() if getattr(rules, rule)]
    return used, [name for name in RULE_NAMES.values() if name not in used]
