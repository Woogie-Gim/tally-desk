"""비교 설정의 요청과 응답 모양. 엔진 자료형과 서로 바꿈."""

from dataclasses import asdict
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.compare.models import (
    AmountSource,
    ColumnPair,
    CompareMode,
    SingleAmount,
    SplitAmount,
)
from app.compare.settings import CompareSettings
from app.normalize import ColumnKind, NormalizeRules

# 설정에 담을 수 있는 열 짝 수. 열 수 제한과 같음
_MAX_PAIRS = 200

ColumnName = Annotated[str, Field(max_length=40_000)]


class PairModel(BaseModel):
    left: ColumnName
    right: ColumnName
    kind: ColumnKind


class SingleAmountModel(BaseModel):
    type: Literal["single"] = "single"
    column: ColumnName


class SplitAmountModel(BaseModel):
    type: Literal["split"] = "split"
    deposit: ColumnName
    withdrawal: ColumnName


AmountModel = Annotated[SingleAmountModel | SplitAmountModel, Field(discriminator="type")]


class AmountSides(BaseModel):
    left: AmountModel | None = None
    right: AmountModel | None = None


class ColumnSides(BaseModel):
    left: ColumnName | None = None
    right: ColumnName | None = None


class RulesModel(BaseModel):
    whitespace: bool = True
    width: bool = True
    amount: bool = True
    date: bool = True
    id_hyphen: bool = True
    company: bool = True
    dash_zero: bool = False


class SettingsModel(BaseModel):
    mode: CompareMode
    keys: list[PairModel] = Field(default=[], max_length=_MAX_PAIRS)
    values: list[PairModel] = Field(default=[], max_length=_MAX_PAIRS)
    amount: AmountSides = AmountSides()
    date: ColumnSides = ColumnSides()
    partner: ColumnSides = ColumnSides()
    rules: RulesModel = RulesModel()
    amount_tolerance: Decimal = Field(default=Decimal(0), ge=0, le=Decimal(10) ** 15)
    day_tolerance: int = Field(default=0, ge=0, le=366)
    change_rate: bool = False

    def to_engine(self) -> CompareSettings:
        return CompareSettings(
            mode=self.mode,
            key_pairs=tuple(_to_pair(pair) for pair in self.keys),
            value_pairs=tuple(_to_pair(pair) for pair in self.values),
            left_amount=_to_amount(self.amount.left),
            right_amount=_to_amount(self.amount.right),
            left_date=self.date.left,
            right_date=self.date.right,
            left_partner=self.partner.left,
            right_partner=self.partner.right,
            rules=NormalizeRules(**self.rules.model_dump()),
            amount_tolerance=self.amount_tolerance,
            day_tolerance=self.day_tolerance,
            change_rate=self.change_rate,
        )

    @classmethod
    def of(cls, settings: CompareSettings) -> "SettingsModel":
        return cls(
            mode=settings.mode,
            keys=[_of_pair(pair) for pair in settings.key_pairs],
            values=[_of_pair(pair) for pair in settings.value_pairs],
            amount=AmountSides(
                left=_of_amount(settings.left_amount), right=_of_amount(settings.right_amount)
            ),
            date=ColumnSides(left=settings.left_date, right=settings.right_date),
            partner=ColumnSides(left=settings.left_partner, right=settings.right_partner),
            rules=RulesModel(**asdict(settings.rules)),
            amount_tolerance=settings.amount_tolerance,
            day_tolerance=settings.day_tolerance,
            change_rate=settings.change_rate,
        )


def _to_pair(pair: PairModel) -> ColumnPair:
    return ColumnPair(pair.left, pair.right, pair.kind)


def _of_pair(pair: ColumnPair) -> PairModel:
    return PairModel(left=pair.left, right=pair.right, kind=pair.kind)


def _to_amount(amount: AmountModel | None) -> AmountSource | None:
    if amount is None:
        return None
    if isinstance(amount, SplitAmountModel):
        return SplitAmount(amount.deposit, amount.withdrawal)
    return SingleAmount(amount.column)


def _of_amount(amount: AmountSource | None) -> AmountModel | None:
    if amount is None:
        return None
    if isinstance(amount, SplitAmount):
        return SplitAmountModel(deposit=amount.deposit, withdrawal=amount.withdrawal)
    return SingleAmountModel(column=amount.column)
