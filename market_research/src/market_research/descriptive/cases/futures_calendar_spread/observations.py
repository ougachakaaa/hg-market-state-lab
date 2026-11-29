"""Historical Observation collection over prepared calendar spread facts."""

from dataclasses import dataclass
from datetime import date
from typing import Literal

from data_snapshot.products.futures_calendar_spread import (
    CASE,
    DEFINITION_VERSION,
    PreparedCalendarSpreadInputs,
)
from data_snapshot.products.futures_calendar_spread import (
    CalendarSpreadDay as CalendarSpreadDay,
)
from data_snapshot.products.futures_calendar_spread import (
    OutcomeAccounting as OutcomeAccounting,
)
from data_snapshot.products.futures_calendar_spread import (
    PairDayResult as PairDayObservation,
)
from market_algorithms.futures import Slot


@dataclass(frozen=True, slots=True)
class CalendarSpreadObservationSet:
    prepared_inputs: PreparedCalendarSpreadInputs
    days: tuple[CalendarSpreadDay, ...]
    accounting: OutcomeAccounting
    case: Literal["futures_calendar_spread_v1"] = CASE
    definition_version: Literal["futures_calendar_spread_definition_v1"] = DEFINITION_VERSION

    @property
    def observations(self) -> tuple[PairDayObservation, ...]:
        return tuple(pair for day in self.days for pair in day.observations)


class ObservationConstructionError(Exception):
    """A whole-call failure with retained input and applicable pair/date context."""

    stage = "observation_construction"

    def __init__(
        self,
        category: str,
        dependency: str,
        reason: str,
        prepared_inputs: object,
        trade_date: date | None = None,
        near_slot: Slot | None = None,
        far_slot: Slot | None = None,
    ) -> None:
        super().__init__(reason)
        self.category = category
        self.dependency = dependency
        self.reason = reason
        self.prepared_inputs = prepared_inputs
        self.trade_date = trade_date
        self.near_slot = near_slot
        self.far_slot = far_slot
