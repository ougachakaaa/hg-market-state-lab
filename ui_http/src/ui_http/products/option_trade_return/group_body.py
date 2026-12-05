"""Bidirectional HTTP representation of a validated research group."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from market_research_v2.studies.equity_index_options.trade_return import (
    DteAtMost,
    DteCrossBelow,
    PriceId,
    ResearchGroup,
    UnderlyingReturnRange,
)


class StrictBody(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


def _tuple(value: object) -> object:
    return tuple(value) if isinstance(value, list) else value


type IntRange = Annotated[tuple[int, int], BeforeValidator(_tuple)]
type NumberRange = Annotated[tuple[float, float], BeforeValidator(_tuple)]


class UnderlyingReturnParameters(StrictBody):
    lookback_trading_days: int
    bounds: NumberRange


class UnderlyingReturnBody(StrictBody):
    id: Literal["UNDERLYING_RETURN_RANGE"]
    parameters: UnderlyingReturnParameters


class DteCrossParameters(StrictBody):
    target_dte: int = Field(gt=0)


class DteCrossBody(StrictBody):
    id: Literal["DTE_CROSS_BELOW"]
    parameters: DteCrossParameters


type EntryBody = Annotated[UnderlyingReturnBody | DteCrossBody, Field(discriminator="id")]


class DteParameters(StrictBody):
    max_dte: int


class DteAtMostBody(StrictBody):
    id: Literal["DTE_AT_MOST"]
    parameters: DteParameters


class ExpiryBody(StrictBody):
    id: Literal["AT_EXPIRY"]


type ExitBody = Annotated[ExpiryBody | DteAtMostBody, Field(discriminator="id")]


class ResearchGroupBody(StrictBody):
    group_id: str
    name: str
    call_put: Literal["CALL", "PUT"]
    dte_range: IntRange
    moneyness_range: NumberRange | Literal["UNLIMITED"]
    premium_cost_range: NumberRange | Literal["UNLIMITED"]
    entry_conditions: list[EntryBody] = Field(default_factory=list)
    exit_condition: ExitBody = Field(default_factory=lambda: ExpiryBody(id="AT_EXPIRY"))
    entry_price: PriceId = "CLOSE"
    active_exit_price: PriceId = "CLOSE"

    @classmethod
    def from_group(cls, group: ResearchGroup) -> ResearchGroupBody:
        exit_rule = group.exit_condition
        return cls(
            group_id=group.group_id,
            name=group.name,
            call_put=group.call_put,
            dte_range=group.dte_range,
            moneyness_range=group.moneyness_range,
            premium_cost_range=group.premium_cost_range,
            entry_conditions=[
                DteCrossBody(
                    id="DTE_CROSS_BELOW",
                    parameters=DteCrossParameters(target_dte=rule.target_dte),
                )
                if isinstance(rule, DteCrossBelow)
                else UnderlyingReturnBody(
                    id="UNDERLYING_RETURN_RANGE",
                    parameters=UnderlyingReturnParameters(
                        lookback_trading_days=rule.lookback_trading_days,
                        bounds=rule.bounds,
                    ),
                )
                for rule in group.entry_conditions
            ],
            exit_condition=ExpiryBody(id="AT_EXPIRY")
            if exit_rule == "AT_EXPIRY"
            else DteAtMostBody(
                id="DTE_AT_MOST",
                parameters=DteParameters(max_dte=exit_rule.max_dte),
            ),
            entry_price=group.entry_price,
            active_exit_price=group.active_exit_price,
        )

    def to_group(self) -> ResearchGroup:
        exit_rule = self.exit_condition
        return ResearchGroup(
            group_id=self.group_id,
            name=self.name,
            call_put=self.call_put,
            dte_range=self.dte_range,
            moneyness_range=self.moneyness_range,
            premium_cost_range=self.premium_cost_range,
            entry_conditions=tuple(
                DteCrossBelow(row.parameters.target_dte)
                if isinstance(row, DteCrossBody)
                else UnderlyingReturnRange(
                    row.parameters.lookback_trading_days, row.parameters.bounds
                )
                for row in self.entry_conditions
            ),
            exit_condition=(
                DteAtMost(exit_rule.parameters.max_dte)
                if isinstance(exit_rule, DteAtMostBody)
                else "AT_EXPIRY"
            ),
            entry_price=self.entry_price,
            active_exit_price=self.active_exit_price,
        )
