"""Transport-neutral request, result and diagnostics for this Case."""

from dataclasses import dataclass
from datetime import date
from typing import Literal

type Product = Literal["IF", "IH", "IC", "IM"]
type PriceType = Literal["open", "high", "low", "close", "settle"]
type FailureKind = Literal[
    "invalid_request", "invalid_bin_width", "coverage_insufficient", "upstream_unavailable",
]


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
    product: Product = "IM"
    price_type: PriceType = "close"
    bin_width_pp: float = 1.0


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
class StatisticsFailure:
    method: Literal["mean", "quantile", "population_variance", "interval_count"]
    detail: str


@dataclass(frozen=True, slots=True)
class CombinationResult:
    id: str
    name: str
    start_date: date | None
    end_date: date | None
    min_dte: int | None
    max_dte: int | None
    effective_window: Window | None
    sample_count: int
    status: Literal["ok", "empty", "statistics_failed"]
    descriptive: Descriptive | None
    histogram: tuple[HistogramBin, ...] | None
    failure: StatisticsFailure | None


@dataclass(frozen=True, slots=True)
class AnnualizedBasisDistributionResult:
    product: Product
    price_type: PriceType
    bin_width_pp: float
    bin_width_ratio: float
    histogram_edges: tuple[float, ...]
    coverage: Coverage
    combinations: tuple[CombinationResult, ...]
    annualization_days: Literal[365]
    rate_unit: Literal["decimal_ratio"]
    variance_unit: Literal["decimal_ratio_squared"]


class AnnualizedBasisDistributionError(Exception):
    def __init__(
        self, kind: FailureKind, detail: str,
        param: str | None = None, coverage: Coverage | None = None,
    ) -> None:
        self.kind = kind
        self.detail = detail
        self.param = param
        self.coverage = coverage
        super().__init__(detail)
