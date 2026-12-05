"""Option Trade Return public semantic request and result values."""

from dataclasses import dataclass
from datetime import date
from typing import Literal

from market_research_v2.execution import Axis
from market_statistics import IntervalCountResult

type FailureKind = Literal[
    "invalid_request",
    "resource_limit_exceeded",
    "coverage_insufficient",
    "upstream_unavailable",
    "calculation_failed",
]
type CandidateStatus = Literal[
    "completed",
    "rank_unavailable",
    "entry_ineligible",
    "not_expired",
    "missing_data",
    "pre_listing",
    "calculation_failed",
]
type CombinationStatus = Literal["success", "empty", "failed"]

CASE_ID: Literal["equity_index_options.trade_return"] = "equity_index_options.trade_return"
MAX_TRACE_REFERENCES = 100_000


@dataclass(frozen=True, slots=True, kw_only=True)
class FixedParameters:
    product_code: str
    entry_start_date: date
    entry_end_date: date
    observation_end_date: date
    entry_rule: str = "UNCONDITIONAL"
    exit_rule: str = "AT_EXPIRY"


@dataclass(frozen=True, slots=True, kw_only=True)
class TradeReturnRequest(FixedParameters):
    call_put: str
    expiry_slot: str
    strike_rank: str


@dataclass(frozen=True, slots=True, kw_only=True)
class TradeReturnPlan(FixedParameters):
    axes: tuple[Axis, ...] | None = None


@dataclass(frozen=True, slots=True)
class ProductMetadata:
    product_code: str
    underlying_index_code: str
    listing_date: date
    settlement_readiness: Literal["verified", "DATA_READINESS_NOT_VERIFIED"]


@dataclass(frozen=True, slots=True)
class TradeReturnMetadata:
    case_id: Literal["equity_index_options.trade_return"]
    products: tuple[ProductMetadata, ...]
    call_put: tuple[str, ...]
    expiry_slots: tuple[str, ...]
    strike_rank_kinds: tuple[str, ...]
    entry_rules: tuple[str, ...]
    exit_rules: tuple[str, ...]
    default_axes: tuple[Axis, ...]
    max_combinations: int
    max_trace_references: int
    beijing_current_date: date


@dataclass(frozen=True, slots=True)
class SourceCoverage:
    dataset: str
    view: str
    export_schema_version: int
    scope: tuple[str, ...]
    start_date: date
    end_date: date
    requested_units: int | None = None
    successful_units: int | None = None
    missing_units: int | None = None
    pending_units: int | None = None
    failed_units: int | None = None
    complete: bool | None = None


@dataclass(frozen=True, slots=True)
class TradeReturnFailure:
    kind: FailureKind
    detail: str
    param: str | None = None
    stage: str | None = None


class TradeReturnError(ValueError):
    def __init__(
        self, failure: TradeReturnFailure, coverage: tuple[SourceCoverage, ...] = ()
    ) -> None:
        super().__init__(failure.detail)
        self.failure = failure
        self.coverage = coverage


@dataclass(frozen=True, slots=True)
class EntryObservation:
    product_code: str
    underlying_index_code: str
    contract_code: str
    entry_date: date
    call_put: str
    expiry_slot: str
    strike_rank: str
    settlement_month: str
    strike: float
    expiry: date
    delist_date: date
    last_exercise_date: date
    underlying_close: float
    entry_premium: float
    entry_dte: int
    moneyness: float
    contract_multiplier: float
    volume: float


@dataclass(frozen=True, slots=True)
class ExitResult:
    exit_date: date
    exit_value: float
    holding_calendar_days: int
    holding_trading_days: int
    exit_reason: Literal["AT_EXPIRY"] = "AT_EXPIRY"
    exit_price_basis: Literal["final_trading_day_option_settle"] = "final_trading_day_option_settle"


@dataclass(frozen=True, slots=True)
class ReturnMetrics:
    pnl_points: float
    pnl_amount: float
    premium_return: float
    notional_return: float
    premium_cost_rate: float
    exit_value_rate: float


@dataclass(frozen=True, slots=True)
class TradeOutcome:
    entry: EntryObservation
    exit: ExitResult
    returns: ReturnMetrics
    exit_rule: Literal["AT_EXPIRY"] = "AT_EXPIRY"


@dataclass(frozen=True, slots=True)
class Candidate:
    entry_date: date
    status: CandidateStatus
    reason: str | None = None
    contract_code: str | None = None
    sample_index: int | None = None
    entry: EntryObservation | None = None


@dataclass(frozen=True, slots=True)
class Accounting:
    candidate_days: int
    completed: int
    rank_unavailable: int
    entry_ineligible: int
    not_expired: int
    missing_data: int
    pre_listing: int
    calculation_failed: int
    first_completed_entry: date | None
    last_completed_entry: date | None


@dataclass(frozen=True, slots=True)
class SeriesSummary:
    sample_count: int
    unit: str
    mean: float
    median: float
    population_std_dev: float
    p5: float
    p25: float
    p50: float
    p75: float
    p95: float
    p99: float


@dataclass(frozen=True, slots=True)
class TradeStatistics:
    premium_cost_rate: SeriesSummary
    exit_value_rate: SeriesSummary
    notional_return: SeriesSummary
    premium_return: SeriesSummary
    moneyness: SeriesSummary
    entry_dte: SeriesSummary
    mean_entry_premium_points: float
    mean_exit_value_points: float
    win_rate: float
    total_loss_rate: float
    notional_distribution: IntervalCountResult
    premium_distribution: IntervalCountResult


@dataclass(frozen=True, slots=True)
class CombinationResult:
    combination_id: int
    parameters: TradeReturnRequest
    applied_parameters: TradeReturnRequest | None
    status: CombinationStatus
    failure: TradeReturnFailure | None = None
    accounting: Accounting | None = None
    candidates: tuple[Candidate, ...] = ()
    statistics: TradeStatistics | None = None
    benchmark: Literal["same_combination_statistics"] | None = None


@dataclass(frozen=True, slots=True)
class TradeReturnResult:
    case_id: Literal["equity_index_options.trade_return"]
    request: TradeReturnRequest | TradeReturnPlan
    execution_date: date
    combinations: tuple[CombinationResult, ...]
    samples: tuple[TradeOutcome, ...]
    sources: tuple[SourceCoverage, ...]
