"""Batch read of cached futures–spot observations by real contract."""

from collections import defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime
from itertools import groupby
from typing import Literal
from zoneinfo import ZoneInfo

from data_lake import (
    CacheIncompatibleError,
    CredentialMissingError,
    InvalidRequestError,
    OperationError,
)
from data_lake.datasets.tushare_equity_index_futures import FuturesDailyRange
from data_lake.datasets.tushare_equity_index_futures import create_service as create_futures_service
from data_lake.datasets.tushare_index_daily import IndexDailyRange
from data_lake.datasets.tushare_index_daily import create_service as create_index_service
from data_lake.datasets.tushare_trade_calendar import TradeCalendarRange
from data_lake.datasets.tushare_trade_calendar import create_service as create_calendar_service
from data_snapshot.cffex_equity_index_basis.semantics import FAMILY_FACTS

from .daily_index import IndexService, validate_index_export
from .inputs import UNDERLYING, CalendarSpreadRequest
from .preparation import CalendarService, FuturesService
from .query_models import CalendarSpreadQueryError
from .spot_metrics import calculate_spot_metrics, remaining_contract_days
from .validation import PublicInputError, validate_calendar, validate_futures


@dataclass(frozen=True, slots=True)
class BasisHistoryWindow:
    start_date: date
    end_date: date


@dataclass(frozen=True, slots=True)
class BasisHistoryObservation:
    trade_date: date
    futures_close: float
    underlying_close: float
    dte_days: int
    signed_spread: float
    annualized_spread_ratio: float


@dataclass(frozen=True, slots=True)
class BasisHistorySeries:
    contract_code: str
    observations: tuple[BasisHistoryObservation, ...]


@dataclass(frozen=True, slots=True)
class BasisHistoryResult:
    product_code: str
    underlying_index_code: str
    read_window: BasisHistoryWindow
    coverage_status: Literal["complete", "partial"]
    calendar_covered_ranges: tuple[BasisHistoryWindow, ...]
    cffex_open_dates: tuple[date, ...]
    selectable_trade_dates: tuple[date, ...]
    series: tuple[BasisHistorySeries, ...]


@contextmanager
def _classify_source_failure(dependency: str) -> Iterator[None]:
    cause: Exception
    try:
        yield
    except CredentialMissingError as exc:
        category, reason, cause = "upstream_unavailable", "credential_missing", exc
    except CacheIncompatibleError as exc:
        category, reason, cause = "upstream_unavailable", "cache_incompatible", exc
    except InvalidRequestError as exc:
        category, reason, cause = "input_contract_error", "upstream_request_rejected", exc
    except OperationError as exc:
        category, reason, cause = "upstream_unavailable", "operation_unavailable", exc
    except PublicInputError as exc:
        category, reason, cause = "input_contract_error", "malformed_export", exc
    else:
        return
    raise CalendarSpreadQueryError(
        category, "history", dependency, reason, reason_code=reason, operation="export",
    ) from cause


@contextmanager
def _validating_export() -> Iterator[None]:
    try:
        yield
    except (AttributeError, TypeError) as exc:
        raise PublicInputError("Malformed history Export") from exc


def _calendar_ranges(dates: list[date]) -> Iterator[tuple[date, ...]]:
    for _, batch in groupby(enumerate(dates), key=lambda pair: pair[1].toordinal() - pair[0]):
        yield tuple(day for _, day in batch)


def query_basis_history(
    product_code: str,
    *,
    calendar_service: CalendarService | None = None,
    futures_service: FuturesService | None = None,
    index_service: IndexService | None = None,
) -> BasisHistoryResult:
    if type(product_code) is not str or product_code not in UNDERLYING:
        raise CalendarSpreadQueryError(
            "invalid_request", "validation", "request", "Expected canonical IF/IH/IC/IM",
        )
    today = datetime.now(ZoneInfo("Asia/Shanghai")).date()
    start = date.fromisoformat(FAMILY_FACTS[product_code][1])
    underlying = UNDERLYING[product_code]
    full_window = CalendarSpreadRequest(product_code, start, today)
    calendars: dict[str, dict[date, int]] = {}
    with _classify_source_failure("calendar"):
        calendar = calendar_service if calendar_service is not None else create_calendar_service()
        for exchange in ("CFFEX", "SSE"):
            raw = calendar.export(TradeCalendarRange(exchange, start, today))
            with _validating_export():
                export = validate_calendar(raw, full_window, exchange=exchange)
            calendars[exchange] = {row.cal_date: row.is_open for row in export.records}

    cffex, sse = calendars["CFFEX"], calendars["SSE"]
    dates = sorted(cffex.keys() & sse.keys())
    complete = len(dates) == (today - start).days + 1
    open_dates: list[date] = []
    covered: list[BasisHistoryWindow] = []
    observations: dict[str, list[BasisHistoryObservation]] = defaultdict(list)
    selectable: set[date] = set()

    for batch in _calendar_ranges(dates):
        first, last = batch[0], batch[-1]
        covered.append(BasisHistoryWindow(first, last))
        futures_dates = tuple(day for day in batch if cffex[day])
        index_dates = tuple(day for day in batch if sse[day])
        open_dates.extend(futures_dates)
        window = CalendarSpreadRequest(product_code, first, last)
        with _classify_source_failure("futures"):
            if futures_service is None:
                futures_service = create_futures_service()
            raw_futures = futures_service.export(FuturesDailyRange((product_code,), first, last))
            with _validating_export():
                futures = validate_futures(raw_futures, window, futures_dates)
        with _classify_source_failure("index"):
            if index_service is None:
                index_service = create_index_service()
            index_range = IndexDailyRange((underlying,), first, last)
            raw_index = index_service.export(index_range)
            with _validating_export():
                index = validate_index_export(raw_index, index_range, index_dates)
        complete = complete and futures.coverage.complete and index.coverage.complete
        spot_by_date = {row.trade_date: row.close for row in index.records}
        for row in futures.records:
            spot = spot_by_date.get(row.trade_date)
            dte = remaining_contract_days(row.delist_date, row.trade_date)
            if dte == 0 or spot is None or row.close <= 0 or spot <= 0:
                continue
            try:
                spread, _, ratio = calculate_spot_metrics(row.close, spot, dte)
            except (ArithmeticError, ValueError):
                continue
            assert ratio is not None
            observations[row.contract_code].append(
                BasisHistoryObservation(row.trade_date, row.close, spot, dte, spread, ratio),
            )
            selectable.add(row.trade_date)

    return BasisHistoryResult(
        product_code, underlying, BasisHistoryWindow(start, today),
        "complete" if complete else "partial",
        tuple(covered), tuple(open_dates), tuple(sorted(selectable)),
        tuple(BasisHistorySeries(code, tuple(observations[code])) for code in sorted(observations)),
    )
