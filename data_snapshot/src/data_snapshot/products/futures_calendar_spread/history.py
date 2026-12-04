"""Batch preparation and read of cached futures–spot observations by real contract."""

from collections import defaultdict
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime
from functools import partial
from itertools import groupby
from types import MappingProxyType
from typing import Literal
from zoneinfo import ZoneInfo

from data_lake import (
    CacheIncompatibleError,
    CredentialMissingError,
    EnsureResult,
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
from market_algorithms.futures import SLOTS, Slot, SlotResolutionError

from .daily_index import ExecutionIndexService, IndexService, validate_index_export
from .inputs import UNDERLYING, CalendarSpreadRequest
from .preparation import (
    CalendarService,
    ExecutionCalendarService,
    ExecutionFuturesService,
    FuturesService,
)
from .prices import IndexPriceField, PriceBasis, PriceSelection
from .query_models import CalendarSpreadQueryError, validate_price_basis
from .spot_metrics import calculate_spot_metrics, remaining_contract_days
from .universe import resolve_product_day
from .validation import PublicInputError, validate_calendar, validate_ensure, validate_futures


@dataclass(frozen=True, slots=True)
class BasisHistoryMetadata:
    today: date
    listing_dates: Mapping[str, date]


def get_basis_history_metadata() -> BasisHistoryMetadata:
    listing_dates = {code: date.fromisoformat(facts[1]) for code, facts in FAMILY_FACTS.items()}
    return BasisHistoryMetadata(
        datetime.now(ZoneInfo("Asia/Shanghai")).date(), MappingProxyType(listing_dates),
    )


@dataclass(frozen=True, slots=True)
class BasisHistoryWindow:
    start_date: date
    end_date: date


@dataclass(frozen=True, slots=True)
class BasisHistoryObservation:
    trade_date: date
    futures_price: float
    underlying_price: float
    slot: Slot | None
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
    price_basis: PriceBasis
    futures_price_field: PriceBasis
    index_price_field: IndexPriceField
    contract_codes: tuple[str, ...]
    read_window: BasisHistoryWindow
    coverage_status: Literal["complete", "partial"]
    calendar_covered_ranges: tuple[BasisHistoryWindow, ...]
    cffex_open_dates: tuple[date, ...]
    selectable_trade_dates: tuple[date, ...]
    series: tuple[BasisHistorySeries, ...]
    unresolved_slots: tuple[tuple[date, Literal["contract_count", "month_sequence"]], ...]


@contextmanager
def _classify_source_failure(
    dependency: str, operation: Literal["export", "ensure"] = "export",
) -> Iterator[None]:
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
        category, cause = "input_contract_error", exc
        reason = "malformed_export" if operation == "export" else "malformed_ensure_result"
    else:
        return
    raise CalendarSpreadQueryError(
        category, "history", dependency, reason, reason_code=reason, operation=operation,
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


def _history_request(
    product_code: str, price_basis: PriceBasis, start_date: date | None, end_date: date | None,
    *, allow_omitted_dates: bool,
) -> tuple[CalendarSpreadRequest, PriceSelection]:
    if type(product_code) is not str or product_code not in UNDERLYING:
        raise CalendarSpreadQueryError(
            "invalid_request", "validation", "request", "Expected canonical IF/IH/IC/IM",
        )
    prices = validate_price_basis(price_basis)
    metadata = get_basis_history_metadata()
    listing = metadata.listing_dates[product_code]
    if allow_omitted_dates and start_date is None and end_date is None:
        start_date, end_date = listing, metadata.today
    if (
        type(start_date) is not date or type(end_date) is not date
        or not listing <= start_date <= end_date <= metadata.today
    ):
        raise CalendarSpreadQueryError(
            "invalid_request", "validation", "request", "Invalid history date range",
        )
    return CalendarSpreadRequest(product_code, start_date, end_date), prices


def _ensure_range(
    operation: Callable[[], EnsureResult], request: CalendarSpreadRequest,
    dependency: str, code: str, sessions: tuple[date, ...] = (),
) -> None:
    with _classify_source_failure(dependency, "ensure"):
        raw = operation()
        try:
            validate_ensure(
                raw, request, dependency, sessions, target_code=code,
                one_record_per_unit=dependency == "index",
            )
        except (AttributeError, TypeError) as exc:
            raise PublicInputError("Malformed history Ensure result") from exc


def _calendar_facts(
    window: CalendarSpreadRequest, service: CalendarService | None,
    ensure: Callable[[TradeCalendarRange], EnsureResult] | None = None,
) -> dict[str, dict[date, int]]:
    calendars: dict[str, dict[date, int]] = {}
    with _classify_source_failure("calendar"):
        calendar = service if service is not None else create_calendar_service()
    for exchange in ("CFFEX", "SSE"):
        request = TradeCalendarRange(exchange, window.start_date, window.end_date)
        if ensure is not None:
            _ensure_range(partial(ensure, request), window, "calendar", exchange)
        with _classify_source_failure("calendar"):
            raw = calendar.export(request)
            with _validating_export():
                export = validate_calendar(raw, window, exchange=exchange)
        calendars[exchange] = {row.cal_date: row.is_open for row in export.records}
    return calendars


def query_basis_history(
    product_code: str,
    *,
    price_basis: PriceBasis = "close",
    start_date: date | None = None,
    end_date: date | None = None,
    calendar_service: CalendarService | None = None,
    futures_service: FuturesService | None = None,
    index_service: IndexService | None = None,
) -> BasisHistoryResult:
    window, prices = _history_request(
        product_code, price_basis, start_date, end_date, allow_omitted_dates=True,
    )
    return _read_history(
        window, price_basis, prices, _calendar_facts(window, calendar_service),
        futures_service, index_service,
    )


def execute_basis_history(
    product_code: str,
    *,
    price_basis: PriceBasis,
    start_date: date,
    end_date: date,
    calendar_service: ExecutionCalendarService | None = None,
    futures_service: ExecutionFuturesService | None = None,
    index_service: ExecutionIndexService | None = None,
) -> BasisHistoryResult:
    window, prices = _history_request(
        product_code, price_basis, start_date, end_date, allow_omitted_dates=False,
    )
    with _classify_source_failure("calendar", "ensure"):
        calendar = calendar_service if calendar_service is not None else create_calendar_service()
    calendars = _calendar_facts(window, calendar, calendar.ensure)
    underlying = UNDERLYING[product_code]
    cffex, sse = calendars["CFFEX"], calendars["SSE"]

    if cffex:
        with _classify_source_failure("futures", "ensure"):
            futures = futures_service if futures_service is not None else create_futures_service()
        for days in _calendar_ranges(list(cffex)):
            scope = CalendarSpreadRequest(product_code, days[0], days[-1])
            request = FuturesDailyRange((product_code,), scope.start_date, scope.end_date)
            _ensure_range(
                partial(futures.ensure, request), scope, "futures", product_code,
                tuple(day for day in days if cffex[day]),
            )
        futures_service = futures

    if sse:
        with _classify_source_failure("index", "ensure"):
            index = index_service if index_service is not None else create_index_service()
        for days in _calendar_ranges(list(sse)):
            scope = CalendarSpreadRequest(product_code, days[0], days[-1])
            index_request = IndexDailyRange((underlying,), scope.start_date, scope.end_date)
            _ensure_range(
                partial(index.ensure, index_request), scope, "index", underlying,
                tuple(day for day in days if sse[day]),
            )
        index_service = index

    return _read_history(window, price_basis, prices, calendars, futures_service, index_service)


def _read_history(
    full_window: CalendarSpreadRequest, price_basis: PriceBasis, prices: PriceSelection,
    calendars: dict[str, dict[date, int]], futures_service: FuturesService | None,
    index_service: IndexService | None,
) -> BasisHistoryResult:
    product_code = full_window.product_code
    start, end = full_window.start_date, full_window.end_date
    underlying = UNDERLYING[product_code]
    cffex, sse = calendars["CFFEX"], calendars["SSE"]
    dates = sorted(cffex.keys() & sse.keys())
    complete = len(dates) == (end - start).days + 1
    open_dates: list[date] = []
    covered: list[BasisHistoryWindow] = []
    observations: dict[str, list[BasisHistoryObservation]] = defaultdict(list)
    selectable: set[date] = set()
    contract_codes: set[str] = set()
    unresolved: list[tuple[date, Literal["contract_count", "month_sequence"]]] = []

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
            slots: dict[date, dict[str, Slot]] = {}
            for day, same_day in groupby(futures.records, key=lambda row: row.trade_date):
                rows = tuple(same_day)
                contract_codes.update(row.contract_code for row in rows)
                try:
                    resolution = resolve_product_day(
                        product_code, day, rows, "history.futures_export",
                    )
                except SlotResolutionError as exc:
                    if exc.category != "invalid_month_structure":
                        raise PublicInputError("Invalid Futures Slot resolution facts") from exc
                    unresolved.append((
                        day, "contract_count" if len(rows) != len(SLOTS) else "month_sequence",
                    ))
                else:
                    slots[day] = {
                        mapping.contract_code: mapping.slot
                        for mapping in resolution.mappings if mapping.contract_code is not None
                    }
        with _classify_source_failure("index"):
            if index_service is None:
                index_service = create_index_service()
            index_range = IndexDailyRange((underlying,), first, last)
            raw_index = index_service.export(index_range)
            with _validating_export():
                index = validate_index_export(raw_index, index_range, index_dates)
        complete = complete and futures.coverage.complete and index.coverage.complete
        spot_by_date = {row.trade_date: prices.index(row) for row in index.records}
        for row in futures.records:
            spot = spot_by_date.get(row.trade_date)
            dte = remaining_contract_days(row.delist_date, row.trade_date)
            futures_price = prices.futures(row)
            if dte == 0 or spot is None or futures_price <= 0 or spot <= 0:
                continue
            try:
                spread, _, ratio = calculate_spot_metrics(futures_price, spot, dte)
            except (ArithmeticError, ValueError):
                continue
            assert ratio is not None
            observations[row.contract_code].append(
                BasisHistoryObservation(
                    row.trade_date, futures_price, spot,
                    slots.get(row.trade_date, {}).get(row.contract_code), dte, spread, ratio,
                ),
            )
            selectable.add(row.trade_date)

    return BasisHistoryResult(
        product_code, underlying, price_basis, prices.futures_field, prices.index_field,
        tuple(sorted(contract_codes)), BasisHistoryWindow(start, end),
        "complete" if complete else "partial",
        tuple(covered), tuple(open_dates), tuple(sorted(selectable)),
        tuple(BasisHistorySeries(code, tuple(observations[code])) for code in sorted(observations)),
        tuple(unresolved),
    )
