"""Compute group summaries from their retained trace rows."""

from collections import Counter
from dataclasses import fields
from math import isclose, isfinite
from statistics import fmean, median
from sys import float_info
from typing import cast

from market_statistics import (
    CalculationFailure,
    MeanResult,
    MeanSpec,
    NumericSample,
    PopulationVarianceResult,
    PopulationVarianceSpec,
    QuantileResult,
    QuantileSpec,
    compute,
)

from .models import (
    Composition,
    ForwardExclusion,
    ForwardReturnError,
    Group,
    Returns,
    SampleTrace,
    SeriesStatistics,
    StatisticsFailure,
    StatisticsMethod,
    Summary,
    Window,
)

SERIES_UNITS = {
    field.name: (
        "decimal_ratio_initial_index_close"
        if field.name == "index_return"
        else "decimal_ratio_initial_futures_notional"
    )
    for field in fields(Returns)
}
FORWARD_EXCLUSIONS: tuple[ForwardExclusion, ...] = (
    "horizon_not_observable",
    "terminal_beyond_lifecycle",
    "invalid_terminal_price",
    "terminal_index_unavailable",
)
QUANTILES = QuantileSpec((0, 0.05, 0.25, 0.5, 0.75, 0.95, 1))


def check_attribution(returns: Returns) -> None:
    if not (
        all(isfinite(getattr(returns, series)) for series in SERIES_UNITS)
        and isclose(
            returns.futures_return,
            returns.basis_contribution + returns.index_contribution,
            rel_tol=0,
            abs_tol=1e-12,
        )
    ):
        raise ForwardReturnError(
            "calculation_failed", "Return attribution could not be reconciled."
        )


def _matches_trace(
    values: tuple[float, ...], mean: float, quantiles: QuantileResult
) -> bool:
    ordered = sorted(values)
    scale = max(abs(ordered[0]), abs(ordered[-1]))
    # Float64 accumulation can lose precision under cancellation. Scale the
    # comparison by the input magnitudes, even when the reference mean is zero.
    if not isclose(mean, fmean(values), rel_tol=0, abs_tol=32 * float_info.epsilon * scale):
        return False
    for point, actual in quantiles.points_and_values:
        rank = (len(ordered) - 1) * point
        index = int(rank)
        fraction = rank - index
        lower = ordered[index]
        upper = ordered[index + 1] if fraction else lower
        expected = lower + fraction * (upper - lower)
        tolerance = 4 * float_info.epsilon * max(abs(lower), abs(upper))
        if not isclose(actual, expected, rel_tol=0, abs_tol=tolerance):
            return False
    return True


def _statistics(returns: list[Returns]) -> tuple[SeriesStatistics | None, StatisticsFailure | None]:
    summaries: dict[str, Summary] = {}
    for series, unit in SERIES_UNITS.items():
        values = tuple(getattr(row, series) for row in returns)
        sample = NumericSample(values, unit)
        try:
            mean = compute(sample, MeanSpec())
            variance = compute(sample, PopulationVarianceSpec())
            quantiles = compute(sample, QUANTILES)
        except CalculationFailure as failure:
            # The public failure message may include backend details. Publish the method only.
            failed_method = failure.method
            if failed_method not in ("mean", "population_variance", "quantile"):
                raise ForwardReturnError(
                    "calculation_failed", "Invalid statistical input."
                ) from None
            return None, StatisticsFailure(
                cast(StatisticsMethod, failed_method), "The statistical method failed."
            )
        if (
            not isinstance(mean, MeanResult)
            or not isinstance(variance, PopulationVarianceResult)
            or not isinstance(quantiles, QuantileResult)
            or any(
                result.sample_count != len(values) or result.unit != unit
                for result in (mean, variance, quantiles)
            )
            or tuple(p for p, _ in quantiles.points_and_values) != QUANTILES.points
        ):
            raise ForwardReturnError("calculation_failed", "Invalid statistical result.")
        minimum, p5, p25, middle, p75, p95, maximum = (
            value for _, value in quantiles.points_and_values
        )
        if (
            not all(
                map(
                    isfinite,
                    (
                        mean.value,
                        variance.variance,
                        variance.standard_deviation,
                        minimum,
                        p5,
                        p25,
                        middle,
                        p75,
                        p95,
                        maximum,
                    ),
                )
            )
            or minimum != min(values)
            or maximum != max(values)
            or not minimum <= p5 <= p25 <= middle <= p75 <= p95 <= maximum
            or variance.variance < 0
            or variance.standard_deviation < 0
            or not _matches_trace(values, mean.value, quantiles)
        ):
            raise ForwardReturnError(
                "calculation_failed", "Invalid statistics for retained samples."
            )
        summaries[series] = Summary(
            mean.value,
            middle,
            variance.variance,
            variance.standard_deviation,
            minimum,
            maximum,
            p5,
            p25,
            p75,
            p95,
            sum(value > 0 for value in values) / len(values),
        )
    result = SeriesStatistics(**summaries)
    check_attribution(Returns(**{series: summary.mean for series, summary in summaries.items()}))
    return result, None


def composition(rows: list[SampleTrace]) -> Composition:
    if not rows:
        return Composition(None, None, None, None, {})
    dtes = [row.entry_dte for row in rows]
    first, last = rows[0].entry_trade_date, rows[-1].entry_trade_date
    return Composition(
        min(dtes),
        median(dtes),
        max(dtes),
        Window(first, last),
        dict(Counter(row.entry_trade_date.year for row in rows)),
    )


def summarize(rows: list[SampleTrace], open_count: int, rejected: int | None) -> Group:
    counts = Counter(row.forward_status for row in rows)
    exclusions = {reason: counts[reason] for reason in FORWARD_EXCLUSIONS}
    retained = [row for row in rows if row.forward_status == "retained"]
    returns = [row.returns for row in retained if row.returns is not None]
    if len(retained) != len(returns) or len(rows) != len(retained) + sum(exclusions.values()):
        raise ForwardReturnError("calculation_failed", "Trace counts could not be reconciled.")
    effective_days = len({row.entry_trade_date for row in retained})
    qualified_days = len({row.entry_trade_date for row in rows})
    stats, failure = _statistics(returns) if returns else (None, None)
    return Group(
        len(rows),
        rejected,
        exclusions,
        sum(exclusions.values()),
        len(retained),
        effective_days,
        qualified_days,
        qualified_days / open_count if open_count else None,
        effective_days / qualified_days if qualified_days else None,
        composition(rows),
        composition(retained),
        "statistics_failed" if failure else "ok" if stats else "empty",
        stats,
        failure,
    )
