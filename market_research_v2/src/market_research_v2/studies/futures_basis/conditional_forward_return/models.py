"""Single execution request, result and diagnostics."""

from dataclasses import dataclass
from datetime import date
from enum import Enum
from typing import Literal

type Product = Literal["IF", "IH", "IC", "IM"]
type Stage = Literal["calendar", "futures", "index"]
type Failure = Literal[
    "invalid_request",
    "resource_limit_exceeded",
    "coverage_insufficient",
    "upstream_unavailable",
    "calculation_failed",
]
type EntryExclusion = Literal[
    "outside_lifecycle",
    "nonpositive_dte",
    "invalid_futures_price",
    "index_unavailable",
    "invalid_index_price",
]
type ForwardExclusion = Literal[
    "horizon_not_observable",
    "terminal_beyond_lifecycle",
    "invalid_terminal_price",
    "terminal_index_unavailable",
]

type CalendarStatus = Literal["available", "coverage_insufficient", "upstream_unavailable"]
type ExcessReason = Literal[
    "conditional_empty",
    "conditional_statistics_failed",
    "benchmark_empty",
    "benchmark_statistics_failed",
]
type StatisticsMethod = Literal["mean", "population_variance", "quantile"]

type ChartMode = Literal["histogram", "kde"]

DEFAULT_CHART_MODE: ChartMode = "histogram"
DEFAULT_BIN_WIDTH_PP = 1.0
DEFAULT_BANDWIDTH_PP = 1.0
MAX_HISTOGRAM_BINS = 1_000
MAX_TOTAL_HISTOGRAM_BINS = 3_000
MAX_KDE_GRID_POINTS = 513
MAX_KDE_CONTRIBUTIONS = 51_300_000
MAX_SAMPLES = 50_000
MAX_HORIZON = 250
ANNUALIZATION_DAYS = 365


class MissingChartParameter(Enum):
    OMITTED = "omitted"


@dataclass(frozen=True)
class ChartConfig:
    chart_mode: ChartMode
    bin_width_pp: float | MissingChartParameter = MissingChartParameter.OMITTED
    bandwidth_pp: float | MissingChartParameter = MissingChartParameter.OMITTED


@dataclass(frozen=True)
class ForwardReturnRequest:
    basis_lower_pp: float
    basis_upper_pp: float
    forward_horizon: int
    product: Product = "IM"
    start_date: date | None = None
    end_date: date | None = None
    min_dte: int | None = None
    max_dte: int | None = None
    chart: ChartConfig | None = None


@dataclass(frozen=True)
class Window:
    start_date: date
    end_date: date


@dataclass(frozen=True)
class WindowCoverage:
    window: Window | None = None
    status: Literal["not_requested", "complete", "incomplete", "unavailable"] = "not_requested"
    requested_units: int | None = None
    successful_units: int | None = None
    missing_units: int | None = None
    pending_units: int | None = None
    failed_units: int | None = None
    complete: bool | None = None
    index_code: str | None = None


@dataclass(frozen=True)
class Coverage:
    calendar: tuple[WindowCoverage, ...] = ()
    futures: WindowCoverage = WindowCoverage()
    index: WindowCoverage = WindowCoverage()


class ForwardReturnError(Exception):
    def __init__(
        self,
        kind: Failure,
        detail: str,
        *,
        param: str | None = None,
        stage: Stage | None = None,
        coverage: Coverage | None = None,
    ) -> None:
        super().__init__(detail)
        self.kind = kind
        self.detail = detail
        self.param = param
        self.stage = stage
        self.coverage = coverage


@dataclass(frozen=True)
class ForwardReturnMetadata:
    listing_dates: dict[Product, date]
    default_product: Product
    beijing_current_date: date
    observation_upper_bound: date | None
    calendar_status: CalendarStatus
    min_forward_horizon: int = 1
    max_forward_horizon: int = MAX_HORIZON
    min_dte: int = 0
    max_samples: int = MAX_SAMPLES
    traversable_dimensions: tuple[Literal["basis_range", "forward_horizon"], ...] = (
        "basis_range",
        "forward_horizon",
    )
    default_start_date: Literal["listing_date"] = "listing_date"
    default_end_date: Literal["observation_upper_bound"] = "observation_upper_bound"
    basis_bounds_inclusive: bool = True
    dte_bounds_inclusive: bool = True
    chart_modes: tuple[ChartMode, ...] = ("histogram", "kde")
    default_chart_mode: ChartMode = DEFAULT_CHART_MODE
    default_bin_width_pp: float = DEFAULT_BIN_WIDTH_PP
    default_bandwidth_pp: float = DEFAULT_BANDWIDTH_PP
    max_histogram_bins_per_dimension: int = MAX_HISTOGRAM_BINS
    max_total_histogram_bins: int = MAX_TOTAL_HISTOGRAM_BINS
    max_kde_grid_points: int = MAX_KDE_GRID_POINTS
    max_kde_contributions: int = MAX_KDE_CONTRIBUTIONS


@dataclass(frozen=True)
class Returns:
    futures_return: float
    basis_contribution: float
    index_contribution: float
    index_return: float


@dataclass(frozen=True)
class SampleTrace:
    contract_code: str
    underlying_index_code: str
    entry_trade_date: date
    delist_date: date
    entry_dte: int
    futures_close: float
    index_close: float
    basis: float
    basis_rate: float
    annualized_basis_rate: float
    conditional_member: bool
    forward_status: Literal["retained"] | ForwardExclusion
    terminal_trade_date: date | None = None
    terminal_futures_close: float | None = None
    terminal_index_close: float | None = None
    terminal_basis: float | None = None
    returns: Returns | None = None


@dataclass(frozen=True)
class Summary:
    mean: float
    median: float
    variance: float
    standard_deviation: float
    min: float
    max: float
    p5: float
    p25: float
    p75: float
    p95: float
    positive_ratio: float


@dataclass(frozen=True)
class SeriesStatistics:
    futures_return: Summary
    basis_contribution: Summary
    index_contribution: Summary
    index_return: Summary


@dataclass(frozen=True)
class Composition:
    min_dte: int | None
    median_dte: float | None
    max_dte: int | None
    entry_date_span: Window | None
    entry_count_by_year: dict[int, int]


@dataclass(frozen=True)
class StatisticsFailure:
    method: StatisticsMethod
    detail: str


@dataclass(frozen=True)
class Group:
    entry_qualified_count: int
    basis_rejected_count: int | None
    forward_exclusions: dict[ForwardExclusion, int]
    forward_excluded_count: int
    sample_count: int
    distinct_entry_date_count: int
    distinct_qualified_entry_date_count: int
    entry_date_coverage: float | None
    forward_sample_coverage: float | None
    entry_composition: Composition
    retained_composition: Composition
    status: Literal["ok", "empty", "statistics_failed"]
    statistics: SeriesStatistics | None
    statistics_failure: StatisticsFailure | None


@dataclass(frozen=True)
class BasisCondition:
    lower_pp: float
    upper_pp: float
    lower_ratio: float
    upper_ratio: float


@dataclass(frozen=True)
class DteBounds:
    min_dte: int | None
    max_dte: int | None


@dataclass(frozen=True)
class HistogramBin:
    count: int
    frequency: float


@dataclass(frozen=True)
class ChartFailure:
    kind: Literal["domain_unavailable", "calculation_failed"]
    detail: str


@dataclass(frozen=True)
class ChartGroup:
    status: Literal["ok", "empty", "chart_failed"]
    histogram: tuple[HistogramBin, ...] | None = None
    kde_density: tuple[float, ...] | None = None
    failure: ChartFailure | None = None


@dataclass(frozen=True)
class DimensionDistribution:
    conditional: ChartGroup
    benchmark: ChartGroup
    histogram_edges: tuple[float, ...] | None = None
    kde_grid: tuple[float, ...] | None = None
    bin_index_by_trace: tuple[int | None, ...] | None = None
    kde_resolution_limited: bool = False


@dataclass(frozen=True)
class DistributionDimensions:
    futures_return: DimensionDistribution
    basis_contribution: DimensionDistribution
    index_contribution: DimensionDistribution


@dataclass(frozen=True)
class ForwardDistribution:
    chart_mode: ChartMode
    dimensions: DistributionDimensions
    bin_width_pp: float | None = None
    bin_width_ratio: float | None = None
    bandwidth_pp: float | None = None
    bandwidth_ratio: float | None = None
    density_unit: Literal["inverse_decimal_ratio"] | None = None


@dataclass(frozen=True)
class ForwardReturnResult:
    product: Product
    execution_date: date
    entry_window: Window
    observation_upper_bound: date | None
    required_observation_window: Window | None
    forward_horizon: int
    basis_condition: BasisCondition
    dte_bounds: DteBounds
    coverage: Coverage
    candidate_count: int
    entry_exclusions: dict[EntryExclusion, int]
    admissible_count: int
    dte_excluded_count: int
    dte_included_count: int
    cffex_open_date_count: int
    conditional: Group
    benchmark: Group
    excess: Returns | None
    unavailable_reason: ExcessReason | None
    trace: tuple[SampleTrace, ...]
    series_units: dict[str, str]
    variance_units: dict[str, str]
    annualization_days: int = ANNUALIZATION_DAYS
    rate_unit: Literal["decimal_ratio"] = "decimal_ratio"
    horizon_unit: Literal["cffex_trading_day"] = "cffex_trading_day"
    distribution: ForwardDistribution | None = None
