"""상세 표에서 한 줄씩 보여줄 값. 금액은 천 단위 쉼표를 붙인 글자로 만듦."""

from dataclasses import dataclass, replace
from decimal import Decimal

from app.compare.models import AmountPair, Category, DataIssue, ResultItem
from app.compare.view import Field, FieldStatus, ResultView
from app.normalize import ColumnKind, NormalValue
from app.report.names import ReportNames
from app.report.texts import RATE_PROBLEMS
from app.table import cell_to_text

_OTHER_VALUES = 3


@dataclass(frozen=True, slots=True)
class DisplayLine:
    name: str
    before: str = ""
    after: str = ""
    # 한쪽에만 있거나 짝이 정해지지 않아 견줄 수 없으면 None
    status: FieldStatus | None = None
    difference: str = ""
    note: str = ""
    # 금액이나 수량이라 오른쪽으로 맞춤
    numeric: bool = False


def format_number(value: Decimal) -> str:
    whole, _, decimals = cell_to_text(value).partition(".")
    sign = "-" if whole.startswith("-") else ""
    digits = whole.lstrip("-")
    grouped = f"{int(digits):,}"
    return f"{sign}{grouped}.{decimals}" if decimals else f"{sign}{grouped}"


def format_signed(value: Decimal) -> str:
    return f"+{format_number(value)}" if value > 0 else format_number(value)


def field_name(field: Field) -> str:
    if field.left_column == field.right_column:
        return field.left_column
    return f"{field.left_column} / {field.right_column}"


def rate_text(field: Field) -> str:
    if field.rate is None or field.status is not FieldStatus.DIFFERENT:
        return ""
    if field.rate.problem:
        return f"인상률 계산 불가: {RATE_PROBLEMS[field.rate.problem]}"
    percent = field.rate.percent
    return f"{'+' if percent > 0 else ''}{percent}%"


def field_lines(fields: list[Field], day_diff: int | None = None) -> list[DisplayLine]:
    """펼친 화면에 보여줄 줄. 원본 값을 바꾸지 않음."""
    return [_raw_line(field, day_diff) for field in fields]


def _raw_line(field: Field, day_diff: int | None) -> DisplayLine:
    difference = ""
    if field.status is FieldStatus.DIFFERENT:
        if field.amount_diff is not None:
            difference = format_signed(field.amount_diff)
        elif field.kind is ColumnKind.DATE and day_diff:
            difference = f"{day_diff:+}일"
    return DisplayLine(
        field_name(field),
        field.before,
        field.after,
        field.status,
        difference,
        rate_text(field),
        numeric=field.kind is ColumnKind.AMOUNT,
    )


def item_lines(
    view: ResultView, entry: ResultItem | DataIssue, names: ReportNames
) -> list[DisplayLine]:
    if isinstance(entry, DataIssue) or entry.category is Category.REVIEW:
        return []
    if entry.category in (Category.LEFT_ONLY, Category.RIGHT_ONLY):
        return _one_sided_lines(view, entry)
    lines = []
    for field in view.fields(entry):
        is_total = field.kind is ColumnKind.AMOUNT and view.shows_amount_always
        if field.status is FieldStatus.SAME and not is_total:
            continue
        line = _raw_line(field, entry.day_diff)
        if field.kind is ColumnKind.AMOUNT:
            line = _with_numbers(line, field, view, names)
        elif field.kind is ColumnKind.DATE:
            line = _with_dates(line, view)
        lines.append(line)
    return lines


def _with_dates(line: DisplayLine, view: ResultView) -> DisplayLine:
    before, after = (view.date_text(text, ColumnKind.DATE) for text in (line.before, line.after))
    # 줄이고 나면 양쪽이 같아 보일 수 있어 원본 표기를 남김
    hidden = before == after and line.status is FieldStatus.NOTATION
    note = f"원본 표기: {line.before} / {line.after}" if hidden else line.note
    return replace(line, before=before, after=after, note=note)


def _with_numbers(
    line: DisplayLine, field: Field, view: ResultView, names: ReportNames
) -> DisplayLine:
    terms = (None, None)
    if view.money_columns and isinstance(column := view.money_columns[0], AmountPair):
        # 합계는 여러 행의 입금과 출금이 섞이므로 말을 붙이지 않음
        if not view.groups_rows:
            terms = (
                names.left_terms if len(column.left.columns) > 1 else None,
                names.right_terms if len(column.right.columns) > 1 else None,
            )
    note = line.note
    if field.status is FieldStatus.NOTATION:
        note = f"원본 표기: {field.before} / {field.after}"
    return DisplayLine(
        line.name,
        _amount_text(field.before, field.before_value, terms[0]),
        _amount_text(field.after, field.after_value, terms[1]),
        line.status,
        line.difference,
        note,
        numeric=True,
    )


def _amount_text(raw: str, value: NormalValue, terms: tuple[str, str] | None) -> str:
    if not isinstance(value, Decimal):
        return raw
    if terms is None:
        return format_number(value)
    return f"{terms[0] if value > 0 else terms[1]} {format_number(abs(value))}"


def _one_sided_lines(view: ResultView, entry: ResultItem) -> list[DisplayLine]:
    side = 0 if entry.category is Category.LEFT_ONLY else 1
    slot = "after" if side else "before"
    if view.groups_rows:
        amount = entry.right_amount if side else entry.left_amount
        return [DisplayLine("합계", numeric=True, **{slot: format_number(amount)})]
    lines = []
    for name, kind, value in view.other_values(entry, _OTHER_VALUES):
        text = view.date_text(cell_to_text(value), kind)
        number = view.normalize(value, kind, side)
        numeric = kind is ColumnKind.AMOUNT
        if numeric and isinstance(number, Decimal):
            text = format_number(number)
        lines.append(DisplayLine(name, numeric=numeric, **{slot: text}))
    return lines
