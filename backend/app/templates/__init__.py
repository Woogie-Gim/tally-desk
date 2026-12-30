"""설정 파일로 정의한 템플릿. toml 파일을 넣으면 코드 수정 없이 목록에 추가됨."""

import tomllib
from decimal import Decimal
from functools import cache
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from app.compare.models import CompareMode
from app.normalize import ColumnKind

_DIRECTORY = Path(__file__).parent
_DEFAULT_FILE = "_default"
DEFAULT_TERMS = ("입금", "출금")


class _Config(BaseModel):
    # 오타로 무시되는 설정이 없도록 모르는 항목은 오류로 처리
    model_config = ConfigDict(extra="forbid", frozen=True)


class KeyRule(_Config):
    """기준 열 후보. 위에서부터 양쪽 파일에 모두 있는 첫 번째를 추천."""

    names: tuple[str, ...] = Field(min_length=1)
    kind: ColumnKind


class ValueRule(_Config):
    """이름이 달라도 짝지을 비교 열."""

    left: tuple[str, ...] = Field(min_length=1)
    right: tuple[str, ...] = Field(min_length=1)
    kind: ColumnKind


class AmountNames(_Config):
    single: tuple[str, ...] = ()
    deposit: tuple[str, ...] = ()
    withdrawal: tuple[str, ...] = ()


class ColumnNames(_Config):
    date: tuple[str, ...] = ()
    partner: tuple[str, ...] = ()
    amount: AmountNames = AmountNames()


class Template(ColumnNames):
    id: str
    order: int
    name: str
    description: str
    mode: CompareMode
    left_label: str
    right_label: str
    # 체험용 샘플을 내려받을 때 쓰는 파일 이름. 없으면 체험 버튼을 두지 않음
    left_sample: str | None = None
    right_sample: str | None = None
    keys: tuple[KeyRule, ...] = ()
    values: tuple[ValueRule, ...] = ()
    amount_tolerance: Decimal = Field(default=Decimal(0), ge=0)
    day_tolerance: int = Field(default=0, ge=0)
    change_rate: bool = False
    # 왼쪽이 이전, 오른쪽이 이후인 자료면 증가와 감소로 부름
    before_after: bool = False
    # 금액이 두 열일 때 들어온 쪽과 나간 쪽을 부르는 말
    left_terms: tuple[str, str] = DEFAULT_TERMS
    right_terms: tuple[str, str] = DEFAULT_TERMS


def _read(path: Path) -> dict:
    return tomllib.loads(path.read_text(encoding="utf-8"))


class DefaultNames(ColumnNames):
    # 금액 열이 여러 개일 때 요약에 먼저 보여줄 열
    main_amount: tuple[str, ...] = ()


@cache
def default_names() -> DefaultNames:
    return DefaultNames.model_validate(_read(_DIRECTORY / f"{_DEFAULT_FILE}.toml"))


@cache
def all_templates() -> tuple[Template, ...]:
    """파일 이름이 템플릿 ID."""
    templates = [
        Template.model_validate({"id": path.stem, **_read(path)})
        for path in _DIRECTORY.glob("*.toml")
        if path.stem != _DEFAULT_FILE
    ]
    return tuple(sorted(templates, key=lambda template: template.order))


def find_template(template_id: str) -> Template | None:
    return next((item for item in all_templates() if item.id == template_id), None)
