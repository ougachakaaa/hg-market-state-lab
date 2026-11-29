from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from math import nextafter
from types import SimpleNamespace
from typing import Literal

import pytest

from data_lake import CoverageResult, OperationError
from data_lake.datasets.tushare_equity_index_futures import (
    FuturesDailyExport,
    FuturesDailyRange,
    FuturesDailyRow,
    FuturesDailyScope,
)
from data_lake.datasets.tushare_index_daily import (
    IndexDailyExport,
    IndexDailyRange,
    IndexDailyRow,
    IndexDailyScope,
)
from data_lake.datasets.tushare_trade_calendar import TradeCalendarExport, TradeCalendarRecord
from market_research_v2.studies.futures_basis.annualized_basis_distribution import (
    AnnualizedBasisDistributionError,
    AnnualizedBasisDistributionRequest,
    Combination,
    PriceType,
    case,
    data,
    execute,
    get_metadata,
    metadata,
)
from market_research_v2.studies.futures_basis.annualized_basis_distribution.models import Window
from market_statistics import CalculationFailure

FIRST = date(2024, 6, 3)
SECOND = date(2024, 6, 4)
EXPIRY = date(2024, 6, 7)
TODAY = date(2024, 6, 10)
CODE = "000852.SH"


def contract(code: str, day: date, expiry: date = EXPIRY) -> FuturesDailyRow:
    return FuturesDailyRow(
        contract_code=code,
        product_code="IM",
        symbol=code,
        name=code,
        exchange="CFFEX",
        underlying_index_code=CODE,
        trade_unit="unit",
        quote_unit="point",
        delivery_month="202406",
        list_date=date(2024, 1, 1),
        delist_date=expiry,
        last_delivery_date=expiry,
        trade_date=day,
        multiplier=200,
        per_unit=1,
        pre_close=100,
        pre_settle=100,
        open=105,
        high=125,
        low=80,
        close=100,
        settle=110,
        close_change_from_pre_settle=0,
        settle_change_from_pre_settle=10,
        volume=10,
        amount=20,
        open_interest=30,
        open_interest_change=0,
        delivery_settlement_price=1,
    )


def index(day: date) -> IndexDailyRow:
    return IndexDailyRow(
        index_code=CODE,
        symbol="000852",
        name="Index",
        market="CSI",
        publisher=None,
        category=None,
        trade_date=day,
        open=100,
        high=120,
        low=90,
        close=100,
        pre_close=100,
        change=0,
        pct_change=0,
        volume=1,
        amount=1,
    )


@dataclass
class Market:
    futures: list[FuturesDailyRow] = field(
        default_factory=lambda: [
            contract("IM2406.CFX", FIRST),
            contract("IM2407.CFX", FIRST),
            replace(contract("IM2406.CFX", SECOND), close=98),
            contract("IM2406.CFX", EXPIRY),
        ]
    )
    index: list[IndexDailyRow] = field(default_factory=lambda: [index(FIRST), index(SECOND)])
    calls: list[tuple[str, FuturesDailyRange | IndexDailyRange]] = field(default_factory=list)
    incomplete: Literal["futures", "index"] | None = None

    def ensure(self, request: FuturesDailyRange | IndexDailyRange) -> None:
        self.calls.append(("ensure", request))

    def export(
        self, request: FuturesDailyRange | IndexDailyRange
    ) -> FuturesDailyExport | IndexDailyExport:
        self.calls.append(("export", request))
        window = Window(request.start_date, request.end_date)
        if isinstance(request, FuturesDailyRange):
            rows = tuple(
                row
                for row in self.futures
                if window.start_date <= row.trade_date <= window.end_date
            )
            days = len({row.trade_date for row in rows})
            missing = int(self.incomplete == "futures")
            return FuturesDailyExport(
                "tushare_equity_index_futures",
                "futures_daily",
                2,
                FuturesDailyScope(("IM",)),
                window,
                CoverageResult(days + missing, days, missing, 0, 0, not missing),
                rows,
            )
        index_rows = tuple(
            row for row in self.index if window.start_date <= row.trade_date <= window.end_date
        )
        count = len(index_rows)
        missing = int(self.incomplete == "index")
        return IndexDailyExport(
            "tushare_index_daily",
            "index_daily",
            1,
            IndexDailyScope((CODE,)),
            window,
            CoverageResult(count + missing, count, missing, 0, 0, not missing),
            index_rows,
        )


@dataclass
class Calendar:
    missing: set[date] = field(default_factory=set)
    open_days: set[date] = field(default_factory=lambda: {EXPIRY})
    calls: list[str] = field(default_factory=list)
    fail: bool = False
    repair: bool = True

    def export(self, request):
        self.calls.append("export")
        assert request.exchange == "CFFEX"
        assert (request.end_date - request.start_date).days == 30
        if self.fail:
            raise OperationError("/private/path")
        days = [request.start_date + timedelta(days=i) for i in range(31)]
        records = tuple(
            TradeCalendarRecord("CFFEX", day, int(day in self.open_days), None)
            for day in days
            if day not in self.missing
        )
        missing = 31 - len(records)
        return TradeCalendarExport(
            "tushare_trade_calendar",
            "calendar",
            1,
            SimpleNamespace(exchange="CFFEX"),
            Window(request.start_date, request.end_date),
            CoverageResult(31, len(records), missing, 0, 0, not missing),
            records,
        )

    def ensure(self, request):
        self.calls.append("ensure")
        if self.repair:
            self.missing.clear()


@pytest.fixture
def calendar(monkeypatch):
    calendar = Calendar()
    monkeypatch.setattr(metadata, "create_service", lambda: calendar)
    monkeypatch.setattr(metadata, "today", lambda: TODAY)
    return calendar


@pytest.fixture
def market(monkeypatch: pytest.MonkeyPatch, calendar: Calendar) -> Market:
    market = Market()
    monkeypatch.setattr(data, "create_futures_service", lambda: market)
    monkeypatch.setattr(data, "create_index_service", lambda: market)
    monkeypatch.setattr(case, "_today", lambda: TODAY)
    return market


@pytest.mark.parametrize(
    ("price", "difference", "index_price"),
    [
        ("open", 5, 100),
        ("high", 5, 120),
        ("low", -10, 90),
        ("close", 0, 100),
        ("settle", 10, 100),
    ],
)
def test_all_price_types_and_natural_dte(
    market: Market,
    price: PriceType,
    difference: float,
    index_price: float,
) -> None:
    result = execute(
        AnnualizedBasisDistributionRequest(
            (Combination("one", "same", FIRST, SECOND, 4, 4),),
            price_type=price,
            bin_width_pp=10,
        )
    )
    (group,) = result.combinations
    assert group.sample_count == 2
    assert group.descriptive is not None and group.histogram is not None
    expected = difference / index_price * 365 / (EXPIRY - FIRST).days
    assert group.descriptive.min == group.descriptive.max == expected
    assert group.descriptive.variance == 0
    assert sum(item.count for item in group.histogram) == 2
    assert sum(item.frequency for item in group.histogram) == 1


def test_shared_preparation_binning_and_independent_filters(market: Market) -> None:
    combinations = (
        Combination("a", "same", FIRST, SECOND),
        Combination("b", "same", SECOND, EXPIRY, 3, 3),
        Combination("c", "empty", FIRST, EXPIRY, 0, 0),
    )
    request = AnnualizedBasisDistributionRequest(combinations)
    result = execute(request)
    assert [operation for operation, _ in market.calls] == ["ensure", "export", "ensure", "export"]
    assert market.calls[0][1] == FuturesDailyRange(("IM",), FIRST, EXPIRY)
    assert market.calls[2][1] == IndexDailyRange((CODE,), FIRST, SECOND)
    assert result.coverage.exclusions.nonpositive_dte == 1
    assert result.coverage.observation_window == Window(FIRST, SECOND)
    assert [group.id for group in result.combinations] == ["a", "b", "c"]
    first, second, empty = result.combinations
    assert [first.sample_count, second.sample_count, empty.sample_count] == [3, 1, 0]
    assert first.histogram is not None and second.histogram is not None
    assert len(first.histogram) == len(second.histogram) == len(result.histogram_edges) - 1
    assert sum(item.count for item in first.histogram) == 3
    assert sum(item.count for item in second.histogram) == 1
    assert any(item.count == 0 for item in first.histogram)
    assert first.descriptive is not None
    assert first.descriptive.mean == pytest.approx((-0.02 * 365 / 3) / 3)
    assert first.descriptive.p50 == first.descriptive.max == 0
    assert empty.status == "empty" and empty.histogram is None and empty.failure is None

    wider = execute(replace(request, bin_width_pp=2))
    assert wider.histogram_edges != result.histogram_edges
    assert [x.descriptive for x in wider.combinations] == [
        x.descriptive for x in result.combinations
    ]


def test_default_empty_and_disjoint_windows(market: Market) -> None:
    prior = date(2020, 1, 1)
    with pytest.raises(AnnualizedBasisDistributionError) as caught:
        execute(AnnualizedBasisDistributionRequest((Combination("a", "A", end_date=prior),)))
    assert caught.value.kind == "invalid_request" and caught.value.combination_id == "a"
    assert market.calls == []
    empty = execute(AnnualizedBasisDistributionRequest((Combination("a", "A", TODAY, TODAY),)))
    assert empty.histogram_edges == () and empty.combinations[0].status == "empty"
    market.calls.clear()
    result = execute(
        AnnualizedBasisDistributionRequest(
            (
                Combination("a", "default"),
                Combination("b", "today", TODAY, TODAY),
            )
        )
    )
    assert result.combinations[0].effective_window == Window(
        date(2022, 7, 22), TODAY - timedelta(days=3)
    )
    assert result.combinations[1].effective_window == Window(TODAY, TODAY)
    assert market.calls[0][1].end_date == EXPIRY
    assert market.calls[-1][1].end_date == TODAY
    market.calls.clear()
    execute(
        AnnualizedBasisDistributionRequest(
            (
                Combination("a", "A", FIRST, FIRST),
                Combination("b", "B", EXPIRY, EXPIRY),
            )
        )
    )
    windows = [request for operation, request in market.calls if operation == "ensure"]
    assert windows == [
        FuturesDailyRange(("IM",), FIRST, FIRST),
        IndexDailyRange((CODE,), FIRST, FIRST),
        FuturesDailyRange(("IM",), EXPIRY, EXPIRY),
    ]


@pytest.mark.parametrize("upstream", ["futures", "index"])
def test_reports_incomplete_public_coverage(
    market: Market, upstream: Literal["futures", "index"]
) -> None:
    market.incomplete = upstream
    with pytest.raises(AnnualizedBasisDistributionError) as caught:
        execute(AnnualizedBasisDistributionRequest((Combination("a", "A", FIRST, FIRST),)))
    assert caught.value.kind == "coverage_insufficient"
    assert caught.value.coverage is not None
    assert getattr(caught.value.coverage, upstream)[0].missing_units == 1


def test_missing_index_row_and_duplicate_contract_day(market: Market) -> None:
    request = AnnualizedBasisDistributionRequest((Combination("a", "A", FIRST, FIRST),))
    market.index.clear()
    with pytest.raises(AnnualizedBasisDistributionError) as caught:
        execute(request)
    assert caught.value.kind == "coverage_insufficient"
    market.futures.append(market.futures[0])
    with pytest.raises(AnnualizedBasisDistributionError) as caught:
        execute(request)
    assert caught.value.kind == "upstream_unavailable"


def test_operation_failure_is_sanitized(market: Market, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*args: object) -> None:
        raise OperationError("/private/source/path")

    monkeypatch.setattr(market, "ensure", fail)
    with pytest.raises(AnnualizedBasisDistributionError) as caught:
        execute(AnnualizedBasisDistributionRequest((Combination("a", "A", FIRST, FIRST),)))
    assert caught.value.kind == "upstream_unavailable"
    assert "private" not in caught.value.detail


@pytest.mark.parametrize(
    "combination",
    [
        Combination("", "A"),
        Combination("a", ""),
        Combination("a", "A", SECOND, FIRST),
        Combination("a", "A", TODAY + timedelta(days=1)),
        Combination("a", "A", min_dte=-1),
        Combination("a", "A", min_dte=4, max_dte=3),
    ],
)
def test_invalid_parameters_precede_data(market: Market, combination: Combination) -> None:
    with pytest.raises(AnnualizedBasisDistributionError) as caught:
        execute(AnnualizedBasisDistributionRequest((combination,)))
    assert caught.value.kind == "invalid_request"
    assert not market.calls


def test_duplicate_ids_and_unrepresentable_width_precede_data(market: Market) -> None:
    request = AnnualizedBasisDistributionRequest((Combination("a", "A"), Combination("a", "B")))
    with pytest.raises(AnnualizedBasisDistributionError, match="unique"):
        execute(request)
    with pytest.raises(AnnualizedBasisDistributionError) as caught:
        execute(
            replace(request, combinations=request.combinations[:1], bin_width_pp=nextafter(0, 1))
        )
    assert caught.value.kind == "invalid_bin_width"
    assert not market.calls


def test_bin_guard_and_rounded_edge_identity() -> None:
    assert case._edges([(0.0, 1.0)], 0.125) == tuple(i / 8 for i in range(9))
    assert len(case._edges([(0.0, 125.0)], 0.125)) == 1001
    assert case._edges([(0.0,)], 0.01) == (0, 0.01)
    with pytest.raises(AnnualizedBasisDistributionError, match="1,000"):
        case._edges([(0.0, nextafter(125.0, 126.0))], 0.125)
    with pytest.raises(AnnualizedBasisDistributionError):
        case._edges([(1e308,)], nextafter(0, 1))


def test_one_statistics_failure_keeps_other_group_and_common_edges(
    market: Market,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    compute = case.compute

    def fail_selected(sample, spec):
        if sample.values == (-0.02 * 365 / 3,) and spec.method == "mean":
            raise CalculationFailure("mean", "private backend error")
        return compute(sample, spec)

    monkeypatch.setattr(case, "compute", fail_selected)
    result = execute(
        AnnualizedBasisDistributionRequest(
            (
                Combination("a", "A", FIRST, FIRST),
                Combination("b", "B", SECOND, SECOND),
            )
        )
    )
    assert result.histogram_edges[0] <= -0.02 * 365 / 3
    first, second = result.combinations
    assert first.status == "ok"
    assert second.status == "statistics_failed" and second.sample_count == 1
    assert second.descriptive is None and second.histogram is None
    assert second.failure is not None and second.failure.method == "mean"
    assert "private" not in second.failure.detail
    assert [ref.selection for ref in second.sample_references] == ["retained"]
    assert second.sample_references[0].bin_index is None


def test_quality_exclusions_count_first_reason_only(market: Market) -> None:
    market.futures.extend(
        [
            replace(contract("D1", FIRST, FIRST - timedelta(days=1)), close=0),
            replace(contract("D2", FIRST, FIRST), close=0),
            replace(contract("D3", FIRST), close=0),
            contract("D4", FIRST + timedelta(days=2)),
            replace(contract("D5", FIRST + timedelta(days=3)), close=1e308),
        ]
    )
    market.index.extend(
        [
            replace(index(FIRST + timedelta(days=2)), close=0),
            replace(index(FIRST + timedelta(days=3)), close=0.1),
        ]
    )
    result = execute(AnnualizedBasisDistributionRequest((Combination("a", "A", FIRST, EXPIRY),)))
    exclusions = result.coverage.exclusions
    assert (
        exclusions.outside_lifecycle,
        exclusions.nonpositive_dte,
        exclusions.invalid_futures_price,
        exclusions.invalid_index_price,
        exclusions.nonfinite_rate,
    ) == (1, 2, 1, 1, 1)
    assert result.combinations[0].sample_count == 3


def test_inconsistent_underlying_is_upstream_failure(market: Market) -> None:
    market.futures[1] = replace(market.futures[1], underlying_index_code="000300.SH")
    with pytest.raises(AnnualizedBasisDistributionError) as caught:
        execute(AnnualizedBasisDistributionRequest((Combination("a", "A", FIRST, FIRST),)))
    assert caught.value.kind == "upstream_unavailable"
    assert [operation for operation, _ in market.calls] == ["ensure", "export"]


def test_metadata_read_only_proof_and_execute_repair(calendar, market, monkeypatch):
    calendar.missing.add(TODAY - timedelta(days=15))
    data = get_metadata()
    assert calendar.calls == ["export"]
    assert data.calendar_status == "available"
    assert data.previous_cffex_trading_day == EXPIRY
    assert [p.listing_date for p in data.products][-1] == date(2022, 7, 22)
    assert data.defaults.min_dte == 4 and data.defaults.max_dte is None

    calendar.missing.add(TODAY - timedelta(days=1))
    assert get_metadata().calendar_status == "coverage_insufficient"
    assert calendar.calls == ["export", "export"] and not market.calls
    tomorrow = TODAY + timedelta(days=1)
    monkeypatch.setattr(case, "_today", lambda: tomorrow)
    result = execute(AnnualizedBasisDistributionRequest((Combination("a", "A"),)))
    assert calendar.calls[-3:] == ["export", "ensure", "export"]
    assert result.execution_date == tomorrow
    assert result.combinations[0].effective_window.end_date == EXPIRY
    assert result.coverage.calendar.end_date == TODAY
    assert result.coverage.calendar.requested_units == 31


def test_calendar_failure_and_explicit_window(calendar, market):
    request = AnnualizedBasisDistributionRequest((Combination("a", "A"),))
    calendar.open_days.clear()
    assert get_metadata().calendar_status == "coverage_insufficient"
    with pytest.raises(AnnualizedBasisDistributionError) as caught:
        execute(request)
    assert caught.value.kind == "coverage_insufficient" and caught.value.stage == "calendar"
    assert caught.value.coverage.calendar.complete
    assert not market.calls
    calendar.fail = True
    assert get_metadata().calendar_status == "upstream_unavailable"
    with pytest.raises(AnnualizedBasisDistributionError) as caught:
        execute(request)
    assert caught.value.kind == "upstream_unavailable" and caught.value.stage == "calendar"
    assert "private" not in caught.value.detail
    calls = calendar.calls.copy()
    assert (
        execute(replace(request, combinations=(Combination("a", "A", TODAY, TODAY),)))
        .combinations[0]
        .status
        == "empty"
    )
    assert calendar.calls == calls


def test_trimming_ties_traceability_and_mode_independence(market):
    market.futures[0], market.futures[1] = market.futures[1], market.futures[0]
    request = AnnualizedBasisDistributionRequest(
        (
            Combination("a", "A", FIRST, SECOND),
            Combination("b", "B", FIRST, FIRST),
        ),
        lower_tail_exclusion_pct=34,
        upper_tail_exclusion_pct=34,
    )
    histogram = execute(request)
    wider = execute(replace(request, bin_width_pp=2))
    kde = execute(replace(request, chart_mode="kde", bandwidth_pp=0.5))
    assert histogram.observations == kde.observations == wider.observations
    assert [o.identity for o in histogram.observations] == [
        ("IM2406.CFX", FIRST),
        ("IM2406.CFX", SECOND),
        ("IM2407.CFX", FIRST),
    ]
    first, second = histogram.combinations
    assert first.original_sample_count == 3 and first.sample_count == 1
    assert first.lower_excluded_pct == first.upper_excluded_pct == 100 / 3
    assert [(r.observation_index, r.selection, r.bin_index) for r in first.sample_references] == [
        (0, "retained", 0),
        (1, "lower_excluded", None),
        (2, "upper_excluded", None),
    ]
    assert [r.selection for r in second.sample_references] == ["retained", "retained"]
    assert (first.observed_dte_range.min, first.observed_dte_range.max) == (3, 4)
    assert {len(group.kde_density) for group in kde.combinations} == {513}
    assert len(kde.kde_grid) == 513 and not kde.kde_resolution_limited
    for h, w, k in zip(histogram.combinations, wider.combinations, kde.combinations, strict=True):
        assert h.descriptive == w.descriptive == k.descriptive
        assert (
            tuple(replace(ref, bin_index=None) for ref in h.sample_references)
            == k.sample_references
        )
        for i, bin in enumerate(h.histogram):
            assert bin.count == sum(ref.bin_index == i for ref in h.sample_references)
    sample = histogram.observations[1]
    assert sample.dte == (sample.delist_date - sample.trade_date).days
    assert sample.underlying_index_code == CODE
    assert sample.futures_price == 98 and sample.index_reference_price == 100
    assert sample.basis == -2 and sample.basis_rate == -0.02
    assert sample.annualized_basis_rate == -0.02 * 365 / 3


def test_kde_grid_resolution_and_empty(market):
    request = AnnualizedBasisDistributionRequest(
        (Combination("a", "A", FIRST, SECOND),),
        chart_mode="kde",
        bandwidth_pp=0.01,
    )
    result = execute(request)
    assert result.kde_resolution_limited
    assert result.kde_grid[0] == pytest.approx(-0.02 * 365 / 3 - 4 * 0.0001)
    assert result.kde_grid[-1] == pytest.approx(4 * 0.0001)
    empty = execute(replace(request, combinations=(Combination("a", "A", FIRST, SECOND, 999),)))
    assert not empty.kde_grid and not empty.kde_resolution_limited
    assert empty.combinations[0].observed_dte_range.max == 4
    with pytest.raises(AnnualizedBasisDistributionError) as caught:
        execute(
            replace(
                request, bandwidth_pp=1e-100, combinations=(Combination("a", "A", SECOND, SECOND),)
            )
        )
    assert caught.value.kind == "calculation_failed"


@pytest.mark.parametrize("field", ["max_observations", "max_sample_references"])
def test_selection_capacity(field, market, monkeypatch):
    monkeypatch.setattr(case, "CONSTRAINTS", replace(case.CONSTRAINTS, **{field: 2}))
    request = AnnualizedBasisDistributionRequest((Combination("a", "A", FIRST, FIRST),))
    assert execute(request).combinations[0].sample_count == 2
    with pytest.raises(AnnualizedBasisDistributionError) as caught:
        execute(
            replace(
                request,
                combinations=(
                    Combination("a", "A", FIRST, SECOND),
                    Combination("b", "B", FIRST, SECOND),
                ),
            )
        )
    assert caught.value.kind == "resource_limit_exceeded"


@pytest.mark.parametrize(
    ("changes", "kind"),
    [
        ({"chart_mode": "kde", "bin_width_pp": 1}, "invalid_request"),
        ({"bandwidth_pp": 1}, "invalid_request"),
        ({"bin_width_pp": None}, "invalid_request"),
        ({"chart_mode": "kde", "bandwidth_pp": False}, "invalid_request"),
        ({"chart_mode": "kde", "bandwidth_pp": nextafter(0, 1)}, "invalid_request"),
        ({"lower_tail_exclusion_pct": 50, "upper_tail_exclusion_pct": 50}, "invalid_request"),
        ({"lower_tail_exclusion_pct": float("nan")}, "invalid_request"),
        ({"combinations": tuple(Combination(str(i), "A") for i in range(33))}, "invalid_request"),
    ],
)
def test_mode_tail_and_capacity_validation_precede_data(changes, kind, market, calendar):
    request = AnnualizedBasisDistributionRequest((Combination("a", "A", FIRST),))
    with pytest.raises(AnnualizedBasisDistributionError) as caught:
        execute(replace(request, **changes))
    assert caught.value.kind == kind
    assert not market.calls and not calendar.calls


def test_tail_exact_decimal_count_and_sum(market):
    assert case._tail(33.33333333333333, "lower") * 3 < 100
    request = AnnualizedBasisDistributionRequest(
        (Combination("a", "A", FIRST, SECOND),),
        lower_tail_exclusion_pct=33.33333333333333,
        upper_tail_exclusion_pct=66.66666666666666,
    )
    group = execute(request).combinations[0]
    assert (group.lower_excluded_count, group.upper_excluded_count, group.sample_count) == (0, 1, 2)
