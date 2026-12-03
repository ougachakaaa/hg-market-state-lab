"""Prepare CFFEX dates and market facts through public DataLake services."""

from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from data_lake import CoverageResult, ExportEnvelope, InvalidRequestError, OperationError
from data_lake.datasets.tushare_equity_index_futures import (
    FuturesDailyExport,
    FuturesDailyRange,
    FuturesDailyRow,
    FuturesDailyScope,
)
from data_lake.datasets.tushare_equity_index_futures import (
    create_service as create_futures_service,
)
from data_lake.datasets.tushare_index_daily import (
    IndexDailyExport,
    IndexDailyRange,
    IndexDailyRow,
    IndexDailyScope,
)
from data_lake.datasets.tushare_index_daily import (
    create_service as create_index_service,
)
from data_lake.datasets.tushare_trade_calendar import (
    TradeCalendarExport,
    TradeCalendarRange,
    TradeCalendarRecord,
)
from data_lake.datasets.tushare_trade_calendar import (
    create_service as create_calendar_service,
)

from .models import Coverage, ForwardReturnError, Product, Stage, Window, WindowCoverage

LISTING: dict[Product, date] = {
    "IF": date(2010, 4, 16),
    "IH": date(2015, 4, 16),
    "IC": date(2015, 4, 16),
    "IM": date(2022, 7, 22),
}
DAY = timedelta(days=1)
SHANGHAI = ZoneInfo("Asia/Shanghai")


def today() -> date:
    return datetime.now(SHANGHAI).date()


@dataclass(frozen=True)
class Dates:
    entry: Window
    entry_days: tuple[date, ...]
    observation: Window | None
    upper_bound: date | None
    terminals: dict[date, date]
    observation_days: tuple[date, ...]


def _validate_view(
    view: ExportEnvelope, dataset: str, name: str, version: int, window: Window
) -> None:
    if (
        type(view.export_schema_version) is not int
        or (view.dataset, view.view, view.export_schema_version) != (dataset, name, version)
        or getattr(view.window, "start_date", None) != window.start_date
        or getattr(view.window, "end_date", None) != window.end_date
    ):
        raise ValueError("Unexpected export identity")


def _counts(coverage: CoverageResult, window: Window, index: str | None = None) -> WindowCoverage:
    counts = (
        coverage.requested_units,
        coverage.successful_units,
        coverage.missing_units,
        coverage.pending_units,
        coverage.failed_units,
    )
    if (
        not isinstance(coverage, CoverageResult)
        or any(type(count) is not int or count < 0 for count in counts)
        or counts[0] != sum(counts[1:])
        or coverage.complete is not (counts[0] == counts[1])
    ):
        raise ValueError("Invalid coverage")
    return WindowCoverage(
        window,
        "complete" if coverage.complete else "incomplete",
        *counts,
        coverage.complete,
        index,
    )


class MarketData:
    def __init__(self) -> None:
        self.coverage = Coverage()
        self._calendar_cache: dict[Window, tuple[date, ...]] = {}

    def unavailable(self, stage: Stage) -> ForwardReturnError:
        return ForwardReturnError(
            "upstream_unavailable",
            "Required market data is unavailable or inconsistent.",
            stage=stage,
            coverage=self.coverage,
        )

    def insufficient(self, stage: Stage) -> ForwardReturnError:
        return ForwardReturnError(
            "coverage_insufficient",
            "Required market data coverage could not be proved.",
            stage=stage,
            coverage=self.coverage,
        )

    def calendar(self, window: Window, *, ensure: bool = True) -> tuple[date, ...]:
        if window in self._calendar_cache:
            return self._calendar_cache[window]
        request = TradeCalendarRange("CFFEX", window.start_date, window.end_date)
        self.coverage = replace(
            self.coverage,
            calendar=(
                *self.coverage.calendar,
                WindowCoverage(window, "unavailable"),
            ),
        )
        try:
            service = create_calendar_service()
            view = service.export(request)
            days, counts = self._calendar_view(view, window)
            self.coverage = replace(self.coverage, calendar=(*self.coverage.calendar[:-1], counts))
            if not counts.complete and ensure:
                service.ensure(request)
                days, counts = self._calendar_view(service.export(request), window)
                self.coverage = replace(
                    self.coverage,
                    calendar=(*self.coverage.calendar[:-1], counts),
                )
        except (OperationError, InvalidRequestError, AttributeError, ValueError, TypeError):
            raise self.unavailable("calendar") from None
        if not counts.complete:
            raise self.insufficient("calendar")
        self._calendar_cache[window] = days
        return days

    @staticmethod
    def _calendar_view(
        view: TradeCalendarExport, window: Window
    ) -> tuple[
        tuple[date, ...],
        WindowCoverage,
    ]:
        if not isinstance(view, TradeCalendarExport) or view.scope.exchange != "CFFEX":
            raise ValueError("Unexpected Calendar scope")
        _validate_view(view, "tushare_trade_calendar", "calendar", 1, window)
        counts = _counts(view.coverage, window)
        if counts.requested_units != (
            window.end_date - window.start_date
        ).days + 1 or counts.successful_units != len(view.records):
            raise ValueError("Invalid Calendar counts")
        previous = window.start_date - DAY
        open_days = []
        for row in view.records:
            if (
                not isinstance(row, TradeCalendarRecord)
                or row.exchange != "CFFEX"
                or type(row.cal_date) is not date
                or not previous < row.cal_date <= window.end_date
                or type(row.is_open) is not int
                or row.is_open not in (0, 1)
                or (row.pretrade_date is not None and type(row.pretrade_date) is not date)
            ):
                raise ValueError("Invalid Calendar record")
            previous = row.cal_date
            if row.is_open:
                open_days.append(row.cal_date)
        return tuple(open_days), counts

    def upper_bound(self, execution: date, *, ensure: bool = True) -> date:
        days = self.calendar(Window(execution - 31 * DAY, execution - DAY), ensure=ensure)
        if not days:
            raise self.insufficient("calendar")
        return days[-1]

    def dates(self, start: date, end: date | None, execution: date, horizon: int) -> Dates:
        upper = None
        if end is None:
            upper = end = self.upper_bound(execution)
        if start > end:
            raise ForwardReturnError(
                "invalid_request",
                "Start date must be on or before the resolved end date.",
                param="start_date",
                coverage=self.coverage,
            )
        entry = Window(start, end)
        entries = self.calendar(entry)
        if entries and entries[-1] == execution:
            raise ForwardReturnError(
                "invalid_request",
                "The execution date is an open CFFEX day.",
                param="end_date",
                coverage=self.coverage,
            )
        if not entries:
            return Dates(entry, entries, None, upper, {}, ())

        yesterday = execution - DAY
        future: list[date] = []
        cursor = end + DAY
        while len(future) < horizon and cursor <= yesterday:
            segment_end = min(yesterday, cursor + timedelta(days=30 + 2 * horizon))
            future.extend(self.calendar(Window(cursor, segment_end)))
            cursor = segment_end + DAY
        if len(future) >= horizon:
            required_end = future[horizon - 1]
        else:
            if upper is None:
                upper = self.upper_bound(execution)
            required_end = upper
            if upper != (future[-1] if future else entries[-1]):
                raise self.unavailable("calendar")

        dates = entries + tuple(future[:horizon])
        # The latest entries can have no observable endpoint.
        terminals = dict(zip(entries, dates[horizon:], strict=False))
        return Dates(entry, entries, Window(start, required_end), upper, terminals, dates)

    def futures(
        self, product: Product, dates: Dates, window: Window
    ) -> tuple[
        dict[tuple[str, date], FuturesDailyRow],
        str | None,
    ]:
        request = FuturesDailyRange((product,), window.start_date, window.end_date)
        self.coverage = replace(self.coverage, futures=WindowCoverage(window, "unavailable"))
        try:
            service = create_futures_service()
            service.ensure(request)
            view = service.export(request)
            if (
                not isinstance(view, FuturesDailyExport)
                or not isinstance(view.scope, FuturesDailyScope)
                or view.scope.product_codes != (product,)
            ):
                raise ValueError("Unexpected Futures scope")
            _validate_view(view, "tushare_equity_index_futures", "futures_daily", 2, window)
            counts = _counts(view.coverage, window)
            self.coverage = replace(self.coverage, futures=counts)
            open_days = set(dates.observation_days)
            # Every open day through required_end is either an entry day or a search day.
            if counts.requested_units != len(open_days):
                raise ValueError("Invalid Futures coverage count")
            if not counts.complete:
                raise self.insufficient("futures")
            rows = {}
            lifecycles: dict[str, tuple[date, date]] = {}
            underlying = None
            for row in view.records:
                if not isinstance(row, FuturesDailyRow):
                    raise ValueError("Unexpected Futures record")
                key = (row.contract_code, row.trade_date)
                if (
                    type(row.contract_code) is not str
                    or not row.contract_code
                    or row.product_code != product
                    or row.exchange != "CFFEX"
                    or type(row.underlying_index_code) is not str
                    or not row.underlying_index_code
                    or row.trade_date not in open_days
                    or key in rows
                    or type(row.trade_date) is not date
                    or type(row.list_date) is not date
                    or type(row.delist_date) is not date
                    or row.list_date > row.delist_date
                ):
                    raise ValueError("Invalid Futures identity")
                lifecycle = (row.list_date, row.delist_date)
                if lifecycles.setdefault(row.contract_code, lifecycle) != lifecycle:
                    raise ValueError("Conflicting lifecycle")
                if underlying is None:
                    underlying = row.underlying_index_code
                if underlying != row.underlying_index_code:
                    raise ValueError("Conflicting underlying")
                rows[key] = row
            return rows, underlying
        except (OperationError, InvalidRequestError, AttributeError, ValueError, TypeError):
            raise self.unavailable("futures") from None

    def index(self, code: str, window: Window) -> dict[date, IndexDailyRow]:
        request = IndexDailyRange((code,), window.start_date, window.end_date)
        self.coverage = replace(
            self.coverage,
            index=WindowCoverage(window, "unavailable", index_code=code),
        )
        try:
            service = create_index_service()
            service.ensure(request)
            view = service.export(request)
            if (
                not isinstance(view, IndexDailyExport)
                or not isinstance(view.scope, IndexDailyScope)
                or view.scope.index_codes != (code,)
            ):
                raise ValueError("Unexpected Index scope")
            _validate_view(view, "tushare_index_daily", "index_daily", 1, window)
            counts = _counts(view.coverage, window, code)
            self.coverage = replace(self.coverage, index=counts)
            if not counts.complete:
                raise self.insufficient("index")
            rows = {}
            for row in view.records:
                if (
                    not isinstance(row, IndexDailyRow)
                    or row.index_code != code
                    or type(row.trade_date) is not date
                    or not window.start_date <= row.trade_date <= window.end_date
                    or row.trade_date in rows
                ):
                    raise ValueError("Invalid Index identity")
                rows[row.trade_date] = row
            if len(rows) != counts.successful_units:
                raise ValueError("Invalid Index coverage count")
            return rows
        except (OperationError, InvalidRequestError, AttributeError, ValueError, TypeError):
            raise self.unavailable("index") from None
