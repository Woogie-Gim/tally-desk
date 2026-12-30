"""저장 파일을 만드는 데 필요한 비교 결과 묶음."""

import datetime as dt
from dataclasses import dataclass

from app.compare.models import CompareResult
from app.compare.money import MoneyTotals
from app.compare.settings import CompareSettings
from app.compare.summary import Summary
from app.compare.view import ResultView
from app.report.names import ReportNames
from app.table import Table

# 서버 시간대와 관계없이 한국 시각으로 기록
KST = dt.timezone(dt.timedelta(hours=9))


@dataclass(frozen=True, slots=True)
class SourceNote:
    """비교한 파일의 출처."""

    label: str
    sheet: str
    header_row: int


@dataclass(frozen=True, slots=True)
class Report:
    left: Table
    right: Table
    left_source: SourceNote
    right_source: SourceNote
    settings: CompareSettings
    result: CompareResult
    summary: Summary
    money: tuple[MoneyTotals, ...]
    names: ReportNames
    view: ResultView
    compared_at: dt.datetime


def file_name(report: Report, extension: str, now: dt.datetime) -> str:
    title = "".join(report.names.title.split())
    return f"tallydesk_{title}_{now:%Y%m%d_%H%M%S}.{extension}"
