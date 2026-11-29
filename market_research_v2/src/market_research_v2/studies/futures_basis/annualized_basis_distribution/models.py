"""Transport-neutral request, result and diagnostics for this Case."""

from dataclasses import dataclass
from datetime import date
from enum import Enum
from typing import Literal

type Product = Literal["IF", "IH", "IC", "IM"]
type PriceType = Literal["open", "high", "low", "close", "settle"]
type ChartMode = Literal["histogram", "kde"]
type CalendarStatus = Literal["available", "coverage_insufficient", "upstream_unavailable"]
type DataStage = Literal["calendar", "futures", "index"]
type Selection = Literal["retained", "lower_excluded", "upper_excluded"]
type FailureKind = Literal[
    "invalid_request", "invalid_bin_width", "coverage_insufficient", "upstream_unavailable",
    "resource_limit_exceeded", "calculation_failed",
]


class MissingParameter(Enum):
    VALUE = "missing"


@dataclass(frozen=True, slots=True)
class Defaults:
    product: Product = "IM"
    price_type: PriceType = "close"
    chart_mode: ChartMode = "histogram"
    bin_width_pp: float = 1.0
    bandwidth_pp: float = 1.0
    lower_tail_exclusion_pct: float = 0.0
    upper_tail_exclusion_pct: float = 0.0
    min_dte: int = 4
    max_dte: int | None = None


@dataclass(frozen=True, slots=True)
class Constraints:
    chart_modes: tuple[ChartMode, ...] = ("histogram", "kde")
    min_bin_width_pp_exclusive: float = 0.0
    min_bandwidth_pp_exclusive: float = 0.0
    min_tail_exclusion_pct: float = 0.0
    max_tail_sum_pct_exclusive: float = 100.0
    min_dte: int = 0
    min_combinations: int = 1
    max_combinations: int = 32
    max_histogram_bins: int = 1_000
    max_observations: int = 50_000
    max_sample_references: int = 100_000


@dataclass(frozen=True, slots=True)
class ProductMetadata:
    product: Product
    listing_date: date


@dataclass(frozen=True, slots=True)
class AnnualizedBasisDistributionMetadata:
    products: tuple[ProductMetadata, ...]
    price_types: tuple[PriceType, ...]
    defaults: Defaults
    constraints: Constraints
    beijing_current_date: date
    previous_cffex_trading_day: date | None
    calendar_status: CalendarStatus


@dataclass(frozen=True, slots=True)
class Combination:
    id: str
    name: str
    start_date: date | None = None
    end_date: date | None = None
    min_dte: int | None = None
    max_dte: int | None = None


@dataclass(frozen=True, slots=True)
class AnnualizedBasisDistributionRequest:
    combinations: tuple[Combination, ...]
    product: Product = Defaults().product
    price_type: PriceType = Defaults().price_type
    bin_width_pp: float | MissingParameter = MissingParameter.VALUE
    chart_mode: ChartMode = Defaults().chart_mode
    bandwidth_pp: float | MissingParameter = MissingParameter.VALUE
    lower_tail_exclusion_pct: float = Defaults().lower_tail_exclusion_pct
    upper_tail_exclusion_pct: float = Defaults().upper_tail_exclusion_pct


@dataclass(frozen=True, slots=True)
class Window:
    start_date: date
    end_date: date


@dataclass(frozen=True, slots=True)
class WindowCoverage(Window):
    requested_units: int
    successful_units: int
    missing_units: int
    pending_units: int
    failed_units: int
    complete: bool


@dataclass(frozen=True, slots=True)
class IndexCoverage(WindowCoverage):
    index_code: str


@dataclass(frozen=True, slots=True)
class Exclusions:
    outside_lifecycle: int = 0
    nonpositive_dte: int = 0
    invalid_futures_price: int = 0
    invalid_index_price: int = 0
    nonfinite_rate: int = 0


@dataclass(frozen=True, slots=True)
class Coverage:
    futures: tuple[WindowCoverage, ...]
    index: tuple[IndexCoverage, ...]
    observation_window: Window | None
    exclusions: Exclusions
    calendar: WindowCoverage | None = None


@dataclass(frozen=True, slots=True)
class Descriptive:
    mean: float
    variance: float
    standard_deviation: float
    min: float
    max: float
    p5: float
    p10: float
    p25: float
    p50: float
    p75: float
    p90: float
    p95: float


@dataclass(frozen=True, slots=True)
class HistogramBin:
    count: int
    frequency: float


@dataclass(frozen=True, slots=True)
class Observation:
    contract_code: str
    underlying_index_code: str
    trade_date: date
    delist_date: date
    dte: int
    futures_price: float
    index_reference_price: float
    basis: float
    basis_rate: float
    annualized_basis_rate: float

    @property
    def identity(self) -> tuple[str, date]:
        return self.contract_code, self.trade_date


@dataclass(frozen=True, slots=True)
class SampleReference:
    observation_index: int
    selection: Selection
    bin_index: int | None


@dataclass(frozen=True, slots=True)
class DTERange:
    min: int
    max: int


@dataclass(frozen=True, slots=True)
class RateRange:
    min: float
    max: float


@dataclass(frozen=True, slots=True)
class StatisticsFailure:
    method: Literal["mean", "quantile", "population_variance", "interval_count", "gaussian_kde"]
    detail: str


@dataclass(frozen=True, slots=True)
class CombinationResult:
    id: str
    name: str
    start_date: date | None
    end_date: date | None
    min_dte: int | None
    max_dte: int | None
    effective_window: Window
    observed_dte_range: DTERange | None
    original_sample_count: int
    sample_count: int
    lower_excluded_count: int
    upper_excluded_count: int
    lower_excluded_pct: float | None
    upper_excluded_pct: float | None
    effective_rate_range: RateRange | None
    sample_references: tuple[SampleReference, ...]
    status: Literal["ok", "empty", "statistics_failed"]
    descriptive: Descriptive | None
    histogram: tuple[HistogramBin, ...] | None
    kde_density: tuple[float, ...] | None
    failure: StatisticsFailure | None


@dataclass(frozen=True, slots=True)
class DistributionResult:
    product: Product
    price_type: PriceType
    execution_date: date
    lower_tail_exclusion_pct: float
    upper_tail_exclusion_pct: float
    coverage: Coverage
    observations: tuple[Observation, ...]
    combinations: tuple[CombinationResult, ...]
    annualization_days: Literal[365]
    rate_unit: Literal["decimal_ratio"]
    variance_unit: Literal["decimal_ratio_squared"]


@dataclass(frozen=True, slots=True)
class HistogramResult(DistributionResult):
    chart_mode: Literal["histogram"]
    bin_width_pp: float
    bin_width_ratio: float
    histogram_edges: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class KDEResult(DistributionResult):
    chart_mode: Literal["kde"]
    bandwidth_pp: float
    bandwidth_ratio: float
    kde_grid: tuple[float, ...]
    density_unit: Literal["inverse_decimal_ratio"]
    kde_resolution_limited: bool


type AnnualizedBasisDistributionResult = HistogramResult | KDEResult


class AnnualizedBasisDistributionError(Exception):
    def __init__(
        self, kind: FailureKind, detail: str,
        param: str | None = None, coverage: Coverage | None = None,
        *, combination_id: str | None = None, stage: DataStage | None = None,
    ) -> None:
        self.kind = kind
        self.detail = detail
        self.param = param
        self.coverage = coverage
        self.combination_id = combination_id
        self.stage = stage
        super().__init__(detail)
