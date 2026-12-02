from dataclasses import replace
from datetime import date, timedelta
from types import SimpleNamespace

import pytest
from test_annualized_basis_distribution import contract, index

from data_lake import CoverageResult
from data_lake.datasets.tushare_equity_index_futures import (
    FuturesDailyExport,
    FuturesDailyRange,
    FuturesDailyScope,
)
from data_lake.datasets.tushare_index_daily import IndexDailyExport, IndexDailyScope
from data_lake.datasets.tushare_trade_calendar import (
    TradeCalendarExport,
    TradeCalendarRange,
    TradeCalendarRecord,
)
from market_research_v2.studies.futures_basis import conditional_forward_return as research
from market_research_v2.studies.futures_basis.conditional_forward_return import (
    case,
    data,
    summaries,
)
from market_research_v2.studies.futures_basis.conditional_forward_return.models import Returns
from market_statistics import CalculationFailure, MeanResult, QuantileResult

FRIDAY = date(2024, 6, 7)
TUESDAY = date(2024, 6, 11)
WEDNESDAY = date(2024, 6, 12)
THURSDAY = date(2024, 6, 13)
EXPIRY = date(2024, 6, 28)
INDEX = "000852.SH"
REQUEST = research.ForwardReturnRequest(-1000, 1000, 1, start_date=FRIDAY, end_date=FRIDAY)


def row(code, day, close, expiry=EXPIRY):
    return replace(contract(code, day, expiry), close=close)


class Market:
    def __init__(self):
        self.opens = {FRIDAY, TUESDAY, WEDNESDAY}
        self.futures = []
        self.index = []
        self.missing = None
        self.calls = []
        self.execution_date = THURSDAY

    def ensure(self, request):
        self.calls.append(("ensure", request))

    def export(self, request):
        self.calls.append(("export", request))
        start, end = request.start_date, request.end_date
        window = data.Window(start, end)
        if isinstance(request, TradeCalendarRange):
            assert request.exchange == "CFFEX"
            days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
            records = tuple(
                TradeCalendarRecord("CFFEX", day, int(day in self.opens), None) for day in days
            )
            return TradeCalendarExport(
                "tushare_trade_calendar",
                "calendar",
                1,
                SimpleNamespace(exchange="CFFEX"),
                window,
                self.coverage(len(days), "calendar"),
                records[:-1] if self.missing == "calendar" else records,
            )
        assert end < self.execution_date
        if isinstance(request, FuturesDailyRange):
            assert request.product_codes == ("IM",)
            return FuturesDailyExport(
                "tushare_equity_index_futures",
                "futures_daily",
                2,
                FuturesDailyScope(("IM",)),
                window,
                self.coverage(sum(start <= day <= end for day in self.opens), "futures"),
                tuple(row for row in self.futures if start <= row.trade_date <= end),
            )
        assert request.index_codes == (INDEX,)
        rows = tuple(row for row in self.index if start <= row.trade_date <= end)
        return IndexDailyExport(
            "tushare_index_daily",
            "index_daily",
            1,
            IndexDailyScope((INDEX,)),
            window,
            self.coverage(len(rows) + (self.missing == "index"), "index"),
            rows,
        )

    def coverage(self, total, stage):
        missing = int(stage == self.missing)
        return CoverageResult(total, total - missing, missing, 0, 0, missing == 0)


@pytest.fixture
def market(monkeypatch):
    fake = Market()
    monkeypatch.setattr(data, "today", lambda: fake.execution_date)
    monkeypatch.setattr(data, "create_calendar_service", lambda: fake)
    monkeypatch.setattr(data, "create_futures_service", lambda: fake)
    monkeypatch.setattr(data, "create_index_service", lambda: fake)
    return fake


@pytest.mark.parametrize(
    "f0,s0,f1,s1,expected",
    [
        (90, 100, 102, 106, (12 / 90, 6 / 90, 6 / 90, 6 / 100)),
        (100, 100, 95, 90, (-5 / 100, 5 / 100, -10 / 100, -10 / 100)),
        (95, 100, 99, 110, (4 / 95, -6 / 95, 10 / 95, 10 / 100)),
        (104, 100, 104, 106, (0, -6 / 104, 6 / 104, 6 / 100)),
        (5, 10, 5000, 10, (999, 999, 0, 0)),
    ],
)
def test_finance_and_fixed_horizon(market, f0, s0, f1, s1, expected):
    market.futures = [row("IM2406.CFX", FRIDAY, f0), row("IM2406.CFX", TUESDAY, f1)]
    market.index = [replace(index(FRIDAY), close=s0), replace(index(TUESDAY), close=s1)]
    result = research.execute(replace(REQUEST, basis_lower_pp=-5000, basis_upper_pp=5000))
    (trace,) = result.trace
    assert trace.terminal_trade_date == TUESDAY
    assert trace.entry_dte == 21
    assert trace.annualized_basis_rate == (f0 - s0) / s0 * 365 / 21
    assert trace.terminal_basis == f1 - s1
    assert trace.returns == Returns(*expected)
    assert result.conditional.statistics.futures_return.median == expected[0]
    assert result.conditional.statistics.futures_return.positive_ratio == int(expected[0] > 0)
    assert result.required_observation_window.end_date == TUESDAY
    assert result.observation_upper_bound is None


def test_groups_equal_weight_trace_and_excess(market):
    market.futures = [
        row("IM2406.CFX", FRIDAY, 90),
        row("IM2407.CFX", FRIDAY, 110),
        row("IM2408.CFX", FRIDAY, 105, expiry=date(2024, 6, 10)),
        row("IM2406.CFX", TUESDAY, 100),
        row("IM2407.CFX", TUESDAY, 99),
    ]
    market.index = [index(FRIDAY), replace(index(TUESDAY), close=105)]
    result = research.execute(replace(REQUEST, basis_upper_pp=0))
    assert result.candidate_count == result.admissible_count == result.dte_included_count == 3
    assert result.benchmark.sample_count == 2 and result.benchmark.distinct_entry_date_count == 1
    assert result.conditional.sample_count == 1
    assert [item.conditional_member for item in result.trace] == [True, False, False]
    assert result.trace[-1].forward_status == "terminal_beyond_lifecycle"
    assert result.benchmark.forward_exclusions["terminal_beyond_lifecycle"] == 1
    assert result.benchmark.entry_composition.min_dte == 3
    assert result.benchmark.retained_composition.min_dte == 21
    assert result.benchmark.retained_composition.entry_count_by_year == {2024: 2}
    expected_mean = (10 / 90 - 0.1) / 2
    assert result.benchmark.statistics.futures_return.mean == pytest.approx(expected_mean)
    assert result.benchmark.statistics.futures_return.median == pytest.approx(expected_mean)
    assert result.excess.futures_return == pytest.approx(10 / 90 - expected_mean)
    assert result.excess.futures_return == pytest.approx(
        result.excess.basis_contribution + result.excess.index_contribution,
    )
    market.futures[3] = replace(market.futures[3], close=75)
    later = research.execute(replace(REQUEST, basis_upper_pp=0))
    assert [item.conditional_member for item in later.trace] == [True, False, False]


def test_latest_endpoint_and_one_short(market):
    market.execution_date = WEDNESDAY
    market.futures = [row("IM2406.CFX", FRIDAY, 90), row("IM2406.CFX", TUESDAY, 100)]
    market.index = [index(FRIDAY), index(TUESDAY)]
    result = research.execute(replace(REQUEST, end_date=TUESDAY))
    assert result.observation_upper_bound == TUESDAY
    assert result.trace[0].terminal_trade_date == TUESDAY
    assert result.trace[1].terminal_trade_date is None
    assert result.trace[1].forward_status == "horizon_not_observable"
    short = research.execute(replace(REQUEST, forward_horizon=2))
    assert short.trace[0].forward_status == "horizon_not_observable"
    assert short.benchmark.status == "empty" and short.trace
    assert short.unavailable_reason == "conditional_empty"


def test_two_open_days_and_expiry_endpoint(market):
    market.futures = [
        row("IM2406.CFX", FRIDAY, 90, WEDNESDAY),
        row("IM2406.CFX", TUESDAY, 97, WEDNESDAY),
        row("IM2406.CFX", WEDNESDAY, 98, WEDNESDAY),
    ]
    market.index = [index(FRIDAY), index(WEDNESDAY)]
    result = research.execute(replace(REQUEST, forward_horizon=2))
    assert result.trace[0].terminal_trade_date == WEDNESDAY
    assert result.benchmark.sample_count == 1


def test_execution_day_closed_empty_or_open_invalid(market):
    closed = date(2024, 6, 10)
    market.execution_date = closed
    result = research.execute(replace(REQUEST, start_date=closed, end_date=closed))
    assert not result.trace and not result.cffex_open_date_count
    assert result.coverage.futures.status == result.coverage.index.status == "not_requested"
    market.opens.add(closed)
    with pytest.raises(research.ForwardReturnError) as failure:
        research.execute(replace(REQUEST, end_date=closed))
    assert failure.value.kind == "invalid_request" and failure.value.param == "end_date"
    assert all(isinstance(item, TradeCalendarRange) for _, item in market.calls)


def test_closed_execution_boundary_does_not_request_today_prices(market):
    market.execution_date = date(2024, 6, 10)
    market.futures = [row("IM2406.CFX", FRIDAY, 90)]
    market.index = [index(FRIDAY)]
    result = research.execute(replace(REQUEST, end_date=market.execution_date))
    assert result.trace[0].forward_status == "horizon_not_observable"
    assert result.entry_window.end_date == market.execution_date
    assert result.required_observation_window.end_date == FRIDAY


def test_empty_futures_export_skips_index(market):
    result = research.execute(REQUEST)
    assert result.candidate_count == result.benchmark.sample_count == 0
    assert result.coverage.futures.status == "complete"
    assert result.coverage.index.status == "not_requested"
    assert result.coverage.index.requested_units is None


def test_only_expired_candidates_skip_index(market):
    market.futures = [row("IM2406.CFX", FRIDAY, 90, FRIDAY)]
    result = research.execute(REQUEST)
    assert result.candidate_count == result.entry_exclusions["nonpositive_dte"] == 1
    assert result.coverage.index.status == "not_requested"


def test_empty_conditional_and_missing_terminal_price(market):
    market.futures = [row("IM2406.CFX", FRIDAY, 90), row("IM2406.CFX", TUESDAY, 95)]
    market.index = [index(FRIDAY), index(TUESDAY)]
    only_benchmark = research.execute(replace(REQUEST, basis_lower_pp=0))
    assert only_benchmark.conditional.status == "empty" and only_benchmark.benchmark.status == "ok"
    assert only_benchmark.excess is None
    assert only_benchmark.unavailable_reason == "conditional_empty"
    market.index.pop()
    missing = research.execute(REQUEST)
    assert missing.trace[0].forward_status == "terminal_index_unavailable"
    market.futures.pop()
    with pytest.raises(research.ForwardReturnError, match="unavailable") as error:
        research.execute(REQUEST)
    assert error.value.kind == "upstream_unavailable" and error.value.stage == "futures"


def test_statistics_failure_isolated(market, monkeypatch):
    market.futures = [
        row("IM2406.CFX", FRIDAY, 95),
        row("IM2407.CFX", FRIDAY, 100),
        row("IM2406.CFX", TUESDAY, 105),
        row("IM2407.CFX", TUESDAY, 105),
    ]
    market.index = [index(FRIDAY), index(TUESDAY)]
    compute = summaries.compute

    def fail_one(sample, spec):
        if sample.sample_count == 1:
            raise CalculationFailure(spec.method, "internal details")
        return compute(sample, spec)

    monkeypatch.setattr(summaries, "compute", fail_one)
    result = research.execute(replace(REQUEST, basis_upper_pp=-1))
    assert result.conditional.status == "statistics_failed"
    assert result.conditional.statistics_failure.method == "mean"
    assert result.benchmark.status == "ok" and len(result.trace) == 2
    assert result.unavailable_reason == "conditional_statistics_failed"


@pytest.mark.parametrize("point", [None, 0.05, 0.25, 0.5, 0.75, 0.95])
@pytest.mark.parametrize("group_size", [2, 3])
def test_rejects_statistics_inconsistent_with_retained_trace(
    market, monkeypatch, point, group_size
):
    market.futures = [
        row(code, day, close)
        for code, initial, terminal in (
            ("IM2406.CFX", 95, 100),
            ("IM2407.CFX", 90, 110),
            ("IM2408.CFX", 100, 132),
        )
        for day, close in ((FRIDAY, initial), (TUESDAY, terminal))
    ]
    market.index = [index(FRIDAY), index(TUESDAY)]
    request = replace(REQUEST, basis_upper_pp=-1)
    result = research.execute(request)
    assert (result.conditional.sample_count, result.benchmark.sample_count) == (2, 3)
    compute = summaries.compute

    def corrupt(sample, spec):
        result = compute(sample, spec)
        if sample.sample_count != group_size:
            return result
        if (
            point is None
            and isinstance(result, MeanResult)
            and sample.unit == "decimal_ratio_initial_index_close"
        ):
            return replace(result, value=result.value + 0.01)
        if isinstance(result, QuantileResult):
            points = result.points_and_values
            return replace(
                result,
                points_and_values=tuple(
                    (p, (value + points[i - 1][1]) / 2 if p == point else value)
                    for i, (p, value) in enumerate(points)
                ),
            )
        return result

    monkeypatch.setattr(summaries, "compute", corrupt)
    with pytest.raises(research.ForwardReturnError) as error:
        research.execute(request)
    assert error.value.kind == "calculation_failed"
    assert str(error.value) == "Invalid statistics for retained samples."


@pytest.mark.parametrize("stage", ["calendar", "futures", "index"])
def test_incomplete_coverage_fails(market, stage):
    market.missing = stage
    market.futures = [row("IM2406.CFX", FRIDAY, 90)]
    with pytest.raises(research.ForwardReturnError) as failure:
        research.execute(REQUEST)
    assert failure.value.kind == "coverage_insufficient" and failure.value.stage == stage
    coverage = failure.value.coverage
    window = coverage.calendar[0] if stage == "calendar" else getattr(coverage, stage)
    assert window.status == "incomplete"


@pytest.mark.parametrize("horizon", [0, 251, True, 1.0])
def test_invalid_horizon_precedes_data_access(market, horizon):
    with pytest.raises(research.ForwardReturnError) as failure:
        research.execute(replace(REQUEST, forward_horizon=horizon))
    assert failure.value.kind == "invalid_request" and not market.calls


def test_resource_limit_precedes_terminal_derivation(market, monkeypatch):
    market.futures = [row("IM2406.CFX", FRIDAY, 90), row("IM2407.CFX", FRIDAY, 110)]
    market.index = [index(FRIDAY)]
    monkeypatch.setattr(case, "MAX_SAMPLES", 1)
    with pytest.raises(research.ForwardReturnError) as failure:
        research.execute(REQUEST)
    assert failure.value.kind == "resource_limit_exceeded"


def test_overflow_is_calculation_failure(market):
    market.futures = [row("IM2406.CFX", FRIDAY, 1e308)]
    market.index = [replace(index(FRIDAY), close=1e-300)]
    with pytest.raises(research.ForwardReturnError) as failure:
        research.execute(REQUEST)
    assert failure.value.kind == "calculation_failed"


def test_metadata_is_read_only_and_end_defaults_to_proved_upper_bound(market):
    metadata = research.get_metadata()
    assert metadata.observation_upper_bound == WEDNESDAY and metadata.default_product == "IM"
    assert len(market.calls) == 1 and market.calls[0][0] == "export"
    result = research.execute(replace(REQUEST, end_date=None))
    assert result.entry_window.end_date == WEDNESDAY
    market.missing = "calendar"
    market.calls.clear()
    assert research.get_metadata().calendar_status == "coverage_insufficient"
    assert len(market.calls) == 1 and market.calls[0][0] == "export"


@pytest.fixture
def distribution_market(market):
    market.futures = [
        row("IM2406.CFX", FRIDAY, 100),
        row("IM2407.CFX", FRIDAY, 110),
        row("IM2408.CFX", FRIDAY, 105, expiry=date(2024, 6, 10)),
        row("IM2406.CFX", TUESDAY, 100),
        row("IM2407.CFX", TUESDAY, 99),
    ]
    market.index = [index(FRIDAY), index(TUESDAY)]
    return replace(REQUEST, basis_upper_pp=0)


@pytest.mark.parametrize("chart", [
    research.ChartConfig("histogram"),
    research.ChartConfig("histogram", bin_width_pp=2),
    research.ChartConfig("kde"),
    research.ChartConfig("kde", bandwidth_pp=2),
])
def test_distribution_uses_existing_trace_and_preserves_study(distribution_market, chart):
    request = distribution_market
    baseline = research.execute(request)
    result = research.execute(replace(request, chart=chart))
    assert baseline.distribution is None
    assert replace(result, distribution=None) == baseline
    projection = result.distribution
    assert projection.chart_mode == chart.chart_mode
    groups = projection.dimensions
    for chart in (groups.futures_return, groups.basis_contribution, groups.index_contribution):
        assert chart.conditional.status == chart.benchmark.status == "ok"
        if projection.chart_mode == "histogram":
            assert chart.bin_index_by_trace[-1] is None
            assert all(index is not None for index in chart.bin_index_by_trace[:2])
            assert sum(item.count for item in chart.benchmark.histogram) == 2
            assert sum(item.count for item in chart.conditional.histogram) == 1
            assert sum(item.frequency for item in chart.benchmark.histogram) == 1
            assert sum(item.frequency for item in chart.conditional.histogram) == 1
        else:
            assert len(chart.kde_grid) == len(chart.conditional.kde_density) == 513
            assert len(chart.benchmark.kde_density) == 513
            assert min(chart.benchmark.kde_density) >= 0
            assert chart.bin_index_by_trace is None


@pytest.mark.parametrize(("chart", "field"), [
    (research.ChartConfig("histogram", bin_width_pp=0), "bin_width_pp"),
    (research.ChartConfig("histogram", bin_width_pp=True), "bin_width_pp"),
    (research.ChartConfig("kde", bandwidth_pp=None), "bandwidth_pp"),
    (research.ChartConfig("kde", bandwidth_pp=5e-324), "bandwidth_pp"),
    (research.ChartConfig("kde", bandwidth_pp=10**400), "bandwidth_pp"),
    (research.ChartConfig("kde", bin_width_pp=1), "bin_width_pp"),
])
def test_invalid_chart_precedes_data(market, chart, field):
    with pytest.raises(research.ForwardReturnError) as raised:
        research.execute(replace(REQUEST, chart=chart))
    assert raised.value.param == field
    assert not market.calls


def test_chart_local_failures_and_empty_groups(distribution_market, monkeypatch):
    from market_research_v2.studies.futures_basis.conditional_forward_return import distribution

    request = distribution_market
    baseline = research.execute(request)
    original = distribution.compute
    calls = []

    def compute(sample, spec):
        calls.append(spec)
        if len(calls) == 2:
            raise CalculationFailure(spec.method, "internal diagnostic")
        return original(sample, spec)

    monkeypatch.setattr(distribution, "compute", compute)
    assert research.execute(request) == baseline
    assert calls == []
    result = research.execute(replace(request, chart=research.ChartConfig("kde")))
    assert replace(result, distribution=None) == baseline
    dimensions = result.distribution.dimensions
    assert dimensions.futures_return.conditional.status == "ok"
    assert dimensions.futures_return.benchmark.status == "chart_failed"
    assert dimensions.futures_return.benchmark.kde_density is None
    assert "internal diagnostic" not in dimensions.futures_return.benchmark.failure.detail
    assert dimensions.basis_contribution.benchmark.status == "ok"

    result = research.execute(replace(
        request, basis_lower_pp=-999, basis_upper_pp=-900,
        chart=research.ChartConfig("histogram", bin_width_pp=0.001),
    ))
    dimensions = result.distribution.dimensions
    assert dimensions.futures_return.conditional.status == "empty"
    assert dimensions.futures_return.benchmark.status == "chart_failed"
    assert dimensions.futures_return.bin_index_by_trace is None
    assert dimensions.index_contribution.benchmark.status == "ok"
    assert dimensions.index_contribution.bin_index_by_trace == (0, 0, None)


def test_exact_shared_edges_and_kde_budget(distribution_market, monkeypatch):
    from market_research_v2.studies.futures_basis._distribution import bin_indices, histogram_edges
    from market_research_v2.studies.futures_basis.conditional_forward_return import distribution

    edges = histogram_edges(-0.5, 0.5, 0.25, 4)
    assert edges == (-0.5, -0.25, 0.0, 0.25, 0.5)
    assert bin_indices(edges + (0.5,), edges) == (0, 1, 2, 3, 3, 3)
    request = distribution_market
    baseline = research.execute(request)
    trace = [baseline.trace[0]] * 50_000

    def check_budget(sample, spec):
        assert len(sample.values) == 50_000
        assert len(spec.grid) == 171
        raise CalculationFailure(spec.method, "budget probe")

    monkeypatch.setattr(distribution, "compute", check_budget)
    chart = distribution.validate_chart(research.ChartConfig("kde"))
    result = distribution.project_distribution(trace, chart)
    assert len(result.dimensions.futures_return.kde_grid) == 171
    assert result.dimensions.futures_return.benchmark.status == "chart_failed"


def test_unrepresentable_kde_grid_preserves_core(distribution_market, market):
    market.futures[3] = replace(market.futures[3], close=112.5)
    market.futures[4] = replace(market.futures[4], close=123.75)
    request = distribution_market
    baseline = research.execute(request)
    chart = research.ChartConfig("kde", bandwidth_pp=1e-310)
    result = research.execute(replace(request, chart=chart))
    assert replace(result, distribution=None) == baseline
    dimensions = result.distribution.dimensions
    assert dimensions.futures_return.kde_grid is None
    assert not dimensions.futures_return.kde_resolution_limited
    assert dimensions.futures_return.conditional.status == "chart_failed"
