"""Equal-weight statistics for completed trades."""

from math import inf, isfinite, nextafter

from market_statistics import (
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

from .models import SeriesSummary, TradeOutcome, TradeStatistics

QUANTILES = QuantileSpec((0.05, 0.25, 0.50, 0.75, 0.95, 0.99))
BIN_COUNT = 20


def _mean(sample: NumericSample) -> float:
    result = compute(sample, MeanSpec())
    assert isinstance(result, MeanResult)
    return result.value


def _summary(sample: NumericSample) -> SeriesSummary:
    quantiles = compute(sample, QUANTILES)
    variance = compute(sample, PopulationVarianceSpec())
    assert isinstance(quantiles, QuantileResult) and isinstance(variance, PopulationVarianceResult)
    values = tuple(value for _, value in quantiles.points_and_values)
    return SeriesSummary(
        sample.sample_count,
        sample.unit,
        _mean(sample),
        values[2],
        variance.standard_deviation,
        *values,
    )


def _distribution(sample: NumericSample) -> IntervalCountResult:
    lower, upper = min(sample.values), max(sample.values)
    edges: tuple[float, ...]
    if lower == upper:
        above = nextafter(upper, inf)
        edges = (lower, above) if isfinite(above) else (nextafter(lower, -inf), upper)
    else:
        boundaries = [lower]
        for index in range(1, BIN_COUNT):
            weight = index / BIN_COUNT
            edge = lower * (1 - weight) + upper * weight
            if boundaries[-1] < edge < upper:
                boundaries.append(edge)
        edges = (*boundaries, upper)
    result = compute(sample, IntervalCountSpec(edges, sample.unit))
    assert isinstance(result, IntervalCountResult)
    return result


def summarize(outcomes: list[TradeOutcome]) -> TradeStatistics:
    costs = NumericSample([row.returns.premium_cost_rate for row in outcomes], "ratio")
    exits = NumericSample([row.returns.exit_value_rate for row in outcomes], "ratio")
    notionals = NumericSample([row.returns.notional_return for row in outcomes], "ratio")
    premiums = NumericSample([row.returns.premium_return for row in outcomes], "ratio")
    moneyness = NumericSample([row.entry.moneyness for row in outcomes], "ratio")
    dte = NumericSample([row.entry.entry_dte for row in outcomes], "calendar_days")
    count = len(outcomes)
    return TradeStatistics(
        _summary(costs),
        _summary(exits),
        _summary(notionals),
        _summary(premiums),
        _summary(moneyness),
        _summary(dte),
        _mean(NumericSample([row.entry.entry_premium for row in outcomes], "index_points")),
        _mean(NumericSample([row.exit.exit_value for row in outcomes], "index_points")),
        sum(row.returns.pnl_points > 0 for row in outcomes) / count,
        sum(row.exit.exit_value == 0 for row in outcomes) / count,
        _distribution(notionals),
        _distribution(premiums),
    )
