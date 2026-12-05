"""Describe completed trades and compare peer groups on shared numerical coordinates."""

from collections import defaultdict
from collections.abc import Callable
from dataclasses import replace
from datetime import date
from fractions import Fraction
from math import inf, isfinite, nextafter
from typing import Literal

from market_statistics import (
    CalculationFailure,
    IntervalCountResult,
    IntervalCountSpec,
    InvalidSample,
    InvalidStatisticalSpec,
    MeanResult,
    MeanSpec,
    NumericSample,
    PopulationVarianceResult,
    PopulationVarianceSpec,
    QuantileResult,
    QuantileSpec,
    compute,
)

from .analysis_models import (
    Comparison,
    GroupAnalysis,
    Metric,
    MetricAnalysis,
    MoneynessBin,
    MoneynessGrouping,
    PairedAnalysis,
    SeriesSummary,
)
from .group_models import GroupResult, GroupTrade, ResearchGroup
from .limits import LIMITS
from .models import TradeReturnError, TradeReturnFailure

QUANTILES = QuantileSpec((0.05, 0.25, 0.50, 0.75, 0.95, 0.99))
_STATISTIC_ERRORS = (CalculationFailure, InvalidSample, InvalidStatisticalSpec)
type TradeMetric = Callable[[GroupTrade], float | None]

_METRICS: tuple[tuple[Metric, str, bool, TradeMetric], ...] = (
    (
        "pnl_points",
        "index_points",
        False,
        lambda t: t.returns.pnl_points if t.returns is not None else None,
    ),
    ("pnl_amount", "CNY", False, lambda t: t.returns.pnl_amount if t.returns is not None else None),
    (
        "notional_return",
        "ratio",
        True,
        lambda t: t.returns.notional_return if t.returns is not None else None,
    ),
    (
        "premium_return",
        "ratio",
        True,
        lambda t: t.returns.premium_return if t.returns is not None else None,
    ),
    (
        "premium_cost_rate",
        "ratio",
        True,
        lambda t: t.returns.premium_cost_rate if t.returns is not None else None,
    ),
    (
        "exit_value_rate",
        "ratio",
        False,
        lambda t: t.returns.exit_value_rate if t.returns is not None else None,
    ),
    ("entry_dte", "calendar_days", True, lambda t: t.entry.dte),
    ("entry_moneyness", "ratio", True, lambda t: t.entry.moneyness),
    ("holding_calendar_days", "calendar_days", False, lambda t: t.holding_calendar_days),
    ("holding_trading_days", "trading_days", False, lambda t: t.holding_trading_days),
    ("entry_premium_points", "index_points", False, lambda t: t.entry.price.value),
    (
        "exit_value_points",
        "index_points",
        False,
        lambda t: t.exit_price.value if t.exit_price is not None else None,
    ),
)


def _summary(sample: NumericSample) -> SeriesSummary:
    quantiles = compute(sample, QUANTILES)
    variance = compute(sample, PopulationVarianceSpec())
    mean = compute(sample, MeanSpec())
    assert isinstance(quantiles, QuantileResult)
    assert isinstance(variance, PopulationVarianceResult)
    assert isinstance(mean, MeanResult)
    p5, p25, p50, p75, p95, p99 = (value for _, value in quantiles.points_and_values)
    return SeriesSummary(
        sample.sample_count,
        sample.unit,
        mean.value,
        p50,
        variance.standard_deviation,
        p5,
        p25,
        p50,
        p75,
        p95,
        p99,
    )


def _edges(lower: float, upper: float) -> tuple[float, ...]:
    if lower == upper:
        above = nextafter(upper, inf)
        return (lower, above) if isfinite(above) else (nextafter(lower, -inf), upper)
    boundaries = [lower]
    for index in range(1, LIMITS.max_bins):
        weight = index / LIMITS.max_bins
        edge = lower * (1 - weight) + upper * weight
        if boundaries[-1] < edge < upper:
            boundaries.append(edge)
    return (*boundaries, upper)


def _metric(
    name: Metric,
    unit: str,
    values: list[float],
    spec: IntervalCountSpec | None = None,
) -> MetricAnalysis:
    if not values:
        return MetricAnalysis(name, unit, None, None)
    unavailable: list[Literal["summary", "distribution"]] = []
    summary = None
    distribution: IntervalCountResult | None = None
    try:
        summary = _summary(NumericSample(values, unit))
    except _STATISTIC_ERRORS:
        unavailable.append("summary")
    if spec is not None:
        try:
            counts = compute(NumericSample(values, unit), spec)
            assert isinstance(counts, IntervalCountResult)
            distribution = counts
        except _STATISTIC_ERRORS:
            unavailable.append("distribution")
    return MetricAnalysis(name, unit, summary, distribution, tuple(unavailable))


def _values(trades: tuple[GroupTrade, ...], read: TradeMetric) -> list[float]:
    values = []
    for trade in trades:
        value = read(trade)
        assert value is not None
        values.append(value)
    return values


def _group_analysis(
    group: GroupResult,
    trades: tuple[GroupTrade, ...],
    metrics: list[MetricAnalysis],
) -> GroupResult:
    count = len(trades)
    entries = {t.entry.coordinate.entry_date for t in trades}
    contracts = {t.entry.coordinate.contract_code for t in trades}
    exits = [t.exit_date for t in trades if t.exit_date is not None]
    win, zero_return, full_loss = _outcome_rates(trades) if count else (None, None, None)
    unavailable: Literal["empty", "unfinished", "failed"] | None = None
    if not count:
        if group.status == "empty":
            unavailable = "empty"
        elif group.accounting and group.accounting.unfinished:
            unavailable = "unfinished"
        else:
            unavailable = "failed"
    analysis = GroupAnalysis(
        count,
        group.status in {"partial", "failed"},
        unavailable,
        len(entries),
        len(contracts),
        (min(entries), max(entries)) if entries else None,
        (min(exits), max(exits)) if exits else None,
        win,
        zero_return,
        full_loss,
        tuple(metrics),
    )
    if any(metric.unavailable for metric in metrics):
        failure = TradeReturnFailure(
            "calculation_failed",
            "One or more statistics could not be represented.",
            stage="analysis",
        )
        return replace(group, status="partial", failure=failure, analysis=analysis)
    return replace(group, analysis=analysis)


def _outcome_rates(trades: tuple[GroupTrade, ...]) -> tuple[float, float, float]:
    pnl = _values(trades, lambda t: t.returns.pnl_points if t.returns is not None else None)
    exit_values = _values(
        trades, lambda t: t.exit_price.value if t.exit_price is not None else None
    )
    count = len(trades)
    return (
        sum(value > 0 for value in pnl) / count,
        sum(value == 0 for value in pnl) / count,
        sum(value == 0 for value in exit_values) / count,
    )


def _coordinate(trade: GroupTrade) -> tuple[str, str, date]:
    key = trade.entry.coordinate
    return key.product_code, key.contract_code, key.entry_date


def _same_entry(left: ResearchGroup, right: ResearchGroup) -> bool:
    return (
        left.call_put == right.call_put
        and left.dte_range == right.dte_range
        and left.moneyness_range == right.moneyness_range
        and left.premium_cost_range == right.premium_cost_range
        and frozenset(left.entry_conditions) == frozenset(right.entry_conditions)
        and left.entry_price == right.entry_price
    )


def _pair(
    comparison: Comparison,
    groups: tuple[GroupResult, ...],
    samples: list[tuple[GroupTrade, ...]],
) -> PairedAnalysis:
    by_id = {g.group.group_id: (g, trades) for g, trades in zip(groups, samples, strict=True)}
    left, left_trades = by_id[comparison.left_group_id]
    right, right_trades = by_id[comparison.right_group_id]
    right_by_key = {_coordinate(trade): trade for trade in right_trades}
    pairs = [
        (trade, right_by_key[key])
        for trade in left_trades
        if (key := _coordinate(trade)) in right_by_key
    ]
    definition: Literal["exit_condition", "research_definition"] = "research_definition"
    if (
        left.accounting is not None
        and right.accounting is not None
        and isinstance(left.group, ResearchGroup)
        and isinstance(right.group, ResearchGroup)
        and _same_entry(left.group, right.group)
        and left.group.active_exit_price == right.group.active_exit_price
        and left.group.exit_condition != right.group.exit_condition
    ):
        definition = "exit_condition"
    paired_left = tuple(trade for trade, _ in pairs)
    paired_right = tuple(trade for _, trade in pairs)
    differences = tuple(
        _metric(
            name,
            unit,
            [
                right_value - left_value
                for left_value, right_value in zip(
                    _values(paired_left, read),
                    _values(paired_right, read),
                    strict=True,
                )
            ],
        )
        for name, unit, _, read in _METRICS
        if name in {"notional_return", "premium_return"}
    )
    return PairedAnalysis(
        comparison,
        definition,
        len(left_trades),
        len(right_trades),
        len(pairs),
        any(group.status in {"partial", "failed"} for group in (left, right)),
        differences,
    )


def _peer_metrics(
    samples: list[tuple[GroupTrade, ...]],
    definitions: tuple[tuple[Metric, str, bool, TradeMetric], ...],
) -> list[list[MetricAnalysis]]:
    metrics: list[list[MetricAnalysis]] = [[] for _ in samples]
    for name, unit, distribute, read in definitions:
        values_by_group = [_values(trades, read) for trades in samples]
        populated = [values for values in values_by_group if values]
        spec = None
        if distribute and populated:
            lower = min(map(min, populated))
            upper = max(map(max, populated))
            spec = IntervalCountSpec(_edges(lower, upper), unit)
        for group_metrics, values in zip(metrics, values_by_group, strict=True):
            group_metrics.append(_metric(name, unit, values, spec))
    return metrics


_BIN_METRICS = tuple(
    (name, unit, name in {"notional_return", "premium_return"}, read)
    for name, unit, _, read in _METRICS
    if name
    in {
        "notional_return",
        "premium_return",
        "premium_cost_rate",
        "exit_value_rate",
        "entry_dte",
        "entry_moneyness",
    }
)


def _bin_bounds(index: int, width: Fraction) -> tuple[float, float]:
    try:
        lower, upper = float(index * width), float((index + 1) * width)
        if isfinite(lower) and isfinite(upper) and lower < upper:
            return lower, upper
    except OverflowError:
        pass
    raise TradeReturnError(
        TradeReturnFailure(
            "calculation_failed",
            "Moneyness interval bounds cannot be represented.",
            "grouping.bin_width",
            "analysis",
        )
    )


def _grouped_analysis(
    groups: tuple[GroupResult, ...],
    samples: list[tuple[GroupTrade, ...]],
    grouping: MoneynessGrouping,
) -> tuple[GroupResult, ...]:
    width = Fraction(str(grouping.bin_width))
    by_bin: dict[int, dict[int, list[GroupTrade]]] = defaultdict(lambda: defaultdict(list))
    for group_index, trades in enumerate(samples):
        for trade in trades:
            index = Fraction(str(trade.entry.moneyness)) // width
            by_bin[index][group_index].append(trade)
    count = sum(map(len, by_bin.values()))
    if count > LIMITS.max_moneyness_group_bins:
        raise TradeReturnError(
            TradeReturnFailure(
                "resource_limit_exceeded",
                f"Populated moneyness group bins ({count:,}) exceed the limit "
                f"({LIMITS.max_moneyness_group_bins:,}).",
                "grouping",
                "resource",
            )
        )
    bins: list[list[MoneynessBin]] = [[] for _ in groups]
    for index, peers in sorted(by_bin.items()):
        lower, upper = _bin_bounds(index, width)
        peer_trades = [tuple(trades) for trades in peers.values()]
        metrics = _peer_metrics(peer_trades, _BIN_METRICS)
        for group_index, trades, values in zip(peers, peer_trades, metrics, strict=True):
            win, _, loss = _outcome_rates(trades)
            bins[group_index].append(
                MoneynessBin(
                    lower,
                    upper,
                    len(trades),
                    len({trade.entry.coordinate.entry_date for trade in trades}),
                    len({trade.entry.coordinate.contract_code for trade in trades}),
                    win,
                    loss,
                    tuple(values),
                )
            )
    results = []
    for group, group_bins in zip(groups, bins, strict=True):
        if any(metric.unavailable for item in group_bins for metric in item.metrics):
            assert group.analysis is not None
            group = replace(
                group,
                status="partial",
                failure=TradeReturnFailure(
                    "calculation_failed",
                    "One or more moneyness statistics could not be represented.",
                    stage="analysis",
                ),
                analysis=replace(group.analysis, incomplete_coverage=True),
            )
        results.append(replace(group, moneyness_bins=tuple(group_bins)))
    return tuple(results)


def analyze(
    groups: tuple[GroupResult, ...],
    comparison: Comparison | None,
    grouping: MoneynessGrouping | None = None,
) -> tuple[tuple[GroupResult, ...], PairedAnalysis | None]:
    samples = [tuple(t for t in group.trades if t.returns is not None) for group in groups]
    metrics = _peer_metrics(samples, _METRICS)
    results = tuple(
        _group_analysis(group, trades, group_metrics)
        for group, trades, group_metrics in zip(groups, samples, metrics, strict=True)
    )
    if grouping is not None:
        results = _grouped_analysis(results, samples, grouping)
    return results, _pair(comparison, results, samples) if comparison else None
