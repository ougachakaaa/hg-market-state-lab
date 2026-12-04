"""Historical read fixtures through the three public Export boundaries."""

from dataclasses import replace
from datetime import date, datetime, timedelta
from math import log

import pytest

from calendar_spread_fixtures import AFTER, DAY, UNDERLYING, Services, coverage, future
from data_lake import (
    CacheIncompatibleError,
    EnsureResult,
    InvalidRequestError,
    OperationError,
    UnitFailure,
)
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

    def history(self, code="IM", *, price_basis="close"):
        return product.query_basis_history(
            code, price_basis=price_basis, calendar_service=self,
            futures_service=self, index_service=self,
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
            assert actual.slot == item.slot
            assert (actual.futures_price, actual.underlying_price, actual.dte_days,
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


def distinct_prices(exports):
    exports.futures_rows = tuple(
        replace(
            row, open=row.close - 3, high=row.close + 13, low=row.close - 15,
            settle=row.close + 5, delivery_settlement_price=999.0,
        )
        for row in exports.futures_rows
    )
    exports.index_rows = tuple(
        replace(row, open=91.0, high=121.0, low=83.0) for row in exports.index_rows
    )


def priced_daily(exports, day, basis):
    return product.query_daily_spreads_by_price(
        "IM", day, price_basis=basis, calendar_service=exports,
        futures_service=exports, index_service=exports,
    )


@pytest.mark.parametrize(("basis", "index_field", "offset", "index_price"), [
    ("open", "open", -3, 91.0),
    ("close", "close", 0, 100.0),
    ("high", "high", 13, 121.0),
    ("low", "low", -15, 83.0),
    ("settle", "close", 5, 100.0),
])
def test_shared_selected_inputs_history_and_daily(basis, index_field, offset, index_price):
    exports = HistoryExports()
    distinct_prices(exports)
    hist = exports.history(price_basis=basis)
    assert len(exports.calls) == 4
    assert (hist.price_basis, hist.futures_price_field, hist.index_price_field) == (
        basis, basis, index_field,
    )
    lookup = {
        (curve.contract_code, obs.trade_date): obs
        for curve in hist.series for obs in curve.observations
    }
    for day in (DAY, AFTER):
        daily = priced_daily(exports, day, basis)
        assert (daily.request.price_basis, daily.futures_price_field, daily.index_price_field) == (
            basis, basis, index_field,
        )
        assert daily.underlying_index.price == index_price
        assert len(daily.day.observations) == daily.accounting.valid_count == 6
        assert len(daily.futures_spot_comparisons) == 4
        for pair in daily.day.observations:
            near = pair.near.close + offset
            far = pair.far.close + offset
            assert daily.futures_prices[pair.near.contract_code] == near
            assert daily.futures_prices[pair.far.contract_code] == far
            delta = (pair.far.delist_date - pair.near.delist_date).days
            assert pair.delta_days == delta
            assert pair.metrics.signed_spread.value == near - far
            assert pair.metrics.annualized_point_spread.value == (near - far) * 365 / delta
            assert pair.metrics.annualized_spread_ratio.value == 365 * log(near / far) / delta
        for spot in daily.futures_spot_comparisons:
            code = spot.futures.contract_code
            futures_price = spot.futures.close + offset
            assert spot.signed_spread == futures_price - index_price
            assert spot.underlying_index == daily.underlying_index
            if spot.remaining_days == 0:
                assert (code, day) not in lookup
                assert spot.annualized_point_spread is spot.annualized_spread_ratio is None
                continue
            point = lookup[code, day]
            assert (point.trade_date, point.futures_price, point.underlying_price) == (
                day, futures_price, index_price,
            )
            assert (
                point.slot, point.dte_days, point.signed_spread, point.annualized_spread_ratio,
            ) == (
                spot.slot, spot.remaining_days, spot.signed_spread, spot.annualized_spread_ratio,
            )
            assert spot.annualized_point_spread == point.signed_spread * 365 / spot.remaining_days
            ratio = 365 * log(futures_price / index_price) / spot.remaining_days
            assert point.annualized_spread_ratio == ratio


def test_price_exclusions_preserve_universe_slots_and_coverage():
    exports = HistoryExports()
    distinct_prices(exports)
    exports.futures_rows = tuple(
        replace(row, low=0.0)
        if row.trade_date == AFTER and row.contract_code == "IM2411.CFX" else row
        for row in exports.futures_rows
    )
    exports.index_rows = tuple(
        replace(row, low=-1.0) if row.trade_date == TUESDAY else row for row in exports.index_rows
    )
    close = exports.history()
    low = exports.history(price_basis="low")
    assert low.contract_codes == close.contract_codes
    assert low.coverage_status == close.coverage_status
    assert set(close.selectable_trade_dates) - set(low.selectable_trade_dates) == {TUESDAY}
    lookup = {(s.contract_code, o.trade_date): o for s in low.series for o in s.observations}
    assert ("IM2411.CFX", AFTER) not in lookup
    assert lookup["IM2412.CFX", AFTER].slot == "M1"
    daily = priced_daily(exports, AFTER, "low")
    assert daily.accounting.excluded_count == 3
    assert daily.futures_spot_comparisons[0].reason == "nonpositive_price"
    assert daily.futures_spot_comparisons[1].slot == "M1"


@pytest.mark.parametrize(("months", "expected", "reason"), [
    (("202412", "202501", "202503", "202506"), ("M0", "M1", "Q1", "Q2"), None),
    (("202412", "202502", "202503", "202506"), (None,) * 4, "month_sequence"),
    (("202412", "202501", "202503"), (None,) * 3, "contract_count"),
])
def test_slot_handoff_across_year_and_irregular_months(months, expected, reason):
    exports = HistoryExports()
    exports.futures_rows = tuple(future(AFTER, month) for month in months)
    hist = exports.history()
    assert tuple(s.observations[0].slot for s in hist.series) == expected
    assert hist.selectable_trade_dates == (AFTER,)
    assert hist.unresolved_slots == (((AFTER, reason),) if reason else ())
    if reason is not None:
        with pytest.raises(product.CalendarSpreadQueryError) as raised:
            priced_daily(exports, AFTER, "close")
        assert raised.value.category == "slot_resolution_error"


@pytest.mark.parametrize("basis", ["SETTLE", "", None])
def test_invalid_basis_before_exports(basis):
    exports = HistoryExports()
    with pytest.raises(product.CalendarSpreadQueryError, match="Expected open/"):
        exports.history(price_basis=basis)
    with pytest.raises(product.CalendarSpreadQueryError, match="Expected open/"):
        priced_daily(exports, DAY, basis)
    assert not exports.calls


def test_malformed_selected_price_is_a_contract_failure():
    exports = HistoryExports()
    exports.futures_rows = (
        replace(exports.futures_rows[0], settle=float("nan")), *exports.futures_rows[1:],
    )
    with pytest.raises(product.CalendarSpreadQueryError) as historical:
        exports.history(price_basis="settle")
    with pytest.raises(product.CalendarSpreadQueryError) as daily:
        priced_daily(exports, THURSDAY, "settle")
    assert historical.value.category == daily.value.category == "input_contract_error"
    assert historical.value.reason_code == daily.value.reason_code == "malformed_export"


def test_slot_contract_errors_and_programming_errors_propagate(monkeypatch):
    from market_algorithms.futures import SlotResolutionError

    exports = HistoryExports()

    def reject(*args):
        raise SlotResolutionError("invalid_contract_metadata", "IM", DAY, "bad metadata", (), None)

    monkeypatch.setattr(history, "resolve_product_day", reject)
    with pytest.raises(product.CalendarSpreadQueryError) as error:
        exports.history()
    assert (error.value.category, error.value.reason_code) == (
        "input_contract_error", "malformed_export",
    )

    def bug(*args):
        raise RuntimeError("programming defect")

    monkeypatch.setattr(history, "resolve_product_day", bug)
    with pytest.raises(RuntimeError, match="programming defect"):
        exports.history()


class HistoryExecutionServices(HistoryExports):
    def __init__(self, code="IM"):
        super().__init__(code)
        self.ensures = []
        self.malformed_ensure = False
        self.ensure_error = None

    def ensure(self, request):
        self.ensures.append(request)
        if self.ensure_error:
            raise self.ensure_error
        if self.malformed_ensure:
            return None
        self.calls.append(("ensure", request))
        view = self.export(request)
        self.calls.pop()  # Coverage inside the fake Ensure is not a Product Export.
        c = view.coverage
        if isinstance(request, TradeCalendarRange):
            code, days = request.exchange, {row.cal_date for row in view.records}
            missing = tuple(
                request.start_date + timedelta(days=offset)
                for offset in range(c.requested_units)
                if request.start_date + timedelta(days=offset) not in days
            )
        elif isinstance(request, IndexDailyRange):
            code = request.index_codes[0]
            days = {row.trade_date for row in view.records}
            missing = tuple(
                row.cal_date for row in self.calendar_rows["SSE"]
                if row.is_open and request.start_date <= row.cal_date <= request.end_date
                and row.cal_date not in days
            )
        else:
            code, missing = request.product_codes[0], tuple(sorted(self.missing_futures))
        return EnsureResult(
            c.requested_units, c.successful_units, len(missing), 0, len(missing), 0, c.complete,
            tuple(UnitFailure((code, day), "fixture unit remains missing") for day in missing),
        )

    def execute(self, *, start_date=THURSDAY, end_date=WEDNESDAY, price_basis="settle"):
        return product.execute_basis_history(
            self.futures.scope.product_codes[0], start_date=start_date, end_date=end_date,
            price_basis=price_basis, calendar_service=self,
            futures_service=self, index_service=self,
        )


def test_explicit_execution_scopes_public_ensure_and_shares_read_financials():
    services = HistoryExecutionServices()
    result = services.execute(start_date=DAY, end_date=AFTER)
    assert result.read_window == product.BasisHistoryWindow(DAY, AFTER)
    assert result.coverage_status == "complete"
    assert len(services.ensures) == 4
    assert all((r.start_date, r.end_date) == (DAY, AFTER) for r in services.ensures)
    assert [(item[1] if isinstance(item, tuple) else item) for item in services.calls[:6]] == [
        services.ensures[0], services.ensures[0],
        services.ensures[1], services.ensures[1],
        services.ensures[2], services.ensures[3],
    ]
    assert services.calls[-2:] == services.ensures[-2:]
    assert result == product.query_basis_history(
        "IM", start_date=DAY, end_date=AFTER, price_basis="settle",
        calendar_service=services, futures_service=services, index_service=services,
    )
    assert len(services.ensures) == 4


def test_ensure_complete_is_not_export_coverage():
    services = HistoryExecutionServices()
    ensure = services.ensure
    services.missing_futures.add(DAY)
    services.futures_rows = tuple(row for row in services.futures_rows if row.trade_date != DAY)
    services.ensure = lambda request: replace(ensure(request), complete=True)
    result = services.execute()
    assert result.coverage_status == "partial"
    assert DAY not in result.selectable_trade_dates
    assert result.selectable_trade_dates


def test_partial_calendar_only_prepares_verified_prerequisite_intervals():
    services = HistoryExecutionServices()
    services.calendar_rows["SSE"] = tuple(
        row for row in services.calendar_rows["SSE"] if row.cal_date != DAY
    )
    result = services.execute()
    assert result.coverage_status == "partial"
    futures = services.ensures[2]
    assert (futures.start_date, futures.end_date) == (THURSDAY, WEDNESDAY)
    assert [(r.start_date, r.end_date) for r in services.ensures[3:]] == [
        (THURSDAY, THURSDAY), (DAY + timedelta(days=1), WEDNESDAY),
    ]


@pytest.mark.parametrize(("changes", "category", "reason"), [
    ({"malformed_ensure": True}, "input_contract_error", "malformed_ensure_result"),
    ({"ensure_error": OperationError("internal")}, "upstream_unavailable", "operation_unavailable"),
])
def test_history_execution_classifies_ensure_errors(changes, category, reason):
    services = HistoryExecutionServices()
    for name, value in changes.items():
        setattr(services, name, value)
    with pytest.raises(product.CalendarSpreadQueryError) as caught:
        services.execute()
    assert (caught.value.category, caught.value.reason_code, caught.value.operation) == (
        category, reason, "ensure",
    )


@pytest.mark.parametrize(("start", "end"), [
    (AFTER, DAY), (date(2022, 7, 21), DAY), (DAY, date.max), (None, DAY),
    ("2024-10-18", DAY),
])
def test_history_rejects_invalid_explicit_windows_before_data_calls(start, end):
    services = HistoryExecutionServices()
    with pytest.raises(product.CalendarSpreadQueryError) as caught:
        services.execute(start_date=start, end_date=end)
    assert caught.value.category == "invalid_request"
    assert not services.ensures and not services.calls
