"""Daily application requests, results and classified failures."""

from dataclasses import dataclass
from datetime import date
from typing import Literal

from market_algorithms.futures import Slot

from .daily_index import DailyUnderlyingIndexEvidence, DailyUnderlyingIndexReference
from .daily_spot import DailyFuturesSpotComparison
from .inputs import (
    CASE,
    DEFINITION_VERSION,
    InputEvidence,
    InputPreparationAttempt,
    PreparedCalendarSpreadInputs,
)
from .pair_days import CalendarSpreadDay, CalendarSpreadDays, OutcomeAccounting
from .source_context import SourceContext


@dataclass(frozen=True, slots=True)
class DailySpreadsRequest:
    product_code: str
    trade_date: date
    operation: Literal["query_daily_spreads"] = "query_daily_spreads"


@dataclass(frozen=True, slots=True)
class DailySpreadsResult:
    request: DailySpreadsRequest
    observation_set: CalendarSpreadDays
    underlying_index: DailyUnderlyingIndexReference
    underlying_index_evidence: DailyUnderlyingIndexEvidence
    futures_spot_comparisons: tuple[DailyFuturesSpotComparison, ...]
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
