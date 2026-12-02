"""Project distributions from the current Case trace."""

from dataclasses import dataclass
from math import isfinite
from typing import Literal

from market_statistics import (
    GaussianKDEResult,
    GaussianKDESpec,
    IntervalCountResult,
    IntervalCountSpec,
    NumericSample,
    StatisticalFailure,
    compute,
)

from .._distribution import (
    HistogramDomainError,
    bin_indices,
    histogram_edges,
    kde_grid,
    validate_density,
    validate_histogram,
)
from .models import (
    DEFAULT_BANDWIDTH_PP,
    DEFAULT_BIN_WIDTH_PP,
    MAX_HISTOGRAM_BINS,
    MAX_KDE_CONTRIBUTIONS,
    MAX_KDE_GRID_POINTS,
    MAX_TOTAL_HISTOGRAM_BINS,
    ChartConfig,
    ChartFailure,
    ChartGroup,
    ChartMode,
    DimensionDistribution,
    DistributionDimensions,
    ForwardDistribution,
    ForwardReturnError,
    HistogramBin,
    MissingChartParameter,
    SampleTrace,
)

type Dimension = Literal["futures_return", "basis_contribution", "index_contribution"]
DIMENSIONS: tuple[Dimension, ...] = ("futures_return", "basis_contribution", "index_contribution")
_UNIT = "decimal_ratio"
_EMPTY = ChartGroup("empty")
_DOMAIN_FAILED = ChartGroup("chart_failed", failure=ChartFailure(
    "domain_unavailable", "The shared chart domain exceeds its bin limit or cannot be represented."
))
_GROUP_FAILED = ChartGroup("chart_failed", failure=ChartFailure(
    "calculation_failed", "The distribution could not be calculated for this group."
))


@dataclass(frozen=True)
class AppliedChart:
    mode: ChartMode
    pp: float
    ratio: float


def validate_chart(config: ChartConfig | None) -> AppliedChart | None:
    if config is None:
        return None
    if (
        not isinstance(config, ChartConfig)
        or type(config.chart_mode) is not str
        or config.chart_mode not in ("histogram", "kde")
    ):
        raise ForwardReturnError("invalid_request", "Select Histogram or KDE.", param="chart_mode")
    omitted = MissingChartParameter.OMITTED
    if config.chart_mode == "histogram":
        field, value, default = "bin_width_pp", config.bin_width_pp, DEFAULT_BIN_WIDTH_PP
        inactive_field, inactive = "bandwidth_pp", config.bandwidth_pp
    else:
        field, value, default = "bandwidth_pp", config.bandwidth_pp, DEFAULT_BANDWIDTH_PP
        inactive_field, inactive = "bin_width_pp", config.bin_width_pp
    if inactive is not omitted:
        raise ForwardReturnError(
            "invalid_request", "Only the active chart parameter is allowed.", param=inactive_field
        )
    if value is omitted:
        value = default
    if type(value) in (int, float):
        try:
            pp = float(value)
            ratio = pp / 100
            if isfinite(ratio) and ratio > 0:
                return AppliedChart(config.chart_mode, pp, ratio)
        except OverflowError:
            pass
    raise ForwardReturnError(
        "invalid_request",
        "Use a finite positive chart parameter representable as a ratio.",
        param=field,
    )


def _histogram_group(
    values: tuple[float, ...], edges: tuple[float, ...], indices: tuple[int, ...]
) -> ChartGroup:
    if not values:
        return _EMPTY
    try:
        result = compute(NumericSample(values, _UNIT), IntervalCountSpec(edges, _UNIT))
        if isinstance(result, IntervalCountResult):
            validate_histogram(result, edges, indices)
            return ChartGroup(
                "ok",
                histogram=tuple(HistogramBin(item.count, item.frequency) for item in result.bins),
            )
    except StatisticalFailure:
        pass
    return _GROUP_FAILED


def _kde_group(values: tuple[float, ...], spec: GaussianKDESpec) -> ChartGroup:
    if not values:
        return _EMPTY
    try:
        result = compute(NumericSample(values, _UNIT), spec)
        if isinstance(result, GaussianKDEResult):
            return ChartGroup("ok", kde_density=validate_density(result, spec, len(values)))
    except StatisticalFailure:
        pass
    return _GROUP_FAILED


def _histogram(
    benchmark: tuple[float, ...],
    conditional: tuple[float, ...],
    members: tuple[bool, ...],
    trace: list[SampleTrace],
    width: float,
    bin_limit: int,
) -> DimensionDistribution:
    edges = histogram_edges(min(benchmark), max(benchmark), width, bin_limit)
    benchmark_indices = bin_indices(benchmark, edges)
    conditional_indices = tuple(
        index for index, member in zip(benchmark_indices, members, strict=True) if member
    )
    b = _histogram_group(benchmark, edges, benchmark_indices)
    c = _histogram_group(conditional, edges, conditional_indices)
    indices = None
    if "ok" in (b.status, c.status):
        retained_indices = iter(benchmark_indices)
        indices = tuple(
            next(retained_indices) if row.returns is not None else None for row in trace
        )
    return DimensionDistribution(c, b, histogram_edges=edges, bin_index_by_trace=indices)


def project_distribution(trace: list[SampleTrace], chart: AppliedChart) -> ForwardDistribution:
    retained = [(row.returns, row.conditional_member) for row in trace if row.returns is not None]
    members = tuple(member for _, member in retained)
    group_work = len(DIMENSIONS) * (len(retained) + sum(members))
    points = min(MAX_KDE_GRID_POINTS, MAX_KDE_CONTRIBUTIONS // group_work) if group_work else 0
    remaining_bins = MAX_TOTAL_HISTOGRAM_BINS
    dimensions = {}
    for dimension in DIMENSIONS:
        if not retained:
            dimensions[dimension] = DimensionDistribution(_EMPTY, _EMPTY)
            continue
        benchmark = tuple(getattr(returns, dimension) for returns, _ in retained)
        conditional = tuple(
            value for value, member in zip(benchmark, members, strict=True) if member
        )
        try:
            if chart.mode == "histogram":
                projected = _histogram(
                    benchmark, conditional, members, trace, chart.ratio,
                    min(MAX_HISTOGRAM_BINS, remaining_bins),
                )
                assert projected.histogram_edges is not None
                remaining_bins -= len(projected.histogram_edges) - 1
            else:
                grid, limited = kde_grid(min(benchmark), max(benchmark), chart.ratio, points)
                spec = GaussianKDESpec(chart.ratio, grid, _UNIT)
                projected = DimensionDistribution(
                    _kde_group(conditional, spec), _kde_group(benchmark, spec),
                    kde_grid=grid, kde_resolution_limited=limited,
                )
        except (HistogramDomainError, StatisticalFailure):
            projected = DimensionDistribution(
                _DOMAIN_FAILED if conditional else _EMPTY, _DOMAIN_FAILED
            )
        dimensions[dimension] = projected

    result = DistributionDimensions(**dimensions)
    if chart.mode == "histogram":
        return ForwardDistribution(
            chart.mode, result, bin_width_pp=chart.pp, bin_width_ratio=chart.ratio
        )
    return ForwardDistribution(
        chart.mode, result, bandwidth_pp=chart.pp, bandwidth_ratio=chart.ratio,
        density_unit="inverse_decimal_ratio",
    )
