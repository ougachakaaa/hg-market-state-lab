"""Validate and execute the Annualized Basis Distribution Case."""

from collections.abc import Sequence
from datetime import date, datetime, timedelta, timezone
from fractions import Fraction
from math import ceil, floor, isfinite
from typing import Literal

from market_statistics import (
    CalculationFailure,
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

from .data import Observation, prepare
from .models import (
    AnnualizedBasisDistributionError,
    AnnualizedBasisDistributionRequest,
    AnnualizedBasisDistributionResult,
    Combination,
    CombinationResult,
    Descriptive,
    HistogramBin,
    StatisticsFailure,
    Window,
)

LISTING = {
    "IF": date(2010, 4, 16),
    "IH": date(2015, 4, 16),
    "IC": date(2015, 4, 16),
    "IM": date(2022, 7, 22),
}
PRICE_TYPES = ("open", "high", "low", "close", "settle")
UNIT: Literal["decimal_ratio"] = "decimal_ratio"
PROBABILITIES = (0, .05, .10, .25, .50, .75, .90, .95, 1)
ONE_DAY = timedelta(days=1)
SHANGHAI = timezone(timedelta(hours=8))


def _invalid(param: str, detail: str) -> AnnualizedBasisDistributionError:
    return AnnualizedBasisDistributionError("invalid_request", detail, param)


def _invalid_width() -> AnnualizedBasisDistributionError:
    return AnnualizedBasisDistributionError(
        "invalid_bin_width",
        "Choose a finite positive bin width that can cover the samples with at most 1,000 bins.",
        "bin_width_pp",
    )


def _today() -> date:
    return datetime.now(SHANGHAI).date()


def _validate(
    request: AnnualizedBasisDistributionRequest, today: date,
) -> tuple[float, float, list[Window | None]]:
    if type(request) is not AnnualizedBasisDistributionRequest:
        raise _invalid("request", "Expected an Annualized Basis Distribution request.")
    if type(request.product) is not str or request.product not in LISTING:
        raise _invalid("product", "Select IF, IH, IC or IM.")
    if type(request.price_type) is not str or request.price_type not in PRICE_TYPES:
        raise _invalid("price_type", "Select a supported price type.")
    if type(request.bin_width_pp) not in (int, float):
        raise _invalid("bin_width_pp", "Bin width must be a number.")
    try:
        width_pp = float(request.bin_width_pp)
    except OverflowError:
        raise _invalid_width() from None
    width = width_pp / 100
    if not isfinite(width) or width <= 0:
        raise _invalid_width()

    if not isinstance(request.combinations, tuple | list) or not request.combinations:
        raise _invalid("combinations", "Provide at least one filter combination.")
    ids: set[str] = set()
    windows: list[Window | None] = []
    listed = LISTING[request.product]
    for combination in request.combinations:
        if type(combination) is not Combination:
            raise _invalid("combinations", "Each filter combination must match the request format.")
        if type(combination.id) is not str or not combination.id or combination.id in ids:
            raise _invalid("id", "Each combination must have a unique, nonempty ID.")
        ids.add(combination.id)
        if type(combination.name) is not str or not combination.name:
            raise _invalid("name", "Each combination must have a nonempty name.")
        for field in ("start_date", "end_date"):
            value = getattr(combination, field)
            if value is not None and (type(value) is not date or value > today):
                raise _invalid(field, "Filter dates must be valid dates no later than today.")
        for field in ("min_dte", "max_dte"):
            value = getattr(combination, field)
            if value is not None and (type(value) is not int or value < 0):
                raise _invalid(field, "DTE bounds must be nonnegative integers.")
        start, end = combination.start_date, combination.end_date
        if start is not None and end is not None and start > end:
            raise _invalid("end_date", "End date must be on or after start date.")
        lower, upper = combination.min_dte, combination.max_dte
        if lower is not None and upper is not None and lower > upper:
            raise _invalid("max_dte", "Maximum DTE must be at least minimum DTE.")
        start = max(listed, start or listed)
        end = end or (today - ONE_DAY)
        windows.append(Window(start, end) if start <= end else None)
    return width_pp, width, windows


def _merge_windows(windows: Sequence[Window | None]) -> tuple[Window, ...]:
    ordered = sorted(
        (window for window in windows if window is not None), key=lambda w: w.start_date,
    )
    merged: list[Window] = []
    for window in ordered:
        if merged and (window.start_date - merged[-1].end_date).days <= 1:
            previous = merged[-1]
            merged[-1] = Window(previous.start_date, max(previous.end_date, window.end_date))
        else:
            merged.append(window)
    return tuple(merged)


def _select(
    observations: list[Observation], combination: Combination, window: Window | None,
) -> tuple[float, ...]:
    if window is None:
        return ()
    lower, upper = combination.min_dte, combination.max_dte
    return tuple(
        observation.rate for observation in observations
        if window.start_date <= observation.trade_date <= window.end_date
        and (lower is None or lower <= observation.dte)
        and (upper is None or observation.dte <= upper)
    )


def _edges(samples: list[tuple[float, ...]], width: float) -> tuple[float, ...]:
    nonempty = [sample for sample in samples if sample]
    if not nonempty:
        return ()
    minimum = min(map(min, nonempty))
    maximum = max(map(max, nonempty))
    step = Fraction(width)
    left = floor(Fraction(minimum) / step)
    right = max(left + 1, ceil(Fraction(maximum) / step))
    if right - left > 1000:
        raise _invalid_width()
    try:
        edges = tuple(float(index * step) for index in range(left, right + 1))
    except OverflowError:
        raise _invalid_width() from None
    if (
        not all(map(isfinite, edges)) or edges[0] > minimum or edges[-1] < maximum
        or any(a >= b for a, b in zip(edges, edges[1:], strict=False))
    ):
        raise _invalid_width()
    return edges


def _statistics(
    combination: Combination,
    window: Window | None,
    values: tuple[float, ...],
    interval_spec: IntervalCountSpec | None,
) -> CombinationResult:
    fields = (
        combination.id, combination.name, combination.start_date, combination.end_date,
        combination.min_dte, combination.max_dte, window, len(values),
    )
    if not values:
        return CombinationResult(*fields, "empty", None, None, None)

    assert interval_spec is not None
    sample = NumericSample(values, UNIT)
    method: Literal["mean", "quantile", "population_variance", "interval_count"] = "mean"
    try:
        mean = compute(sample, MeanSpec())
        method = "quantile"
        quantiles = compute(sample, QuantileSpec(PROBABILITIES))
        method = "population_variance"
        variance = compute(sample, PopulationVarianceSpec())
        method = "interval_count"
        interval = compute(sample, interval_spec)
        assert isinstance(mean, MeanResult)
        assert isinstance(quantiles, QuantileResult)
        assert isinstance(variance, PopulationVarianceResult)
        assert isinstance(interval, IntervalCountResult)
        if (
            interval.underflow_count or interval.overflow_count
            or sum(bin.count for bin in interval.bins) != len(values)
        ):
            raise CalculationFailure(method, "Histogram accounting mismatch.")
    except CalculationFailure:
        return CombinationResult(*fields, "statistics_failed", None, None, StatisticsFailure(
            method, "The requested statistic could not be calculated for this sample.",
        ))

    minimum, p5, p10, p25, p50, p75, p90, p95, maximum = (
        value for _, value in quantiles.points_and_values
    )
    descriptive = Descriptive(
        mean.value, variance.variance, variance.standard_deviation, minimum, maximum,
        p5, p10, p25, p50, p75, p90, p95,
    )
    histogram = tuple(HistogramBin(bin.count, bin.frequency) for bin in interval.bins)
    return CombinationResult(*fields, "ok", descriptive, histogram, None)


def execute(request: AnnualizedBasisDistributionRequest) -> AnnualizedBasisDistributionResult:
    width_pp, width, windows = _validate(request, _today())
    observations, coverage = prepare(request.product, request.price_type, _merge_windows(windows))
    samples = [
        _select(observations, combination, window)
        for combination, window in zip(request.combinations, windows, strict=True)
    ]
    edges = _edges(samples, width)
    interval_spec = IntervalCountSpec(edges, UNIT) if edges else None
    results = tuple(
        _statistics(combination, window, values, interval_spec)
        for combination, window, values in zip(request.combinations, windows, samples, strict=True)
    )
    return AnnualizedBasisDistributionResult(
        request.product, request.price_type, width_pp, width, edges, coverage, results,
        365, UNIT, "decimal_ratio_squared",
    )
