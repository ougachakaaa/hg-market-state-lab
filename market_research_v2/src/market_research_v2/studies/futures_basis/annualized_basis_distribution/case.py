"""Validate and execute the Annualized Basis Distribution Case."""

import logging
from bisect import bisect_right
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from fractions import Fraction
from itertools import pairwise
from math import ceil, floor, isfinite
from time import perf_counter
from typing import Literal

from market_statistics import (
    CalculationFailure,
    GaussianKDEResult,
    GaussianKDESpec,
    IntervalCountResult,
    IntervalCountSpec,
    MeanResult,
    MeanSpec,
    NumericSample,
    PopulationVarianceResult,
    PopulationVarianceSpec,
    QuantileResult,
    QuantileSpec,
    compute,
)

from .data import prepare
from .metadata import CONSTRAINTS, DEFAULTS, LISTING, PRICE_TYPES, require_end
from .metadata import today as _today
from .models import (
    AnnualizedBasisDistributionError,
    AnnualizedBasisDistributionRequest,
    AnnualizedBasisDistributionResult,
    Combination,
    CombinationResult,
    Descriptive,
    DTERange,
    HistogramBin,
    HistogramResult,
    KDEResult,
    MissingParameter,
    Observation,
    RateRange,
    SampleReference,
    Selection,
    StatisticsFailure,
    Window,
    WindowCoverage,
)

UNIT: Literal["decimal_ratio"] = "decimal_ratio"
PROBABILITIES = (0, 0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95, 1)
logger = logging.getLogger(__name__)


@contextmanager
def _timed(label: str) -> Iterator[None]:
    started = perf_counter()
    try:
        yield
    finally:
        logger.info("%s took %.6f s", label, perf_counter() - started)


def _invalid(
    param: str, detail: str, combination_id: str | None = None
) -> AnnualizedBasisDistributionError:
    return AnnualizedBasisDistributionError(
        "invalid_request", detail, param, combination_id=combination_id
    )


def _invalid_width() -> AnnualizedBasisDistributionError:
    return AnnualizedBasisDistributionError(
        "invalid_bin_width",
        "Choose a finite positive bin width that can cover the samples with at most 1,000 bins.",
        "bin_width_pp",
    )


def _calculation_failed(detail: str) -> AnnualizedBasisDistributionError:
    return AnnualizedBasisDistributionError("calculation_failed", detail)


def _chart_parameter(request: AnnualizedBasisDistributionRequest) -> tuple[float, float]:
    if type(request.chart_mode) is not str or request.chart_mode not in CONSTRAINTS.chart_modes:
        raise _invalid("chart_mode", "Select Histogram or KDE.")
    histogram = request.chart_mode == "histogram"
    active = "bin_width_pp" if histogram else "bandwidth_pp"
    inactive = "bandwidth_pp" if histogram else "bin_width_pp"
    if getattr(request, inactive) is not MissingParameter.VALUE:
        raise _invalid(inactive, "Only the selected chart parameter may be provided.")
    raw = getattr(request, active)
    if raw is MissingParameter.VALUE:
        raw = getattr(DEFAULTS, active)
    if type(raw) not in (int, float):
        raise _invalid(active, "The chart parameter must be a number.")
    try:
        pp = float(raw)
    except OverflowError:
        pp = float("inf")
    ratio = pp / 100
    if not isfinite(ratio) or ratio <= 0:
        if histogram:
            raise _invalid_width()
        raise _invalid(active, "Bandwidth must be finite and positive after conversion.")
    return pp, ratio


def _tail(value: float, field: str) -> Fraction:
    if type(value) not in (int, float) or not 0 <= value < CONSTRAINTS.max_tail_sum_pct_exclusive:
        raise _invalid(field, "Tail exclusion must be a nonnegative percentage below 100.")
    return Fraction(str(value))


def _validate(request: AnnualizedBasisDistributionRequest, today: date) -> None:
    if type(request) is not AnnualizedBasisDistributionRequest:
        raise _invalid("request", "Expected an Annualized Basis Distribution request.")
    if type(request.product) is not str or request.product not in LISTING:
        raise _invalid("product", "Select IF, IH, IC or IM.")
    if type(request.price_type) is not str or request.price_type not in PRICE_TYPES:
        raise _invalid("price_type", "Select a supported price type.")
    if not isinstance(request.combinations, list | tuple) or not (
        CONSTRAINTS.min_combinations <= len(request.combinations) <= CONSTRAINTS.max_combinations
    ):
        raise _invalid("combinations", "Provide between 1 and 32 filter combinations.")
    ids: set[str] = set()
    listed = LISTING[request.product]
    for combination in request.combinations:
        if type(combination) is not Combination:
            raise _invalid("combinations", "Each filter combination must match the request format.")
        ident = combination.id
        if type(ident) is not str or not ident or ident in ids:
            raise _invalid(
                "id",
                "Each combination must have a unique, nonempty ID.",
                ident if type(ident) is str and ident else None,
            )
        ids.add(ident)
        if type(combination.name) is not str or not combination.name:
            raise _invalid("name", "Each combination must have a nonempty name.", ident)
        for field in ("start_date", "end_date"):
            value = getattr(combination, field)
            if value is not None and (type(value) is not date or not listed <= value <= today):
                raise _invalid(
                    field,
                    "Choose a date from the product listing date through today in Beijing.",
                    ident,
                )
        for field in ("min_dte", "max_dte"):
            value = getattr(combination, field)
            if value is not None and (type(value) is not int or value < CONSTRAINTS.min_dte):
                raise _invalid(field, "DTE bounds must be nonnegative integers.", ident)
        start, end = combination.start_date or listed, combination.end_date
        if (end is not None and start > end) or (end is None and start >= today):
            raise _invalid("end_date", "End date must be on or after start date.", ident)
        lower, upper = combination.min_dte, combination.max_dte
        if lower is not None and upper is not None and lower > upper:
            raise _invalid("max_dte", "Maximum DTE must be at least minimum DTE.", ident)


def _resolve_windows(
    request: AnnualizedBasisDistributionRequest,
    today: date,
) -> tuple[tuple[Window, ...], WindowCoverage | None]:
    default_end, coverage = None, None
    if any(group.end_date is None for group in request.combinations):
        default_end, coverage = require_end(today)
    windows = []
    for group in request.combinations:
        start, end = group.start_date or LISTING[request.product], group.end_date or default_end
        assert end is not None
        if start > end:
            raise _invalid("end_date", "The resolved end date precedes the start date.", group.id)
        windows.append(Window(start, end))
    return tuple(windows), coverage


def _merge_windows(windows: Sequence[Window]) -> tuple[Window, ...]:
    merged: list[Window] = []
    for window in sorted(windows, key=lambda value: value.start_date):
        if merged and (window.start_date - merged[-1].end_date).days <= 1:
            previous = merged[-1]
            merged[-1] = Window(previous.start_date, max(previous.end_date, window.end_date))
        else:
            merged.append(window)
    return tuple(merged)


@dataclass(slots=True)
class Selected:
    combination: Combination
    window: Window
    observed_range: DTERange | None
    selected: dict[int, Selection]
    values: tuple[float, ...]
    lower: int
    upper: int


def _select(
    observations: list[Observation],
    combinations: tuple[Combination, ...],
    windows: tuple[Window, ...],
    lower_pct: Fraction,
    upper_pct: Fraction,
) -> tuple[list[Selected], tuple[int, ...]]:
    groups = []
    shared: set[int] = set()
    reference_count = 0
    for group, window in zip(combinations, windows, strict=True):
        selected: dict[int, Selection] = {}
        min_dte = max_dte = None
        for index, obs in enumerate(observations):
            if not window.start_date <= obs.trade_date <= window.end_date:
                continue
            min_dte = obs.dte if min_dte is None else min(min_dte, obs.dte)
            max_dte = obs.dte if max_dte is None else max(max_dte, obs.dte)
            if (group.min_dte is not None and obs.dte < group.min_dte) or (
                group.max_dte is not None and obs.dte > group.max_dte
            ):
                continue
            selected[index] = "retained"
            reference_count += 1
            shared.add(index)
            if (
                reference_count > CONSTRAINTS.max_sample_references
                or len(shared) > CONSTRAINTS.max_observations
            ):
                raise AnnualizedBasisDistributionError(
                    "resource_limit_exceeded",
                    "Shrink the date window or use fewer overlapping combinations.",
                    "combinations",
                    combination_id=group.id,
                )
        original = len(selected)
        lower, upper = floor(original * lower_pct / 100), floor(original * upper_pct / 100)
        if lower or upper:
            ranked = sorted(
                selected,
                key=lambda i: (observations[i].annualized_basis_rate, observations[i].identity),
            )
            for index in ranked[:lower]:
                selected[index] = "lower_excluded"
            for index in ranked[original - upper :]:
                selected[index] = "upper_excluded"
        values = tuple(
            observations[i].annualized_basis_rate
            for i, status in selected.items()
            if status == "retained"
        )
        observed_range = None if min_dte is None or max_dte is None else DTERange(min_dte, max_dte)
        groups.append(Selected(group, window, observed_range, selected, values, lower, upper))
    return groups, tuple(sorted(shared, key=lambda i: observations[i].identity))


def _extrema(samples: Sequence[tuple[float, ...]]) -> tuple[float, float] | None:
    nonempty = [sample for sample in samples if sample]
    return (min(map(min, nonempty)), max(map(max, nonempty))) if nonempty else None


def _covers(domain: tuple[float, ...], minimum: float, maximum: float) -> bool:
    return (
        all(map(isfinite, domain))
        and domain[0] <= minimum
        and domain[-1] >= maximum
        and all(a < b for a, b in pairwise(domain))
    )


def _edges(samples: Sequence[tuple[float, ...]], width: float) -> tuple[float, ...]:
    extrema = _extrema(samples)
    if extrema is None:
        return ()
    minimum, maximum = extrema
    step = Fraction(width)
    left = floor(Fraction(minimum) / step)
    right = max(left + 1, ceil(Fraction(maximum) / step))
    if right - left > CONSTRAINTS.max_histogram_bins:
        raise _invalid_width()
    try:
        edges = tuple(float(index * step) for index in range(left, right + 1))
    except OverflowError:
        raise _invalid_width() from None
    if not _covers(edges, minimum, maximum):
        raise _invalid_width()
    return edges


def _grid(samples: Sequence[tuple[float, ...]], bandwidth: float) -> tuple[tuple[float, ...], bool]:
    extrema = _extrema(samples)
    if extrema is None:
        return (), False
    minimum, maximum = extrema
    h = Fraction(bandwidth)
    left, right = Fraction(minimum) - 4 * h, Fraction(maximum) + 4 * h
    step = (right - left) / 512
    try:
        grid = tuple(float(left + i * step) for i in range(513))
    except OverflowError:
        grid = ()
    if not grid or not _covers(grid, minimum, maximum):
        raise _calculation_failed("The shared KDE evaluation grid cannot be represented.")
    return grid, step > h / 2


def _histogram(
    result: IntervalCountResult,
    values: tuple[float, ...],
    edges: tuple[float, ...],
) -> tuple[tuple[HistogramBin, ...], tuple[int, ...]]:
    last = len(edges) - 2
    indices = tuple(min(last, bisect_right(edges, x) - 1) for x in values)
    counts = [0] * (last + 1)
    for index in indices:
        counts[index] += 1
    if (
        result.edges != edges
        or result.underflow_count
        or result.overflow_count
        or any(x < edges[0] or x > edges[-1] for x in values)
        or len(result.bins) != len(counts)
        or result.sample_count != len(values)
        or any(
            bin.count != count or bin.frequency != count / len(values)
            for bin, count in zip(result.bins, counts, strict=True)
        )
    ):
        raise CalculationFailure("interval_count", "Histogram accounting mismatch.")
    return tuple(HistogramBin(bin.count, bin.frequency) for bin in result.bins), indices


def _statistics(
    values: tuple[float, ...],
    spec: IntervalCountSpec | GaussianKDESpec,
) -> tuple[
    Descriptive | None,
    tuple[HistogramBin, ...] | None,
    tuple[int, ...],
    tuple[float, ...] | None,
    StatisticsFailure | None,
]:
    method: Literal["mean", "quantile", "population_variance", "interval_count", "gaussian_kde"] = (
        "mean"
    )
    try:
        sample = NumericSample(values, UNIT)
        mean = compute(sample, MeanSpec())
        if not isinstance(mean, MeanResult) or not isfinite(mean.value):
            raise CalculationFailure(method, "Invalid mean result.")
        method = "quantile"
        quantiles = compute(sample, QuantileSpec(PROBABILITIES))
        if not isinstance(quantiles, QuantileResult) or (
            tuple(point for point, _ in quantiles.points_and_values) != PROBABILITIES
            or any(not isfinite(value) for _, value in quantiles.points_and_values)
        ):
            raise CalculationFailure(method, "Invalid quantile result.")
        method = "population_variance"
        variance = compute(sample, PopulationVarianceSpec())
        if not isinstance(variance, PopulationVarianceResult) or (
            not isfinite(variance.variance)
            or variance.variance < 0
            or not isfinite(variance.standard_deviation)
            or variance.standard_deviation < 0
        ):
            raise CalculationFailure(method, "Invalid population variance result.")
        method = spec.method
        with _timed("Histogram computation" if method == "interval_count" else "KDE computation"):
            distribution = compute(sample, spec)
            histogram, bins, density = None, (), None
            if isinstance(spec, IntervalCountSpec) and isinstance(
                distribution, IntervalCountResult
            ):
                histogram, bins = _histogram(distribution, values, spec.edges)
            elif isinstance(spec, GaussianKDESpec) and isinstance(distribution, GaussianKDEResult):
                density = distribution.density
                if (
                    distribution.grid != spec.grid
                    or distribution.bandwidth != spec.bandwidth
                    or distribution.sample_count != len(values)
                    or distribution.unit != UNIT
                    or len(density) != len(spec.grid)
                    or any(not isfinite(y) or y < 0 for y in density)
                ):
                    raise CalculationFailure(method, "KDE density mismatch.")
            else:
                raise CalculationFailure(method, "Unexpected statistical result.")

        minimum, p5, p10, p25, p50, p75, p90, p95, maximum = (
            value for _, value in quantiles.points_and_values
        )
        descriptive = Descriptive(
            mean.value,
            variance.variance,
            variance.standard_deviation,
            minimum,
            maximum,
            p5,
            p10,
            p25,
            p50,
            p75,
            p90,
            p95,
        )
    except CalculationFailure:
        return (
            None,
            None,
            (),
            None,
            StatisticsFailure(
                method,
                "The requested statistic could not be calculated for this sample.",
            ),
        )
    return descriptive, histogram, bins, density, None


def _build_result(
    group: Selected,
    shared_indices: dict[int, int],
    descriptive: Descriptive | None,
    histogram: tuple[HistogramBin, ...] | None,
    bins: tuple[int, ...],
    density: tuple[float, ...] | None,
    failure: StatisticsFailure | None,
) -> CombinationResult:
    combination = group.combination
    retained = [i for i, selection in group.selected.items() if selection == "retained"]
    by_index = dict(zip(retained, bins, strict=True)) if bins else {}
    references = tuple(
        sorted(
            (
                SampleReference(shared_indices[i], selection, by_index.get(i))
                for i, selection in group.selected.items()
            ),
            key=lambda ref: ref.observation_index,
        )
    )
    original, effective = len(references), len(group.values)
    if (
        len(retained) != effective
        or effective + group.lower + group.upper != original
        or sum(ref.selection == "lower_excluded" for ref in references) != group.lower
        or sum(ref.selection == "upper_excluded" for ref in references) != group.upper
        or (original and not effective)
        or any(a.observation_index >= b.observation_index for a, b in pairwise(references))
    ):
        raise _calculation_failed("The sample traceability result is inconsistent.")
    return CombinationResult(
        combination.id,
        combination.name,
        combination.start_date,
        combination.end_date,
        combination.min_dte,
        combination.max_dte,
        group.window,
        group.observed_range,
        original,
        effective,
        group.lower,
        group.upper,
        group.lower * 100 / original if original else None,
        group.upper * 100 / original if original else None,
        RateRange(min(group.values), max(group.values)) if effective else None,
        references,
        "statistics_failed" if failure else "ok" if effective else "empty",
        descriptive,
        histogram,
        density,
        failure,
    )


def execute(request: AnnualizedBasisDistributionRequest) -> AnnualizedBasisDistributionResult:
    today = _today()
    _validate(request, today)
    pp, ratio = _chart_parameter(request)
    lower = _tail(request.lower_tail_exclusion_pct, "lower_tail_exclusion_pct")
    upper = _tail(request.upper_tail_exclusion_pct, "upper_tail_exclusion_pct")
    if lower + upper >= CONSTRAINTS.max_tail_sum_pct_exclusive:
        raise _invalid(
            "upper_tail_exclusion_pct", "The two tail percentages must total less than 100."
        )
    windows, calendar = _resolve_windows(request, today)
    with _timed("Data preparation total"):
        observations, coverage = prepare(
            request.product, request.price_type, _merge_windows(windows), calendar
        )
    with _timed("Selection and tail trimming"):
        groups, indices = _select(observations, request.combinations, windows, lower, upper)
    samples = [group.values for group in groups]
    histogram = request.chart_mode == "histogram"
    if histogram:
        domain, resolution_limited = _edges(samples, ratio), False
        spec = IntervalCountSpec(domain, UNIT) if domain else None
    else:
        domain, resolution_limited = _grid(samples, ratio)
        spec = GaussianKDESpec(ratio, domain, UNIT) if domain else None
    statistics = [
        _statistics(group.values, spec)
        if group.values and spec is not None
        else (None, None, (), None, None)
        for group in groups
    ]
    with _timed("Result construction"):
        shared = tuple(observations[index] for index in indices)
        if any(a.identity >= b.identity for a, b in pairwise(shared)):
            raise _calculation_failed("The shared observation identities are inconsistent.")
        shared_indices = {index: position for position, index in enumerate(indices)}
        results = tuple(
            _build_result(group, shared_indices, *stats)
            for group, stats in zip(groups, statistics, strict=True)
        )
        fields = (
            request.product,
            request.price_type,
            today,
            float(lower),
            float(upper),
            coverage,
            shared,
            results,
            365,
            UNIT,
            "decimal_ratio_squared",
        )
        if histogram:
            return HistogramResult(*fields, "histogram", pp, ratio, domain)
        return KDEResult(
            *fields, "kde", pp, ratio, domain, "inverse_decimal_ratio", resolution_limited
        )
