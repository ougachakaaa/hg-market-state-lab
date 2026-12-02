"""Historical read fixtures through the three public Export boundaries."""

from dataclasses import replace
from datetime import date, datetime, timedelta
from math import log

import pytest

from calendar_spread_fixtures import AFTER, DAY, UNDERLYING, Services, coverage, future
from data_lake import CacheIncompatibleError, InvalidRequestError, OperationError
from data_lake.datasets.tushare_index_daily import IndexDailyRange
from data_lake.datasets.tushare_trade_calendar import TradeCalendarRange
from data_snapshot.products import futures_calendar_spread as product
from data_snapshot.products.futures_calendar_spread import history
from test_calendar_spread_daily_index import ReferenceServices

STARTS = {
    "IF": date(2010, 4, 16), "IH": date(2015, 4, 16),
    "IC": date(2015, 4, 16), "IM": date(2022, 7, 22),
}
THURSDAY = DAY - timedelta(days=1)
TUESDAY = AFTER + timedelta(days=1)
WEDNESDAY = AFTER + timedelta(days=2)


class HistoryExports:
    def __init__(self, code="IM"):
        base = Services(THURSDAY, WEDNESDAY, code)
        reference = ReferenceServices(code)
        self.calendars = {"CFFEX": base.calendar, "SSE": reference.sse}
        self.calendar_rows = {
            exchange: tuple(replace(row, exchange=exchange) for row in base.calendar.records)
            for exchange in self.calendars
        }
        self.futures = base.futures
        self.index = reference.index
        self.futures_rows = base.futures.records
        self.index_rows = tuple(
            replace(reference.index.records[0], trade_date=day, close=100.0)
            for day in (THURSDAY, DAY, AFTER, TUESDAY, WEDNESDAY)
        )
        self.calls = []
        self.errors = {}
        self.missing_futures = set()

    def export(self, request):
        self.calls.append(request)
        window = self.futures.window
        view_window = replace(window, start_date=request.start_date, end_date=request.end_date)
        if isinstance(request, TradeCalendarRange):
            dep = request.exchange
            view = self.calendars[dep]
            rows = self.calendar_rows[dep]
            target = (request.end_date - request.start_date).days + 1
        else:
            index = isinstance(request, IndexDailyRange)
            dep, exchange = ("index", "SSE") if index else ("futures", "CFFEX")
            view, rows = (
                (self.index, self.index_rows) if index else (self.futures, self.futures_rows)
            )
            target = sum(
                row.is_open for row in self.calendar_rows[exchange]
                if request.start_date <= row.cal_date <= request.end_date
            )
        if dep in self.errors:
            raise self.errors[dep]
        if isinstance(request, TradeCalendarRange):
            records = tuple(
                row for row in rows if request.start_date <= row.cal_date <= request.end_date
            )
        else:
            records = tuple(
                row for row in rows if request.start_date <= row.trade_date <= request.end_date
            )
        successful = len(records)
        if dep == "futures":
            missing = sum(
                request.start_date <= day <= request.end_date for day in self.missing_futures
            )
            successful = target - missing
        return replace(
            view, window=view_window, records=records,
            coverage=coverage(target, target - successful),
        )

    def history(self, code="IM"):
        return product.query_basis_history(
            code, calendar_service=self, futures_service=self, index_service=self,
        )

    def daily(self, day):
        return product.query_daily_spreads(
            "IM", day, calendar_service=self, futures_service=self, index_service=self,
        )


@pytest.mark.parametrize("code", STARTS)
def test_canonical_scope_and_ranges(code):
    exports = HistoryExports(code)
    result = exports.history(code)
    assert result.product_code == code
    assert result.underlying_index_code == UNDERLYING[code]
    assert result.read_window.start_date == STARTS[code]
    assert result.coverage_status == "partial"
    assert result.calendar_covered_ranges == (product.BasisHistoryWindow(THURSDAY, WEDNESDAY),)
    assert len(exports.calls) == 4
    assert [req.exchange for req in exports.calls[:2]] == ["CFFEX", "SSE"]
    assert exports.calls[2].product_codes == (code,)
    assert exports.calls[3].index_codes == (UNDERLYING[code],)


def test_daily_agreement_across_slot_changes_and_expiry():
    exports = HistoryExports()
    exports.futures_rows = tuple(
        replace(row, close=90.0) if row.contract_code == "IM2412.CFX" else row
        for row in exports.futures_rows
    )
    result = exports.history()
    by_contract = {curve.contract_code: curve.observations for curve in result.series}
    lookup = {
        (curve.contract_code, row.trade_date): row
        for curve in result.series for row in curve.observations
    }
    assert list(by_contract) == sorted(by_contract)
    assert tuple(row.trade_date for row in by_contract["IM2411.CFX"]) == (
        THURSDAY, DAY, AFTER, TUESDAY, WEDNESDAY,
    )
    assert by_contract["IM2410.CFX"][0].dte_days == 1
    assert (by_contract["IM2410.CFX"][0].signed_spread,
            by_contract["IM2410.CFX"][0].annualized_spread_ratio) == (10.0, 365 * log(110 / 100))
    assert lookup["IM2411.CFX", DAY].signed_spread == 0.0
    assert lookup["IM2412.CFX", DAY].signed_spread == -10.0
    assert lookup["IM2412.CFX", DAY].annualized_spread_ratio < 0
    slots = []
    for day in (DAY, AFTER):
        daily = exports.daily(day)
        assert len(daily.day.observations) == 6
        assert len(daily.futures_spot_comparisons) == 4
        assert daily.underlying_index.close == 100.0
        for item in daily.futures_spot_comparisons:
            code = item.futures.contract_code
            if code == "IM2411.CFX":
                slots.append(item.slot)
            if item.remaining_days == 0:
                assert (code, day) not in lookup
                assert item.signed_spread == 10.0 and item.annualized_spread_ratio is None
                continue
            actual = lookup[code, day]
            assert (actual.futures_close, actual.underlying_close, actual.dte_days,
                    actual.signed_spread, actual.annualized_spread_ratio) == (
                item.futures.close, item.underlying_index.close, item.remaining_days,
                item.signed_spread, item.annualized_spread_ratio,
            )
    assert slots == ["M1", "M0"]


def test_gaps_closures_and_independent_partial_market_coverage():
    exports = HistoryExports()
    exports.calendar_rows["SSE"] = tuple(
        replace(row, is_open=0) if row.cal_date == AFTER else row
        for row in exports.calendar_rows["SSE"] if row.cal_date != TUESDAY
    )
    exports.index_rows = tuple(
        row for row in exports.index_rows if row.trade_date in (DAY, TUESDAY)
    )
    result = exports.history()
    assert result.coverage_status == "partial"
    assert result.calendar_covered_ranges == (
        product.BasisHistoryWindow(THURSDAY, AFTER),
        product.BasisHistoryWindow(WEDNESDAY, WEDNESDAY),
    )
    assert result.cffex_open_dates == (THURSDAY, DAY, AFTER, WEDNESDAY)
    assert result.selectable_trade_dates == (DAY,)
    assert len(exports.calls) == 6


def test_no_calendar_overlap_and_successful_empty_futures():
    exports = HistoryExports()
    exports.futures_rows = ()
    history = exports.history()
    assert history.series == history.selectable_trade_dates == ()
    assert len(history.cffex_open_dates) == 5
    exports.calendar_rows["SSE"] = ()
    exports.calls.clear()
    history = exports.history()
    assert history.coverage_status == "partial"
    assert history.calendar_covered_ranges == history.cffex_open_dates == history.series == ()
    assert len(exports.calls) == 2


def test_complete_can_be_empty(monkeypatch):
    class Clock(datetime):
        @classmethod
        def now(cls, tz):
            return cls(2022, 7, 22, tzinfo=tz)

    monkeypatch.setattr(history, "datetime", Clock)
    exports = HistoryExports()
    for exchange, rows in exports.calendar_rows.items():
        exports.calendar_rows[exchange] = (replace(rows[0], cal_date=STARTS["IM"], is_open=0),)
    result = exports.history()
    assert result.coverage_status == "complete"
    assert result.calendar_covered_ranges == (result.read_window,)
    assert result.cffex_open_dates == result.selectable_trade_dates == result.series == ()
    assert len(exports.calls) == 4


def test_partial_futures_and_history_without_full_daily_slots():
    exports = HistoryExports()
    exports.futures_rows = (future(THURSDAY, "202410"),)
    exports.missing_futures = {DAY}
    result = exports.history()
    assert result.coverage_status == "partial"
    assert result.selectable_trade_dates == (THURSDAY,)
    with pytest.raises(product.CalendarSpreadQueryError):
        exports.daily(THURSDAY)


def test_local_financial_failures_preserve_other_observations():
    exports = HistoryExports()
    exports.futures_rows = (
        future(THURSDAY, "202410", 1e300),
        future(THURSDAY, "202411", 0.0),
        future(THURSDAY, "202412", 1e308),
    )
    exports.index_rows = (replace(exports.index_rows[0], close=1e-5),)
    result = exports.history()
    assert len(result.series) == 1
    assert result.series[0].contract_code == "IM2410.CFX"
    row, = result.series[0].observations
    assert row.dte_days == 1
    assert row.signed_spread == 1e300 - 1e-5
    assert row.annualized_spread_ratio == 365 * log(1e300 / 1e-5)


@pytest.mark.parametrize(("error", "category", "reason"), [
    (CacheIncompatibleError, "upstream_unavailable", "cache_incompatible"),
    (OperationError, "upstream_unavailable", "operation_unavailable"),
    (InvalidRequestError, "input_contract_error", "upstream_request_rejected"),
])
def test_service_failure_is_whole_query(error, category, reason):
    exports = HistoryExports()
    exports.errors["index"] = error("sensitive upstream detail")
    with pytest.raises(product.CalendarSpreadQueryError) as raised:
        exports.history()
    assert (raised.value.category, raised.value.reason_code) == (category, reason)
    assert raised.value.__cause__ is exports.errors["index"]


@pytest.mark.parametrize("defect", ["calendar", "futures_duplicate", "futures_code", "index"])
def test_malformed_facts_are_not_coverage_gaps(defect):
    exports = HistoryExports()
    if defect == "calendar":
        rows = exports.calendar_rows["SSE"]
        exports.calendar_rows["SSE"] = (rows[0], *rows)
    elif defect == "futures_duplicate":
        exports.futures_rows = (exports.futures_rows[0], *exports.futures_rows)
    elif defect == "futures_code":
        exports.futures_rows = (replace(exports.futures_rows[0], contract_code="IM.CFX"),)
    else:
        exports.index_rows = (replace(exports.index_rows[0], index_code="000300.SH"),)
    with pytest.raises(product.CalendarSpreadQueryError) as raised:
        exports.history()
    assert (raised.value.category, raised.value.reason_code) == (
        "input_contract_error", "malformed_export",
    )


@pytest.mark.parametrize("code", ["im", " IM", "IM.CFX", None])
def test_invalid_request_before_exports(code):
    exports = HistoryExports()
    with pytest.raises(product.CalendarSpreadQueryError) as raised:
        exports.history(code)
    assert raised.value.category == "invalid_request"
    assert exports.calls == []
