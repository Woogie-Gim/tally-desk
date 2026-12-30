"""비교 전 표기 통일. 원본은 바꾸지 않고 비교용 값만 새로 만듦."""

import datetime as dt
from decimal import Decimal

from app.normalize.amount import parse_amount
from app.normalize.date import drop_midnight, parse_date
from app.normalize.rules import DEFAULT_RULES, ColumnKind, NormalizeRules
from app.normalize.text import (
    is_dash,
    remove_hyphens,
    strip_company,
    unify_company,
    unify_whitespace,
    unify_width,
)
from app.table import CellValue, cell_to_text, is_blank

__all__ = [
    "DEFAULT_RULES",
    "ColumnKind",
    "NormalValue",
    "NormalizeRules",
    "drop_midnight",
    "normalize_value",
    "parse_amount",
    "parse_date",
    "strip_company",
    "unify_whitespace",
    "unify_width",
]

# 비교용 값. 금액이나 날짜로 해석하지 못하면 글자로 비교
type NormalValue = str | Decimal | dt.date | None


def normalize_value(
    value: CellValue,
    kind: ColumnKind,
    rules: NormalizeRules = DEFAULT_RULES,
    *,
    date_1904: bool = False,
) -> NormalValue:
    """원본 값을 열 종류와 켜진 규칙에 맞춰 비교용 값으로 바꿈. 빈칸은 None."""
    if is_blank(value):
        return None
    if kind is ColumnKind.AMOUNT and isinstance(value, Decimal):
        return value
    if kind is ColumnKind.DATE and isinstance(value, dt.date):
        return value.date() if isinstance(value, dt.datetime) else value

    text = cell_to_text(value)
    if rules.width:
        text = unify_width(text)
    if rules.whitespace:
        text = unify_whitespace(text)

    match kind:
        case ColumnKind.AMOUNT:
            if rules.dash_zero and is_dash(text):
                return Decimal(0)
            amount = parse_amount(text, unify=rules.amount)
            return text if amount is None else amount
        case ColumnKind.DATE:
            date = parse_date(text, unify=rules.date, date_1904=date_1904)
            return text if date is None else date
        case ColumnKind.ID_NUMBER:
            # 하이픈만 있는 칸이 빈 문자열이 되지 않게 원래 글자를 유지
            return (remove_hyphens(text) or text) if rules.id_hyphen else text
        case ColumnKind.TEXT:
            return unify_company(text) if rules.company else text
        case ColumnKind.CODE:
            return text
