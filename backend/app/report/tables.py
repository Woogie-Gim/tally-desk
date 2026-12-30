"""분류별 결과를 저장할 표로 바꿈. 결과 한 건을 한 행으로, 여러 행이 얽힌 묶음은 원본 한 행씩 둠."""

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from decimal import Decimal

from app.compare.models import (
    AmountSource,
    Category,
    ColumnPair,
    CompareMode,
    DataIssue,
    ResultItem,
)
from app.compare.rate import change_rate
from app.compare.view import PRIORITY
from app.normalize import ColumnKind
from app.report.cells import Cell, Changed, Percent, typed_value
from app.report.lines import format_number
from app.report.model import Report
from app.report.names import ISSUE_NAME, MODE_CATEGORIES, unique_sheet_names
from app.report.texts import RATE_PROBLEMS, reason_of
from app.table import CellValue, Row, Table, cell_to_text, is_blank

# 묶음에 든 행 번호를 한 칸에 적는 최대 개수
_MAX_ROW_NUMBERS = 200
_LEFT, _RIGHT = 0, 1


@dataclass(frozen=True, slots=True)
class ReportTable:
    name: str
    # 데이터 문제와 상세 결과는 None
    category: Category | None
    # 결과 화면과 같은 건수
    count: int
    columns: tuple[str, ...]
    row_count: int
    # 한 번만 읽을 수 있음
    rows: Iterator[list[Cell]] = field(repr=False)
    # 문장이 길어 줄을 바꿔 보여줄 열의 위치
    wrapped: int | None = None


@dataclass(frozen=True, slots=True)
class _Role:
    """양쪽에서 같은 뜻으로 쓰는 열. 금액은 두 열일 수 있어 따로 다룸."""

    left: str
    right: str
    kind: ColumnKind

    @property
    def name(self) -> str:
        return self.left if self.left == self.right else f"{self.left} / {self.right}"


class _Reader:
    """원본 행에서 저장할 값을 꺼냄."""

    def __init__(self, report: Report) -> None:
        self.report = report
        self.tables: tuple[Table, Table] = (report.left, report.right)
        self.kinds = report.view.column_kinds
        self.index = tuple(
            {name: index for index, name in enumerate(table.columns)} for table in self.tables
        )
        self.labels = (report.names.left, report.names.right)
        settings = report.settings
        self.sources: tuple[AmountSource | None, AmountSource | None] = (
            settings.left_amount,
            settings.right_amount,
        )
        if settings.mode is CompareMode.AMOUNTS:
            self.keys = [_Role(settings.left_date, settings.right_date, ColumnKind.DATE)]
            if settings.left_partner:
                self.keys.append(
                    _Role(settings.left_partner, settings.right_partner, ColumnKind.TEXT)
                )
        else:
            self.keys = [_Role(pair.left, pair.right, pair.kind) for pair in settings.key_pairs]
        self.uses_amount = settings.mode in (CompareMode.AMOUNTS, CompareMode.SUMS)

    def row(self, side: int, position: int) -> Row:
        return self.tables[side].rows[position]

    def cell(self, side: int, position: int, name: str, kind: ColumnKind | None = None) -> Cell:
        index = self.index[side][name]
        row = self.row(side, position)
        kind = kind or self.kinds[side][name]
        # 비교할 때와 같이 병합으로 채운 금액은 빈칸
        if kind is ColumnKind.AMOUNT and index in row.filled:
            return None
        value = row.values[index]
        normal = None
        if kind in (ColumnKind.AMOUNT, ColumnKind.DATE):
            normal = self.report.view.normalize(value, kind, side)
        return typed_value(value, kind, normal)

    def role(self, role: _Role, side: int, position: int) -> Cell:
        return self.cell(side, position, role.right if side else role.left, role.kind)

    def amount(self, side: int, position: int) -> Cell:
        """한 행의 금액. 두 열이면 입금에서 출금을 빼고, 정할 수 없으면 적힌 그대로 둠."""
        names = self.sources[side].columns
        values = [self.cell(side, position, name) for name in names]
        if len(values) == 1:
            return values[0]
        plus, minus = (Decimal(0) if value is None else value for value in values)
        numbers = isinstance(plus, Decimal) and isinstance(minus, Decimal)
        if numbers and bool(plus) != bool(minus):
            return plus - minus
        row = self.row(side, position)
        texts = [
            (name, self._text(side, name, row.values[self.index[side][name]])) for name in names
        ]
        return ", ".join(f"{name} {text}" for name, text in texts if text.strip()) or None

    def _text(self, side: int, name: str, value: CellValue) -> str:
        """한 칸에 이어 적을 글자. 따로 둔 열과 같은 기준으로 금액과 날짜를 다듬음."""
        kind = self.kinds[side][name]
        cell = typed_value(value, kind, self.report.view.normalize(value, kind, side))
        if kind is ColumnKind.AMOUNT and isinstance(cell, Decimal):
            return format_number(cell)
        return cell_to_text(cell)

    def others(self, side: int, position: int, used: set[str]) -> str | None:
        """따로 열을 두지 않은 값을 한 칸에 모음."""
        values = self.row(side, position).values
        texts = [
            f"{name}: {self._text(side, name, value)}"
            for name, value in zip(self.tables[side].columns, values, strict=True)
            if name not in used and not is_blank(value)
        ]
        return ", ".join(texts) or None

    def numbers(self, side: int, positions: tuple[int, ...]) -> Cell:
        """원본 파일의 행 번호. 여러 행이면 글자로 이어 적음."""
        if not positions:
            return None
        if len(positions) == 1:
            return self.row(side, positions[0]).number
        shown = [str(self.row(side, position).number) for position in positions[:_MAX_ROW_NUMBERS]]
        rest = len(positions) - len(shown)
        return ", ".join(shown) + (f" 외 {rest:,}행" if rest else "")

    def used_names(self, side: int, *, amount: bool) -> set[str]:
        names = {role.right if side else role.left for role in self.keys}
        return names | set(self.sources[side].columns) if amount else names


def _side_of(item: ResultItem) -> tuple[int, tuple[int, ...]]:
    return (_LEFT, item.left_rows) if item.left_rows else (_RIGHT, item.right_rows)


def _pair_headers(reader: _Reader, left: str, right: str) -> list[str]:
    return [f"{left} ({reader.labels[_LEFT]})", f"{right} ({reader.labels[_RIGHT]})"]


def _amount_headers(reader: _Reader, name: str) -> list[str]:
    names = reader.report.names
    return [
        f"{name} ({label}{f', {terms[1]}은 음수' if source and len(source.columns) > 1 else ''})"
        for label, terms, source in zip(
            reader.labels, (names.left_terms, names.right_terms), reader.sources, strict=True
        )
    ]


def _row_headers(reader: _Reader) -> list[str]:
    return [f"{label} 행" for label in reader.labels]


def build_tables(report: Report, *, include_matches: bool) -> list[ReportTable]:
    """건수가 있는 분류만 화면에서 확인하는 순서로 반환."""
    reader = _Reader(report)
    names = report.names.categories
    found = []
    for category in MODE_CATEGORIES[report.settings.mode]:
        items = [item for item in report.result.items if item.category is category]
        if items and (include_matches or category is not Category.MATCH):
            found.append((category, items))
    # 엑셀을 여는 사람이 바뀐 것부터 보도록 확인 필요는 뒤, 일치는 마지막에 둠
    order = [
        Category.CHANGED,
        Category.LEFT_ONLY,
        Category.RIGHT_ONLY,
        Category.REVIEW,
        ISSUE_NAME,
        Category.MATCH,
    ]
    entries: list[tuple[Category | str, list]] = list(found)
    if report.result.issues:
        entries.append((ISSUE_NAME, list(report.result.issues)))
    entries.sort(key=lambda entry: order.index(entry[0]))
    # 요약 시트와도 겹치지 않게 함
    sheet_names = unique_sheet_names(
        ["요약", *(names.get(category, ISSUE_NAME) for category, _ in entries)]
    )[1:]
    return [
        _build(reader, category, items, name)
        for (category, items), name in zip(entries, sheet_names, strict=True)
    ]


def _build(reader: _Reader, category: Category | str, items: list, name: str) -> ReportTable:
    row_count = len(items)
    wrapped = None
    if category in (Category.REVIEW, ISSUE_NAME):
        columns, rows = _grouped_rows(reader, items)
        wrapped = columns.index("이유")
        row_count = sum(len(item.left_rows) + len(item.right_rows) for item in items)
    elif category in (Category.LEFT_ONLY, Category.RIGHT_ONLY):
        columns, rows = _one_sided_rows(reader, items)
    else:
        build: Callable = {
            CompareMode.CHANGES: _changes_rows,
            CompareMode.ROSTER: _roster_rows,
            CompareMode.AMOUNTS: _transaction_rows,
            CompareMode.SUMS: _sum_rows,
        }[reader.report.settings.mode]
        columns, rows = build(reader, items)
    found = category if isinstance(category, Category) else None
    return ReportTable(name, found, len(items), tuple(columns), row_count, rows, wrapped)


def _changes_rows(reader: _Reader, items: list[ResultItem]) -> tuple[list[str], Iterator]:
    settings = reader.report.settings
    changed_pairs = {change.column for item in items for change in item.changes}
    is_match = not changed_pairs
    columns = [*_row_headers(reader), *(role.name for role in reader.keys)]
    if not is_match:
        columns.append("바뀐 열")
    for pair in settings.value_pairs:
        if not is_match and pair not in changed_pairs:
            columns.append(_Role(pair.left, pair.right, pair.kind).name)
            continue
        columns += _pair_headers(reader, pair.left, pair.right)
        if not is_match and pair.kind is ColumnKind.AMOUNT:
            columns.append(f"{pair.right} 차이")
            if settings.change_rate:
                columns.append(f"{pair.right} 인상률")

    def rows() -> Iterator[list[Cell]]:
        for item in items:
            left, right = item.left_rows[0], item.right_rows[0]
            row = [reader.numbers(_LEFT, item.left_rows), reader.numbers(_RIGHT, item.right_rows)]
            row += [reader.role(role, _LEFT, left) for role in reader.keys]
            changes = {change.column: change for change in item.changes}
            if not is_match:
                row.append(", ".join(_Role(c.left, c.right, c.kind).name for c in changes) or None)
            for pair in settings.value_pairs:
                before = reader.cell(_LEFT, left, pair.left, pair.kind)
                if not is_match and pair not in changed_pairs:
                    row.append(before)
                    continue
                after = reader.cell(_RIGHT, right, pair.right, pair.kind)
                change = changes.get(pair)
                if change:
                    row += [Changed(before, is_new=False), Changed(after, is_new=True)]
                else:
                    row += [before, after]
                if not is_match and pair.kind is ColumnKind.AMOUNT:
                    row.append(change.amount_diff if change else None)
                    if settings.change_rate:
                        row.append(_rate_cell(before, after) if change else None)
            yield row

    return columns, rows()


def _rate_cell(before: Cell, after: Cell) -> Cell:
    rate = change_rate(before, after)
    if rate.problem:
        return f"계산 불가: {RATE_PROBLEMS[rate.problem]}"
    return Percent(rate.percent)


def _roster_rows(reader: _Reader, items: list[ResultItem]) -> tuple[list[str], Iterator]:
    key_names = {role.left for role in reader.keys}
    others = [name for name in reader.tables[_LEFT].columns if name not in key_names]

    def rows() -> Iterator[list[Cell]]:
        for item in items:
            left = item.left_rows[0]
            yield [
                reader.numbers(_LEFT, item.left_rows),
                reader.numbers(_RIGHT, item.right_rows),
                *(reader.role(role, _LEFT, left) for role in reader.keys),
                *(reader.cell(_LEFT, left, name) for name in others),
            ]

    return [*_row_headers(reader), *(role.name for role in reader.keys), *others], rows()


def _transaction_rows(reader: _Reader, items: list[ResultItem]) -> tuple[list[str], Iterator]:
    date, *partner = reader.keys
    columns = [
        *_row_headers(reader),
        *_pair_headers(reader, date.left, date.right),
        "날짜 차이(일)",
        *_amount_headers(reader, "금액"),
        "금액 차이",
    ]
    for role in partner:
        columns += [*_pair_headers(reader, role.left, role.right), "거래처명 확인"]

    def rows() -> Iterator[list[Cell]]:
        for item in items:
            left, right = item.left_rows[0], item.right_rows[0]
            row = [
                reader.numbers(_LEFT, item.left_rows),
                reader.numbers(_RIGHT, item.right_rows),
                reader.role(date, _LEFT, left),
                reader.role(date, _RIGHT, right),
                item.day_diff,
                item.left_amount,
                item.right_amount,
                item.amount_diff,
            ]
            for role in partner:
                row += [
                    reader.role(role, _LEFT, left),
                    reader.role(role, _RIGHT, right),
                    "많이 다름" if item.partner_mismatch else None,
                ]
            yield row

    return columns, rows()


def _sum_rows(reader: _Reader, items: list[ResultItem]) -> tuple[list[str], Iterator]:
    columns = [
        *(role.name for role in reader.keys),
        *_amount_headers(reader, "합계"),
        "합계 차이",
        *(f"{label} 행 수" for label in reader.labels),
        *(f"{label} 행 번호" for label in reader.labels),
    ]

    def rows() -> Iterator[list[Cell]]:
        for item in items:
            totals: list[Cell] = [item.left_amount, item.right_amount]
            if item.category is Category.CHANGED:
                totals = [Changed(totals[0], is_new=False), Changed(totals[1], is_new=True)]
            yield [
                *(reader.role(role, _LEFT, item.left_rows[0]) for role in reader.keys),
                *totals,
                item.amount_diff,
                len(item.left_rows),
                len(item.right_rows),
                reader.numbers(_LEFT, item.left_rows),
                reader.numbers(_RIGHT, item.right_rows),
            ]

    return columns, rows()


def _one_sided_rows(reader: _Reader, items: list[ResultItem]) -> tuple[list[str], Iterator]:
    side, _ = _side_of(items[0])
    names = reader.tables[side].columns
    if reader.report.settings.mode is not CompareMode.SUMS:
        return ["행", *names], (
            [
                reader.numbers(side, positions),
                *(reader.cell(side, positions[0], name) for name in names),
            ]
            for _, positions in map(_side_of, items)
        )

    source = reader.sources[side]
    terms = reader.report.names.right_terms if side else reader.report.names.left_terms
    split = len(source.columns) > 1
    columns = [
        *((role.right if side else role.left) for role in reader.keys),
        *((f"{term} 합계" for term in terms) if split else ()),
        "합계",
        "행 수",
        "행 번호",
    ]

    def rows() -> Iterator[list[Cell]]:
        for item in items:
            _, positions = _side_of(item)
            row = [reader.role(role, side, positions[0]) for role in reader.keys]
            if split:
                for name in source.columns:
                    values = [reader.cell(side, position, name) for position in positions]
                    row.append(sum((v for v in values if isinstance(v, Decimal)), Decimal(0)))
            row += [
                item.right_amount if side else item.left_amount,
                len(positions),
                reader.numbers(side, positions),
            ]
            yield row

    return columns, rows()


def _grouped_rows(
    reader: _Reader, items: list[ResultItem | DataIssue]
) -> tuple[list[str], Iterator]:
    """여러 행이 얽힌 묶음. 번호가 같은 행이 한 건."""
    with_amount = reader.uses_amount
    columns = ["번호", "이유", "파일", "행", *(role.name for role in reader.keys)]
    if with_amount:
        columns.append("금액")
    columns.append("그 밖의 값")
    used = tuple(reader.used_names(side, amount=with_amount) for side in (_LEFT, _RIGHT))

    def rows() -> Iterator[list[Cell]]:
        for number, item in enumerate(items, start=1):
            reason = reason_of(item)
            for side, positions in enumerate((item.left_rows, item.right_rows)):
                for position in positions:
                    row = [
                        number,
                        reason,
                        reader.labels[side],
                        reader.row(side, position).number,
                        *(reader.role(role, side, position) for role in reader.keys),
                    ]
                    if with_amount:
                        row.append(reader.amount(side, position))
                    row.append(reader.others(side, position, used[side]))
                    yield row

    return columns, rows()


def build_detail_table(report: Report, *, include_matches: bool) -> ReportTable:
    """모든 분류를 한 표에 담음. 확인할 순서로 두고 데이터 문제는 마지막에 둠."""
    reader = _Reader(report)
    settings = report.settings
    names = report.names.categories
    items = [
        item
        for item in report.result.items
        if include_matches or item.category is not Category.MATCH
    ]
    items.sort(key=lambda item: PRIORITY[item.category])
    is_changes = settings.mode is CompareMode.CHANGES
    values = list(settings.value_pairs) if is_changes else []

    columns = ["번호", "분류", "이유", *_row_headers(reader)]
    if is_changes:
        columns.append("바뀐 열")
    for role in reader.keys:
        columns += _pair_headers(reader, role.left, role.right)
    if reader.uses_amount:
        name = "합계" if settings.mode is CompareMode.SUMS else "금액"
        columns += [*_amount_headers(reader, name), f"{name} 차이"]
    if settings.mode is CompareMode.AMOUNTS:
        columns += ["날짜 차이(일)", "거래처명 확인"]
    for pair in values:
        columns += _pair_headers(reader, pair.left, pair.right)
        if pair.kind is ColumnKind.AMOUNT:
            columns.append(f"{pair.right} 차이")
            if settings.change_rate:
                columns.append(f"{pair.right} 인상률")
    columns.append("그 밖의 값")
    used = tuple(
        reader.used_names(side, amount=reader.uses_amount)
        | {pair.right if side else pair.left for pair in values}
        for side in (_LEFT, _RIGHT)
    )

    def detail_row(
        number: int,
        entry: ResultItem | DataIssue,
        rows: tuple[tuple[int, ...], tuple[int, ...]],
        amounts: tuple[Cell, Cell],
    ) -> list[Cell]:
        item = entry if isinstance(entry, ResultItem) else None
        first = [positions[0] if positions else None for positions in rows]
        row: list[Cell] = [
            number,
            names[item.category] if item else ISSUE_NAME,
            reason_of(entry),
            reader.numbers(_LEFT, rows[_LEFT]),
            reader.numbers(_RIGHT, rows[_RIGHT]),
        ]
        changes = {change.column: change for change in item.changes} if item else {}
        if is_changes:
            row.append(", ".join(_Role(c.left, c.right, c.kind).name for c in changes) or None)
        for role in reader.keys:
            row += [
                None if first[side] is None else reader.role(role, side, first[side])
                for side in (_LEFT, _RIGHT)
            ]
        if reader.uses_amount:
            row += [*amounts, item.amount_diff if item else None]
        if settings.mode is CompareMode.AMOUNTS:
            row += [
                item.day_diff if item else None,
                "많이 다름" if item and item.partner_mismatch else None,
            ]
        for pair in values:
            row += _value_cells(reader, pair, first, changes, with_rate=settings.change_rate)
        # 짝이 맞았거나 여러 행을 더한 건은 원본 값이 많아 비워 둠
        lone = [side for side in (_LEFT, _RIGHT) if rows[side]]
        single = len(lone) == 1 and len(rows[lone[0]]) == 1
        row.append(
            reader.others(lone[0], first[lone[0]], used[lone[0]])
            if single and first[lone[0]] is not None
            else None
        )
        return row

    def all_rows() -> Iterator[list[Cell]]:
        for number, entry in enumerate((*items, *report.result.issues), start=1):
            is_item = isinstance(entry, ResultItem)
            if is_item and entry.category is not Category.REVIEW:
                amounts = (entry.left_amount, entry.right_amount)
                yield detail_row(number, entry, (entry.left_rows, entry.right_rows), amounts)
                continue
            # 얽힌 묶음은 원본 한 행씩. 번호가 같으면 한 건
            for side, positions in enumerate((entry.left_rows, entry.right_rows)):
                for position in positions:
                    rows = ((position,), ()) if side == _LEFT else ((), (position,))
                    amount = reader.amount(side, position) if reader.uses_amount else None
                    amounts = (amount, None) if side == _LEFT else (None, amount)
                    yield detail_row(number, entry, rows, amounts)

    grouped = [i for i in items if i.category is Category.REVIEW] + list(report.result.issues)
    grouped_rows = sum(len(entry.left_rows) + len(entry.right_rows) for entry in grouped)
    count = len(items) + len(report.result.issues)
    return ReportTable(
        "상세 결과", None, count, tuple(columns), count - len(grouped) + grouped_rows, all_rows()
    )


def _value_cells(
    reader: _Reader,
    pair: ColumnPair,
    first: list[int | None],
    changes: dict,
    *,
    with_rate: bool,
) -> list[Cell]:
    before, after = (
        None if first[side] is None else reader.cell(side, first[side], name, pair.kind)
        for side, name in ((_LEFT, pair.left), (_RIGHT, pair.right))
    )
    cells = [before, after]
    if pair.kind is ColumnKind.AMOUNT:
        change = changes.get(pair)
        cells.append(change.amount_diff if change else None)
        if with_rate:
            cells.append(_rate_cell(before, after) if change else None)
    return cells
