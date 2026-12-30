"""분류와 금액에 붙이는 이름. 화면과 저장 파일이 같은 이름을 쓰게 한곳에서 정함."""

import re
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal

from app.compare.models import AmountPair, Category, CompareMode
from app.compare.money import MoneyColumn, MoneyTotals, OneSidedTotals
from app.templates import DEFAULT_TERMS, Template

MODE_NAMES = {
    CompareMode.CHANGES: "변경 비교",
    CompareMode.ROSTER: "명단 대조",
    CompareMode.AMOUNTS: "금액 대조",
    CompareMode.SUMS: "합산 대조",
}
ISSUE_NAME = "데이터 문제"

# 방식마다 나올 수 있는 분류
MODE_CATEGORIES = {
    CompareMode.CHANGES: (
        Category.MATCH,
        Category.CHANGED,
        Category.LEFT_ONLY,
        Category.RIGHT_ONLY,
    ),
    CompareMode.ROSTER: (Category.MATCH, Category.LEFT_ONLY, Category.RIGHT_ONLY),
    CompareMode.AMOUNTS: (
        Category.MATCH,
        Category.LEFT_ONLY,
        Category.RIGHT_ONLY,
        Category.REVIEW,
    ),
    CompareMode.SUMS: tuple(Category),
}

_QUANTITY = re.compile("수량|재고|개수")
# 읽을 때 받침이 있는 숫자와 영문자
_FINAL_SOUND = frozenset("013678lmnrLMNR")


@dataclass(frozen=True, slots=True)
class ReportNames:
    left: str
    right: str
    mode: CompareMode
    # 템플릿이 없으면 비교 방식 이름
    title: str
    before_after: bool = False
    left_terms: tuple[str, str] = DEFAULT_TERMS
    right_terms: tuple[str, str] = DEFAULT_TERMS

    @property
    def categories(self) -> dict[Category, str]:
        return {
            Category.MATCH: "일치",
            Category.CHANGED: "합계 다름" if self.mode is CompareMode.SUMS else "변경",
            Category.LEFT_ONLY: f"{self.left}에만 있음",
            Category.RIGHT_ONLY: f"{self.right}에만 있음",
            Category.REVIEW: "확인 필요",
        }


@dataclass(frozen=True, slots=True)
class MoneyLine:
    label: str
    value: Decimal
    # 늘었는지 줄었는지가 중요해 양수에도 부호를 붙일 값
    signed: bool = False


def make_names(
    mode: CompareMode, template: Template | None, left_label: str, right_label: str
) -> ReportNames:
    """템플릿이 없으면 올린 파일 이름을 씀. 두 이름이 같으면 어느 쪽인지 덧붙임."""
    if template:
        return ReportNames(
            template.left_label,
            template.right_label,
            mode,
            template.name,
            template.before_after,
            template.left_terms,
            template.right_terms,
        )
    left, right = (
        re.sub(r"\.(xlsx|csv)$", "", label, flags=re.IGNORECASE) or label
        for label in (left_label, right_label)
    )
    if left == right:
        left, right = f"{left} (왼쪽)", f"{right} (오른쪽)"
    return ReportNames(left, right, mode, MODE_NAMES[mode])


def with_subject(word: str) -> str:
    """받침에 맞춰 이나 가를 붙임."""
    last = next((char for char in reversed(word) if char.isalnum()), "")
    if "가" <= last <= "힣":
        has_final = (ord(last) - ord("가")) % 28 > 0
    else:
        has_final = last in _FINAL_SOUND
    return f"{word}{'이' if has_final else '가'}"


def side_columns(column: MoneyColumn, side: str) -> tuple[str, ...]:
    value = getattr(column, side)
    return value.columns if isinstance(column, AmountPair) else (value,)


def money_name(column: MoneyColumn) -> str:
    left, right = (", ".join(side_columns(column, side)) for side in ("left", "right"))
    return left if left == right else f"{left} / {right}"


def money_word(column: MoneyColumn) -> str:
    """수량 열이면 금액 대신 수량이라고 부름."""
    names = (*side_columns(column, "left"), *side_columns(column, "right"))
    return "수량" if all(_QUANTITY.search(name) for name in names) else "금액"


def money_lines(totals: MoneyTotals, names: ReportNames) -> list[MoneyLine]:
    word = money_word(totals.column)
    lines = [MoneyLine("순 차이", totals.net, signed=True)]
    if names.before_after:
        lines += [
            MoneyLine("증가 합계", totals.increase, signed=True),
            MoneyLine("감소 합계", totals.decrease, signed=True),
        ]
    else:
        lines += [
            MoneyLine(f"{with_subject(names.right)} 더 큰 {word}", totals.increase),
            MoneyLine(f"{with_subject(names.left)} 더 큰 {word}", abs(totals.decrease)),
        ]
    lines += _one_sided_lines(names.left, totals.left_only, names.left_terms, word)
    lines += _one_sided_lines(names.right, totals.right_only, names.right_terms, word)
    return lines


def _one_sided_lines(
    name: str, totals: OneSidedTotals, terms: tuple[str, str], word: str
) -> list[MoneyLine]:
    if totals.split:
        labels = terms
    elif totals.minus:
        labels = (f"양수 {word}", f"음수 {word}")
    else:
        return [MoneyLine(f"{name}에만 있는 {word}", totals.plus)]
    return [
        MoneyLine(f"{name}에만 있는 {label}", value)
        for label, value in zip(labels, (totals.plus, totals.minus), strict=True)
    ]


def unique_sheet_names(names: list[str]) -> list[str]:
    """엑셀 시트 이름 규칙(31자, 금지 문자, 대소문자 구분 없는 중복)에 맞춤."""
    used: Counter[str] = Counter()
    result = []
    for name in names:
        # 뜻이 담긴 뒷말을 남기고 파일 이름 쪽을 줄임
        clean = re.sub(r"[\[\]:*?/\\\x00-\x1f]", "_", name).strip("' ")
        suffix = "에만 있음" if clean.endswith("에만 있음") else ""
        body = clean.removesuffix(suffix)
        room = 31 - len(suffix)
        candidate = body[:room] + suffix
        number = 2
        while used[candidate.casefold()]:
            mark = f"({number})"
            candidate = body[: room - len(mark)] + mark + suffix
            number += 1
        used[candidate.casefold()] += 1
        result.append(candidate)
    return result
