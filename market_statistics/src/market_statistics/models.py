"""Immutable public numerical carriers, with owned binary64 coordinates."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from ._validation import coordinates, increasing, unit
from .failures import InvalidSample, InvalidStatisticalSpec


@dataclass(frozen=True, slots=True, init=False)
class NumericSample:
    values: tuple[float, ...]
    unit: str

    def __init__(self, values: Sequence[int | float], unit: str) -> None:
        object.__setattr__(self, "values", coordinates(values, InvalidSample))
        object.__setattr__(self, "unit", unit)
        self._validate()

    def _validate(self) -> None:
        coordinates(self.values, InvalidSample)
        if type(self.values) is not tuple or any(type(value) is not float for value in self.values):
            raise InvalidSample("NumericSample must retain its owned binary64 tuple")
        unit(self.unit, InvalidSample)

    @property
    def sample_count(self) -> int:
        return len(self.values)


@dataclass(frozen=True, slots=True, init=False)
class QuantileSpec:
    points: tuple[float, ...]
    method: Literal["quantile"] = "quantile"

    def __init__(self, points: Sequence[int | float]) -> None:
        object.__setattr__(self, "method", "quantile")
        object.__setattr__(self, "points", coordinates(points, InvalidStatisticalSpec))
        self._validate()

    def _validate(self) -> None:
        if type(self.method) is not str or self.method != "quantile":
            raise InvalidStatisticalSpec("Unknown Quantile method tag")
        points = coordinates(self.points, InvalidStatisticalSpec)
        if type(self.points) is not tuple or any(type(point) is not float for point in self.points):
            raise InvalidStatisticalSpec("QuantileSpec must retain its owned binary64 tuple")
        increasing(points)
        if any(point < 0 or point > 1 for point in points):
            raise InvalidStatisticalSpec("Quantile points must lie in [0, 1]")


@dataclass(frozen=True, slots=True, init=False)
class IntervalCountSpec:
    edges: tuple[float, ...]
    unit: str
    method: Literal["interval_count"] = "interval_count"

    def __init__(self, edges: Sequence[int | float], unit: str) -> None:
        object.__setattr__(self, "method", "interval_count")
        object.__setattr__(self, "edges", coordinates(edges, InvalidStatisticalSpec, 2))
        object.__setattr__(self, "unit", unit)
        self._validate()

    def _validate(self) -> None:
        if type(self.method) is not str or self.method != "interval_count":
            raise InvalidStatisticalSpec("Unknown IntervalCount method tag")
        increasing(coordinates(self.edges, InvalidStatisticalSpec, 2))
        if type(self.edges) is not tuple or any(type(edge) is not float for edge in self.edges):
            raise InvalidStatisticalSpec("IntervalCountSpec must retain its owned binary64 tuple")
        unit(self.unit, InvalidStatisticalSpec)


@dataclass(frozen=True, slots=True)
class MeanSpec:
    method: Literal["mean"] = "mean"

    def _validate(self) -> None:
        if type(self.method) is not str or self.method != "mean":
            raise InvalidStatisticalSpec("Unknown Mean method tag")


@dataclass(frozen=True, slots=True)
class MeanResult:
    value: float
    sample_count: int
    unit: str
    method: Literal["mean"] = "mean"
    estimator: Literal["arithmetic_binary64_v1"] = "arithmetic_binary64_v1"


@dataclass(frozen=True, slots=True)
class PopulationVarianceSpec:
    method: Literal["population_variance"] = "population_variance"

    def _validate(self) -> None:
        if type(self.method) is not str or self.method != "population_variance":
            raise InvalidStatisticalSpec("Unknown PopulationVariance method tag")


@dataclass(frozen=True, slots=True)
class PopulationVarianceResult:
    variance: float
    standard_deviation: float
    sample_count: int
    unit: str
    method: Literal["population_variance"] = "population_variance"
    estimator: Literal["population_centered_binary64_v1"] = "population_centered_binary64_v1"


@dataclass(frozen=True, slots=True, init=False)
class EmpiricalPercentileSpec:
    queries: tuple[float, ...]
    unit: str
    method: Literal["empirical_percentile"] = "empirical_percentile"

    def __init__(self, queries: Sequence[int | float], unit: str) -> None:
        object.__setattr__(self, "method", "empirical_percentile")
        object.__setattr__(self, "queries", coordinates(queries, InvalidStatisticalSpec))
        object.__setattr__(self, "unit", unit)
        self._validate()

    def _validate(self) -> None:
        if type(self.method) is not str or self.method != "empirical_percentile":
            raise InvalidStatisticalSpec("Unknown EmpiricalPercentile method tag")
        coordinates(self.queries, InvalidStatisticalSpec)
        if type(self.queries) is not tuple or any(type(q) is not float for q in self.queries):
            raise InvalidStatisticalSpec(
                "EmpiricalPercentileSpec must retain its owned binary64 tuple"
            )
        unit(self.unit, InvalidStatisticalSpec)


@dataclass(frozen=True, slots=True)
class EmpiricalPercentileQueryResult:
    query: float
    less_count: int
    equal_count: int
    greater_count: int
    percentile: float


@dataclass(frozen=True, slots=True)
class EmpiricalPercentileResult:
    query_results: tuple[EmpiricalPercentileQueryResult, ...]
    sample_count: int
    unit: str
    method: Literal["empirical_percentile"] = "empirical_percentile"
    estimator: Literal["midrank_v1"] = "midrank_v1"


@dataclass(frozen=True, slots=True, init=False)
class GaussianKDESpec:
    bandwidth: float
    grid: tuple[float, ...]
    unit: str
    method: Literal["gaussian_kde"] = "gaussian_kde"

    def __init__(self, bandwidth: int | float, grid: Sequence[int | float], unit: str) -> None:
        object.__setattr__(self, "method", "gaussian_kde")
        object.__setattr__(self, "bandwidth", coordinates((bandwidth,), InvalidStatisticalSpec)[0])
        object.__setattr__(self, "grid", coordinates(grid, InvalidStatisticalSpec))
        object.__setattr__(self, "unit", unit)
        self._validate()

    def _validate(self) -> None:
        if type(self.method) is not str or self.method != "gaussian_kde":
            raise InvalidStatisticalSpec("Unknown Gaussian KDE method tag")
        if coordinates((self.bandwidth,), InvalidStatisticalSpec)[0] <= 0:
            raise InvalidStatisticalSpec("Gaussian KDE bandwidth must be positive")
        increasing(coordinates(self.grid, InvalidStatisticalSpec))
        if type(self.bandwidth) is not float or type(self.grid) is not tuple or any(
            type(point) is not float for point in self.grid
        ):
            raise InvalidStatisticalSpec("GaussianKDESpec must retain its owned binary64 values")
        unit(self.unit, InvalidStatisticalSpec)


@dataclass(frozen=True, slots=True)
class GaussianKDEResult:
    bandwidth: float
    grid: tuple[float, ...]
    density: tuple[float, ...]
    sample_count: int
    unit: str
    method: Literal["gaussian_kde"] = "gaussian_kde"


type StatisticalSpec = (
    QuantileSpec | IntervalCountSpec | MeanSpec | EmpiricalPercentileSpec | PopulationVarianceSpec
    | GaussianKDESpec
)


@dataclass(frozen=True, slots=True)
class QuantileResult:
    points_and_values: tuple[tuple[float, float], ...]
    sample_count: int
    unit: str
    method: Literal["quantile"] = "quantile"
    estimator: Literal["type7_linear_v1"] = "type7_linear_v1"


@dataclass(frozen=True, slots=True)
class IntervalBin:
    left: float
    right: float
    left_inclusive: bool
    right_inclusive: bool
    count: int
    frequency: float


@dataclass(frozen=True, slots=True)
class IntervalCountResult:
    edges: tuple[float, ...]
    bins: tuple[IntervalBin, ...]
    underflow_count: int
    overflow_count: int
    underflow_frequency: float
    overflow_frequency: float
    sample_count: int
    unit: str
    method: Literal["interval_count"] = "interval_count"


type StatisticalResult = (
    QuantileResult | IntervalCountResult | MeanResult | EmpiricalPercentileResult
    | PopulationVarianceResult | GaussianKDEResult
)
