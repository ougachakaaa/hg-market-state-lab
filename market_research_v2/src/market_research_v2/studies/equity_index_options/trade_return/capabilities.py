"""Executable conditions and prices defined by Option Trade Return."""

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from math import isfinite
from operator import attrgetter
from typing import Literal

from data_lake.datasets.tushare_equity_index_options import OptionsDailyRow

from .group_models import ASSUMPTIONS, Bounds, DteAtMost, FactReference, PriceId, PriceResult
from .limits import LIMITS, ResourceLimits
from .models import CASE_ID, ProductMetadata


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
class ParameterDescription:
    name: str
    kind: Literal["integer", "number", "number_range"]
    unit: str
    required: bool = True
    minimum: int | float | None = None
    maximum: int | float | None = None
    inclusive_ordered_bounds: bool = False


@dataclass(frozen=True, slots=True)
class ConditionDescription:
    id: str
    name: str
    description: str
    position: Literal["entry", "exit"]
    parameters: tuple[ParameterDescription, ...]
    dependencies: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ConditionDefinition[Value, Parameters]:
    description: ConditionDescription
    evaluate: Callable[[Value, Parameters], Signal]


LOOKBACK = ParameterDescription(
    "lookback_trading_days",
    "integer",
    "trading_days",
    minimum=1,
)
RETURN_BOUNDS = ParameterDescription(
    "bounds",
    "number_range",
    "ratio",
    minimum=-1,
    inclusive_ordered_bounds=True,
)
MAX_DTE = ParameterDescription("max_dte", "integer", "calendar_days", minimum=0)
TARGET_DTE = ParameterDescription("target_dte", "integer", "calendar_days", minimum=1)
AT_EXPIRY = ConditionDescription(
    "AT_EXPIRY",
    "At expiry",
    "Use verified formal settlement on the last trading day.",
    "exit",
    (),
    ("CFFEX Calendar", "verified final settlement"),
)
DEFAULT_PRICE: Literal["CLOSE"] = "CLOSE"

UNDERLYING_RETURN = ConditionDefinition(
    ConditionDescription(
        "UNDERLYING_RETURN_RANGE",
        "Underlying cumulative return",
        "Current Close divided by the Close N CFFEX trading days earlier, minus one.",
        "entry",
        (LOOKBACK, RETURN_BOUNDS),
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
        (MAX_DTE,),
        ("CFFEX Calendar", "validated Instrument expiry"),
    ),
    dte_signal,
)

DTE_CROSSING = ConditionDescription(
    "DTE_CROSS_BELOW",
    "DTE 首次向下穿越阈值",
    "Previous CFFEX open day above the threshold and current day at or below it.",
    "entry",
    (TARGET_DTE,),
    ("CFFEX Calendar", "validated Instrument expiry"),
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


@dataclass(frozen=True, slots=True)
class PriceDescription:
    id: PriceId
    name: str
    description: str
    fact_field: str
    known_at: Literal["market_open", "market_close"]
    positions: tuple[Literal["entry", "active_exit"], ...] = ("entry", "active_exit")
    parameters: tuple[ParameterDescription, ...] = ()


@dataclass(frozen=True, slots=True)
class ResearchMetadata:
    products: tuple[ProductMetadata, ...]
    conditions: tuple[ConditionDescription, ...]
    price_functions: tuple[PriceDescription, ...]
    limits: ResourceLimits = LIMITS
    case_id: Literal["equity_index_options.trade_return"] = CASE_ID
    default_entry_price: PriceId = DEFAULT_PRICE
    default_active_exit_price: PriceId = DEFAULT_PRICE
    default_exit_condition: Literal["AT_EXPIRY"] = "AT_EXPIRY"
    frequency: Literal["daily"] = "daily"
    position: Literal["long"] = "long"
    weight: Literal["per_completed_trade"] = "per_completed_trade"
    call_put: tuple[Literal["CALL", "PUT"], ...] = ("CALL", "PUT")
    window_rule: str = (
        "entry_start_date <= entry_end_date <= observation_end_date <= Shanghai today"
    )
    assumptions: tuple[str, ...] = ASSUMPTIONS


def get_metadata() -> ResearchMetadata:
    from .data import PRODUCTS

    return ResearchMetadata(
        tuple(PRODUCTS.values()),
        (UNDERLYING_RETURN.description, DTE_CROSSING, DTE_THRESHOLD.description, AT_EXPIRY),
        tuple(
            PriceDescription(p.id, p.name, p.description, p.field, p.known_at)
            for p in PRICES.values()
        ),
    )
