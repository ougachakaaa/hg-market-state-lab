"""Shared market access for a single multi-group request."""

from bisect import bisect_left, bisect_right
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, timedelta
from math import isfinite
from typing import Literal

from data_lake.datasets.tushare_equity_index_options import OptionsDailyRow

from .capabilities import Signal, positive
from .data import CalendarFacts, MarketFacts, third_friday
from .group_models import DailyCoverage, FactReference, ResearchRequest
from .models import TradeReturnError

CALENDAR = "tushare_trade_calendar"
INDEX = "tushare_index_daily"
OPTIONS = "tushare_equity_index_options"
ONE_DAY = timedelta(days=1)


def dates(start: date, end: date) -> Iterator[date]:
    for ordinal in range(start.toordinal(), end.toordinal() + 1):
        yield date.fromordinal(ordinal)


def known_windows(
    calendar: CalendarFacts, start: date, end: date
) -> Iterator[tuple[date, date, tuple[date, ...]]]:
    first = start
    for day in dates(start, end):
        if day not in calendar.days:
            if first < day:
                yield first, day - ONE_DAY, open_between(calendar, first, day - ONE_DAY)
            first = day + ONE_DAY
    if first <= end:
        yield first, end, open_between(calendar, first, end)


def open_between(calendar: CalendarFacts, start: date, end: date) -> tuple[date, ...]:
    return calendar.open_days[
        bisect_left(calendar.open_days, start) : bisect_right(calendar.open_days, end)
    ]


@dataclass(frozen=True, slots=True)
class HistoricalReturn:
    value: float | None
    start: date
    missing_date: date | None = None
    problem: str | None = None


class MarketPanel:
    def __init__(self, request: ResearchRequest, market: MarketFacts) -> None:
        self.request = request
        self.market = market
        start = request.entry_start_date
        self.support_start = min(start, third_friday(start.year, start.month))
        self.calendar, failed = market.read_calendar(
            self.support_start, request.observation_end_date
        )
        self.calendar_missing = {
            day: "upstream_unavailable" if failed else "coverage_insufficient"
            for day in dates(self.support_start, request.observation_end_date)
            if day not in self.calendar.days
        }
        self.entry_days = open_between(self.calendar, start, request.entry_end_date)
        self.missing_observation_days = tuple(self.calendar_missing)
        self._calendar_gaps = self.missing_observation_days
        self._exit_rows: dict[tuple[date, str], OptionsDailyRow] = {}
        self._returns: dict[tuple[int, date], HistoricalReturn] = {}
        self._crossings: dict[tuple[date, date, int], tuple[Signal, date | None]] = {}
        self._moneyness: dict[tuple[date, str], float] = {}
        self._references: dict[tuple[str, str, date, str], FactReference] = {}

    def prepare_entries(self, lookback: int, *, crossing: bool = False) -> None:
        start = self.request.entry_start_date
        for first, last, opened in known_windows(self.calendar, start, self.request.entry_end_date):
            self.market.prepare_entry(first, last, opened)

        if (lookback or crossing) and self.entry_days:
            self._prepare_previous_calendar(start, max(lookback, int(crossing)))
            self._calendar_gaps = tuple(sorted(self.calendar_missing))
        if lookback and self.entry_days:
            previous = bisect_left(self.calendar.open_days, start)
            if previous:
                earliest = self.calendar.open_days[max(0, previous - lookback)]
                for first, last, opened in known_windows(self.calendar, earliest, start - ONE_DAY):
                    self.market.read_index(first, last, opened, "entry_warmup")

    def _prepare_previous_calendar(self, start: date, lookback: int) -> None:
        lower = self.support_start
        covered = lower == start or self.calendar.covers(lower, start - ONE_DAY)
        step = min(366, max(14, 2 * lookback))
        while (
            bisect_left(self.calendar.open_days, start) < lookback and lower > date.min and covered
        ):
            # Bound each data read while following the actual trading calendar.
            earlier = date.fromordinal(max(date.min.toordinal(), lower.toordinal() - step))
            last = lower - ONE_DAY
            try:
                extension, failed = self.market.read_calendar(earlier, last)
            except TradeReturnError as error:
                self.calendar_missing[last] = error.failure.kind
                break
            self.calendar = CalendarFacts(
                extension.days | self.calendar.days, extension.open_days + self.calendar.open_days
            )
            self.calendar_missing.update(
                (day, "upstream_unavailable" if failed else "coverage_insufficient")
                for day in dates(earlier, last)
                if day not in extension.days
            )
            covered = extension.covers(earlier, last)
            lower = earlier

    def dte_crossing(self, expiry: date, day: date, target: int) -> tuple[Signal, date | None]:
        key = expiry, day, target
        if key not in self._crossings:
            self._crossings[key] = self._evaluate_crossing(expiry, day, target)
        return self._crossings[key]

    def _evaluate_crossing(
        self, expiry: date, day: date, target: int
    ) -> tuple[Signal, date | None]:
        if (expiry - day).days > target:
            return Signal.FALSE, None
        position = bisect_left(self.calendar.open_days, day)
        if not position:
            first = min(self.calendar.days, default=day)
            gap_end = bisect_left(self._calendar_gaps, day)
            missing = (
                self._calendar_gaps[gap_end - 1]
                if gap_end
                else date.fromordinal(max(date.min.toordinal(), first.toordinal() - 1))
            )
            return Signal.UNKNOWN, missing
        previous = self.calendar.open_days[position - 1]
        if (expiry - previous).days <= target:
            return Signal.FALSE, previous
        gap = bisect_right(self._calendar_gaps, previous)
        if gap < len(self._calendar_gaps) and self._calendar_gaps[gap] <= day:
            return Signal.UNKNOWN, self._calendar_gaps[gap]
        return Signal.TRUE, previous

    def prepare_exits(self, required: set[date]) -> None:
        if not required:
            return
        for _, _, opened in known_windows(self.calendar, min(required), max(required)):
            self.market.prepare_exit(required.intersection(opened), opened, stage="exit_options")
        self._exit_rows = {
            (day, row.contract_code): row
            for day in required
            for row in self.market.chains.get(day, ())
        }

    def exit_row(self, day: date, contract: str) -> OptionsDailyRow | None:
        return self._exit_rows.get((day, contract))

    def first_observation_gap(self, after: date, through: date) -> date | None:
        missing = self.missing_observation_days
        position = bisect_right(missing, after)
        if position < len(missing) and missing[position] <= through:
            return missing[position]
        return None

    def reference(self, dataset: str, instrument: str, day: date, field: str) -> FactReference:
        key = (dataset, instrument, day, field)
        if key not in self._references:
            view, version = {
                OPTIONS: ("options_daily", 3),
                INDEX: ("index_daily", 1),
                CALENDAR: ("calendar", 1),
            }[dataset]
            self._references[key] = FactReference(dataset, view, version, instrument, day, field)
        return self._references[key]

    def moneyness(self, row: OptionsDailyRow, close: float) -> float:
        key = (row.trade_date, row.contract_code)
        if key not in self._moneyness:
            spread = row.strike - close if row.call_put == "CALL" else close - row.strike
            self._moneyness[key] = spread / close
        return self._moneyness[key]

    def historical_return(self, lookback: int, day: date) -> HistoricalReturn:
        key = (lookback, day)
        if key not in self._returns:
            self._returns[key] = self._compute_historical_return(lookback, day)
        return self._returns[key]

    def _compute_historical_return(self, lookback: int, day: date) -> HistoricalReturn:
        position = bisect_left(self.calendar.open_days, day) - lookback
        if position < 0:
            start = min(self.calendar.days, default=day)
            first_gap = self._calendar_gaps[0] if self._calendar_gaps else start
            missing = first_gap if first_gap <= day else start
            return HistoricalReturn(None, start, missing, "insufficient_lookback")
        start = self.calendar.open_days[position]
        gap = bisect_left(self._calendar_gaps, start)
        if gap < len(self._calendar_gaps) and self._calendar_gaps[gap] <= day:
            return HistoricalReturn(None, start, self._calendar_gaps[gap], "lookback_calendar_gap")
        previous = self.market.index_close.get(start)
        current = self.market.index_close.get(day)
        for observed, value in ((start, previous), (day, current)):
            if not positive(value):
                reason = self.market.index_missing.get(observed, "invalid_index_close")
                return HistoricalReturn(None, start, observed, reason)
        assert previous is not None and current is not None
        result = current / previous - 1
        if not isfinite(result):
            return HistoricalReturn(None, start, start, "unrepresentable_historical_return")
        return HistoricalReturn(result, start)

    def coverage(self, usage: dict[str, set[date]]) -> tuple[DailyCoverage, ...]:
        covered = []
        for dataset, scope, available, missing in (
            (CALENDAR, "CFFEX", self.calendar.days, self.calendar_missing),
            (
                INDEX,
                self.market.product.underlying_index_code,
                self.market.index_close,
                self.market.index_missing,
            ),
            (
                OPTIONS,
                self.market.product.product_code,
                self.market.chains,
                self.market.option_missing,
            ),
        ):
            status: Literal["available", "proven_empty", "missing", "upstream_unavailable"]
            for day in sorted(usage[dataset]):
                if dataset == OPTIONS and day in available and not available[day]:
                    status = "proven_empty"
                elif day in available:
                    status = "available"
                elif missing.get(day) == "upstream_unavailable":
                    status = "upstream_unavailable"
                else:
                    status = "missing"
                covered.append(DailyCoverage(dataset, scope, day, status))
        return tuple(covered)
