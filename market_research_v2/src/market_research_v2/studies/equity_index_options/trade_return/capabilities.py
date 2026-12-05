"""Executable conditions and prices defined by Option Trade Return."""

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from math import isfinite
from operator import attrgetter
from typing import Literal

from data_lake.datasets.tushare_equity_index_options import OptionsDailyRow

from .group_models import Bounds, DteAtMost, FactReference, PriceId, PriceResult


class Signal(Enum):
    TRUE = "TRUE"
    FALSE = "FALSE"
    UNKNOWN = "UNKNOWN"


def positive(value: float | None) -> bool:
    return value is not None and isfinite(value) and value > 0


def bounded(value: float, bounds: Bounds) -> bool:
    return bounds[0] <= value <= bounds[1]


def historical_signal(value: float | None, bounds: Bounds) -> Signal:
    if value is None:
        return Signal.UNKNOWN
    return Signal.TRUE if bounded(value, bounds) else Signal.FALSE


def dte_signal(dte: int | None, condition: DteAtMost) -> Signal:
    if dte is None:
        return Signal.UNKNOWN
    return Signal.TRUE if dte <= condition.max_dte else Signal.FALSE


@dataclass(frozen=True, slots=True)
class ConditionDescription:
    id: str
    name: str
    description: str
    position: Literal["entry", "exit"]
    parameters: tuple[tuple[str, str, str], ...]
    dependencies: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ConditionDefinition[Value, Parameters]:
    description: ConditionDescription
    evaluate: Callable[[Value, Parameters], Signal]


UNDERLYING_RETURN = ConditionDefinition(
    ConditionDescription(
        "UNDERLYING_RETURN_RANGE",
        "Underlying cumulative return",
        "Current Close divided by the Close N CFFEX trading days earlier, minus one.",
        "entry",
        (
            ("lookback_trading_days", "trading days", "positive integer"),
            ("bounds", "ratio", "finite ordered inclusive bounds, minimum -1"),
        ),
        ("CFFEX Calendar", "Index Daily Close"),
    ),
    historical_signal,
)

DTE_THRESHOLD = ConditionDefinition(
    ConditionDescription(
        "DTE_AT_MOST",
        "DTE at most",
        "Remaining natural days to formal expiry at or below the threshold.",
        "exit",
        (("max_dte", "natural days", "nonnegative integer"),),
        ("CFFEX Calendar", "validated Instrument expiry"),
    ),
    dte_signal,
)


@dataclass(frozen=True, slots=True)
class PriceDefinition:
    id: PriceId
    name: str
    description: str
    field: str
    known_at: Literal["market_open", "market_close"]
    read: Callable[[OptionsDailyRow], float | None]

    def resolve(self, row: OptionsDailyRow, fact: FactReference) -> PriceResult:
        value = self.read(row)
        if value == 0:
            problem = "zero_price"
        elif not positive(value):
            problem = "missing_price" if value is None else "invalid_price"
        else:
            problem = None
        return PriceResult(
            self.id,
            fact,
            row.trade_date,
            self.known_at,
            value if problem is None else None,
            problem,
        )


PRICES = {
    "OPEN": PriceDefinition(
        "OPEN",
        "Open",
        "Opening quote on the instrument day.",
        "open",
        "market_open",
        attrgetter("open"),
    ),
    "HIGH": PriceDefinition(
        "HIGH",
        "High",
        "Daily high, known at the end of the session.",
        "high",
        "market_close",
        attrgetter("high"),
    ),
    "LOW": PriceDefinition(
        "LOW",
        "Low",
        "Daily low, known at the end of the session.",
        "low",
        "market_close",
        attrgetter("low"),
    ),
    "CLOSE": PriceDefinition(
        "CLOSE",
        "Close",
        "Closing quote on the instrument day.",
        "close",
        "market_close",
        attrgetter("close"),
    ),
}
