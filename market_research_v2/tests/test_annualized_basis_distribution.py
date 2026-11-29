from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from math import nextafter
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
from market_research_v2.studies.futures_basis.annualized_basis_distribution import (
    AnnualizedBasisDistributionError,
    AnnualizedBasisDistributionRequest,
    Combination,
    PriceType,
    case,
    data,
    execute,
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


@pytest.fixture
def market(monkeypatch: pytest.MonkeyPatch) -> Market:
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
    empty = execute(AnnualizedBasisDistributionRequest((Combination("a", "A", end_date=prior),)))
    assert empty.histogram_edges == () and market.calls == []
    assert empty.combinations[0].effective_window is None
    result = execute(
        AnnualizedBasisDistributionRequest(
            (
                Combination("a", "default"),
                Combination("b", "today", TODAY, TODAY),
            )
        )
    )
    assert result.combinations[0].effective_window == Window(
        date(2022, 7, 22), TODAY - timedelta(days=1)
    )
    assert result.combinations[1].effective_window == Window(TODAY, TODAY)
    assert market.calls[0][1].end_date == TODAY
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
        execute(replace(request, bin_width_pp=nextafter(0, 1)))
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


def test_quality_exclusions_count_first_reason_only(market: Market) -> None:
    market.futures.extend([
        replace(contract("D1", FIRST, FIRST - timedelta(days=1)), close=0),
        replace(contract("D2", FIRST, FIRST), close=0),
        replace(contract("D3", FIRST), close=0),
        contract("D4", FIRST + timedelta(days=2)),
        replace(contract("D5", FIRST + timedelta(days=3)), close=1e308),
    ])
    market.index.extend([
        replace(index(FIRST + timedelta(days=2)), close=0),
        replace(index(FIRST + timedelta(days=3)), close=0.1),
    ])
    result = execute(AnnualizedBasisDistributionRequest((
        Combination("a", "A", FIRST, EXPIRY),
    )))
    exclusions = result.coverage.exclusions
    assert (
        exclusions.outside_lifecycle, exclusions.nonpositive_dte,
        exclusions.invalid_futures_price, exclusions.invalid_index_price, exclusions.nonfinite_rate,
    ) == (1, 2, 1, 1, 1)
    assert result.combinations[0].sample_count == 3


def test_inconsistent_underlying_is_upstream_failure(market: Market) -> None:
    market.futures[1] = replace(market.futures[1], underlying_index_code="000300.SH")
    with pytest.raises(AnnualizedBasisDistributionError) as caught:
        execute(AnnualizedBasisDistributionRequest((Combination("a", "A", FIRST, FIRST),)))
    assert caught.value.kind == "upstream_unavailable"
    assert [operation for operation, _ in market.calls] == ["ensure", "export"]
