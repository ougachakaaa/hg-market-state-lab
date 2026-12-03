"""Daily application requests, results and classified failures."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from typing import Literal

from market_algorithms.futures import Slot

from .daily_index import (
    DailyIndexPriceReference,
    DailyUnderlyingIndexEvidence,
    DailyUnderlyingIndexReference,
)
from .daily_spot import DailyFuturesSpotComparison
from .inputs import (
    CASE,
    DEFINITION_VERSION,
    InputEvidence,
    InputPreparationAttempt,
    PreparedCalendarSpreadInputs,
)
from .pair_days import CalendarSpreadDay, CalendarSpreadDays, OutcomeAccounting
from .prices import IndexPriceField, PriceBasis, PriceSelection, select_prices
from .source_context import SourceContext


@dataclass(frozen=True, slots=True)
class DailySpreadsRequest:
    product_code: str
    trade_date: date
    operation: Literal["query_daily_spreads"] = "query_daily_spreads"


@dataclass(frozen=True, slots=True)
class DailyPriceSpreadsRequest:
    product_code: str
    trade_date: date
    price_basis: PriceBasis
    operation: Literal["query_daily_spreads_by_price"] = "query_daily_spreads_by_price"


@dataclass(frozen=True, slots=True)
class _DailyResult[
    Request,
    Reference: DailyUnderlyingIndexReference | DailyIndexPriceReference,
]:
    request: Request
    observation_set: CalendarSpreadDays
    underlying_index: Reference
    underlying_index_evidence: DailyUnderlyingIndexEvidence
    futures_spot_comparisons: tuple[DailyFuturesSpotComparison[Reference], ...]
    source_context: SourceContext = SourceContext()
    case: str = CASE
    definition_version: str = DEFINITION_VERSION

    @property
    def prepared_inputs(self) -> PreparedCalendarSpreadInputs:
        return self.observation_set.prepared_inputs

    @property
    def day(self) -> CalendarSpreadDay:
        return self.observation_set.days[0]

    @property
    def accounting(self) -> OutcomeAccounting:
        return self.observation_set.accounting


@dataclass(frozen=True, slots=True)
class DailySpreadsResult(_DailyResult[DailySpreadsRequest, DailyUnderlyingIndexReference]):
    """Close-based legacy query and execution result."""


@dataclass(frozen=True, slots=True, kw_only=True)
class DailyPriceSpreadsResult(_DailyResult[DailyPriceSpreadsRequest, DailyIndexPriceReference]):
    futures_price_field: PriceBasis
    index_price_field: IndexPriceField
    futures_prices: Mapping[str, float]


class CalendarSpreadQueryError(Exception):
    """Classified whole-query failure; no successful partial business result."""

    def __init__(
        self,
        category: str,
        stage: str,
        dependency: str,
        reason: str,
        *,
        method: str | None = None,
        trade_date: date | None = None,
        near_slot: Slot | None = None,
        far_slot: Slot | None = None,
        evidence: tuple[InputEvidence, ...] = (),
        prepared_inputs: PreparedCalendarSpreadInputs | None = None,
        observation_set: CalendarSpreadDays | None = None,
        reason_code: str | None = None,
        operation: str | None = None,
        attempts: tuple[InputPreparationAttempt, ...] = (),
    ) -> None:
        super().__init__(reason)
        self.category, self.stage, self.dependency, self.reason = (
            category,
            stage,
            dependency,
            reason,
        )
        self.method, self.trade_date = method, trade_date
        self.near_slot, self.far_slot = near_slot, far_slot
        self.evidence, self.prepared_inputs = evidence, prepared_inputs
        self.observation_set = observation_set
        self.reason_code = reason_code
        self.operation = operation
        self.attempts = attempts


def validate_price_basis(price_basis: PriceBasis) -> PriceSelection:
    try:
        return select_prices(price_basis)
    except ValueError as exc:
        raise CalendarSpreadQueryError(
            "invalid_request", "query_validation", "request", str(exc)
        ) from exc
