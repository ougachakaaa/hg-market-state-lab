"""Public analysis results for peer option return groups."""

from dataclasses import dataclass
from datetime import date
from typing import Literal

from market_statistics import IntervalCountResult


@dataclass(frozen=True, slots=True)
class SeriesSummary:
    sample_count: int
    unit: str
    mean: float
    median: float
    population_standard_deviation: float
    p5: float
    p25: float
    p50: float
    p75: float
    p95: float
    p99: float


type Metric = Literal[
    "pnl_points",
    "pnl_amount",
    "notional_return",
    "premium_return",
    "premium_cost_rate",
    "exit_value_rate",
    "entry_dte",
    "entry_moneyness",
    "holding_calendar_days",
    "holding_trading_days",
    "entry_premium_points",
    "exit_value_points",
]


@dataclass(frozen=True, slots=True)
class MetricAnalysis:
    metric: Metric
    unit: str
    summary: SeriesSummary | None
    distribution: IntervalCountResult | None
    unavailable: tuple[Literal["summary", "distribution"], ...] = ()


@dataclass(frozen=True, slots=True)
class GroupAnalysis:
    sample_count: int
    incomplete_coverage: bool
    unavailable_reason: Literal["empty", "unfinished", "failed"] | None
    entry_date_count: int
    contract_count: int
    entry_dates: tuple[date, date] | None
    exit_dates: tuple[date, date] | None
    win_rate: float | None
    zero_return_rate: float | None
    full_loss_rate: float | None
    metrics: tuple[MetricAnalysis, ...]


@dataclass(frozen=True, slots=True)
class Comparison:
    left_group_id: str
    right_group_id: str


@dataclass(frozen=True, slots=True)
class PairedAnalysis:
    comparison: Comparison
    interpretation: Literal["exit_condition", "research_definition"]
    left_completed: int
    right_completed: int
    common_completed: int
    incomplete_coverage: bool
    differences: tuple[MetricAnalysis, ...]


@dataclass(frozen=True, slots=True)
class MoneynessGrouping:
    dimension: Literal["entry_moneyness"] = "entry_moneyness"
    bin_width: float = 0.01


@dataclass(frozen=True, slots=True)
class MoneynessBin:
    lower: float
    upper: float
    sample_count: int
    entry_date_count: int
    contract_count: int
    win_rate: float
    full_loss_rate: float
    metrics: tuple[MetricAnalysis, ...]
    lower_inclusive: Literal[True] = True
    upper_inclusive: Literal[False] = False
