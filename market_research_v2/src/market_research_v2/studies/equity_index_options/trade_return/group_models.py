"""Request and result types for peer-group option trade return computation."""

import datetime as dt
from dataclasses import dataclass
from datetime import date
from typing import ClassVar, Literal

from .analysis_models import (
    Comparison,
    GroupAnalysis,
    MoneynessBin,
    MoneynessGrouping,
    PairedAnalysis,
)
from .models import CASE_ID, ReturnMetrics, SourceCoverage, TradeReturnFailure

type PriceId = Literal["OPEN", "HIGH", "LOW", "CLOSE"]
type Bounds = tuple[float, float]
type GroupStatus = Literal["success", "empty", "partial", "failed"]
type TradeStatus = Literal["completed", "unfinished", "failed"]


@dataclass(frozen=True, slots=True)
class UnderlyingReturnRange:
    id: ClassVar[str] = "UNDERLYING_RETURN_RANGE"
    lookback_trading_days: int
    bounds: Bounds


@dataclass(frozen=True, slots=True)
class DteAtMost:
    id: ClassVar[str] = "DTE_AT_MOST"
    max_dte: int


@dataclass(frozen=True, slots=True)
class DteCrossBelow:
    id: ClassVar[str] = "DTE_CROSS_BELOW"
    target_dte: int


@dataclass(frozen=True, slots=True, kw_only=True)
class ResearchGroup:
    group_id: str
    name: str
    call_put: Literal["CALL", "PUT"]
    dte_range: tuple[int, int]
    moneyness_range: Bounds | Literal["UNLIMITED"]
    premium_cost_range: Bounds | Literal["UNLIMITED"]
    entry_conditions: tuple[UnderlyingReturnRange | DteCrossBelow, ...] = ()
    exit_condition: DteAtMost | Literal["AT_EXPIRY"] = "AT_EXPIRY"
    entry_price: PriceId = "CLOSE"
    active_exit_price: PriceId = "CLOSE"


@dataclass(frozen=True, slots=True)
class RejectedGroup:
    group_id: str
    name: str | None
    failure: TradeReturnFailure


@dataclass(frozen=True, slots=True, kw_only=True)
class ResearchRequest:
    product_code: str
    entry_start_date: date
    entry_end_date: date
    observation_end_date: date
    groups: tuple[ResearchGroup | RejectedGroup, ...]
    comparison: Comparison | None = None
    grouping: MoneynessGrouping | None = None


@dataclass(frozen=True, slots=True)
class FactReference:
    dataset: str
    view: str
    export_schema_version: int
    instrument: str
    date: date
    field: str


@dataclass(frozen=True, slots=True)
class DailyCoverage:
    dataset: str
    scope: str
    date: date
    status: Literal["available", "proven_empty", "missing", "upstream_unavailable"]


@dataclass(frozen=True, slots=True)
class PriceResult:
    basis: PriceId | Literal["FINAL_SETTLEMENT"]
    fact: FactReference | None
    date: date
    known_at: Literal["market_open", "market_close", "settlement_publication"]
    value: float | None
    problem: str | None = None
    unit: Literal["index_points"] = "index_points"


@dataclass(frozen=True, slots=True)
class TradeCoordinate:
    group_id: str
    product_code: str
    contract_code: str
    entry_date: date


@dataclass(frozen=True, slots=True)
class GroupEntry:
    coordinate: TradeCoordinate
    call_put: str
    strike: float
    expiry: date
    dte: int
    moneyness: float
    underlying_close: float
    underlying_fact: FactReference
    contract_multiplier: float
    price: PriceResult
    volume_fact: FactReference
    condition_facts: tuple[FactReference, ...]


@dataclass(frozen=True, slots=True)
class GroupTrade:
    entry: GroupEntry
    status: TradeStatus
    exit_date: date | None = None
    exit_reason: str | None = None
    exit_price: PriceResult | None = None
    holding_calendar_days: int | None = None
    holding_trading_days: int | None = None
    returns: ReturnMetrics | None = None
    exit_volume_fact: FactReference | None = None


@dataclass(frozen=True, slots=True)
class GroupDiagnostic:
    stage: str
    reason: str
    date: date
    contract_code: str | None = None
    entry_date: dt.date | None = None
    condition_id: str | None = None
    fact: FactReference | None = None


@dataclass(frozen=True, slots=True)
class GroupAccounting:
    known_candidates: int
    candidate_count: int | None
    entry_excluded: int
    entry_failed: int
    qualified: int
    completed: int
    unfinished: int
    exit_or_compute_failed: int
    exclusion_reasons: tuple[tuple[str, int], ...]


@dataclass(frozen=True, slots=True)
class GroupResult:
    group: ResearchGroup | RejectedGroup
    status: GroupStatus
    accounting: GroupAccounting | None = None
    trades: tuple[GroupTrade, ...] = ()
    coverage: tuple[DailyCoverage, ...] = ()
    proven_entry_dates: tuple[date, ...] = ()
    empty_entry_dates: tuple[date, ...] = ()
    unknown_entry_dates: tuple[date, ...] = ()
    diagnostics: tuple[GroupDiagnostic, ...] = ()
    failure: TradeReturnFailure | None = None
    analysis: GroupAnalysis | None = None
    moneyness_bins: tuple[MoneynessBin, ...] = ()


ASSUMPTIONS = (
    "Daily long-option returns before fees, equally weighted per completed trade.",
    "Entry index Close and volume are end-of-day facts. Same-day Open is hypothetical.",
    "Same-day Close signal and Close valuation are idealized; High and Low are hypothetical.",
    "Volume establishes sample eligibility after the fact.",
)


@dataclass(frozen=True, slots=True)
class ExecutionTimings:
    preparation_seconds: float = 0.0
    screening_seconds: float = 0.0
    exit_matching_seconds: float = 0.0
    returns_seconds: float = 0.0
    analysis_seconds: float = 0.0


@dataclass(frozen=True, slots=True)
class ResearchResult:
    request: ResearchRequest
    shanghai_execution_date: date
    groups: tuple[GroupResult, ...]
    exports: tuple[SourceCoverage, ...] = ()
    comparison: PairedAnalysis | None = None
    case_id: Literal["equity_index_options.trade_return"] = CASE_ID
    assumptions: tuple[str, ...] = ASSUMPTIONS
    timings: ExecutionTimings = ExecutionTimings()
