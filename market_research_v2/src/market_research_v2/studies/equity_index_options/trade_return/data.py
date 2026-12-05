"""Market facts acquired through the published DataLake services."""

from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date, timedelta
from logging import getLogger
from time import perf_counter

from data_lake import OperationError
from data_lake.datasets import tushare_equity_index_options as options
from data_lake.datasets import tushare_index_daily as index
from data_lake.datasets import tushare_trade_calendar as calendar

from .limits import LIMITS
from .models import (
    FailureKind,
    ProductMetadata,
    SourceCoverage,
    TradeReturnError,
    TradeReturnFailure,
)

logger = getLogger(__name__)

_OPTION_SESSIONS_PER_READ = 64

PRODUCTS = {
    "MO": ProductMetadata("MO", "000852.SH", date(2022, 7, 22), "verified"),
    "IO": ProductMetadata("IO", "000300.SH", date(2019, 12, 23), "DATA_READINESS_NOT_VERIFIED"),
    "HO": ProductMetadata("HO", "000016.SH", date(2022, 12, 19), "DATA_READINESS_NOT_VERIFIED"),
}


def third_friday(year: int, month: int) -> date:
    first = date(year, month, 1)
    return first + timedelta(days=14 + (4 - first.weekday()) % 7)


@dataclass(frozen=True, slots=True)
class CalendarFacts:
    days: dict[date, bool]
    open_days: tuple[date, ...]

    def covers(self, start: date, end: date) -> bool:
        return all(
            start + timedelta(days=offset) in self.days for offset in range((end - start).days + 1)
        )


class MarketFacts:
    """One request's DataLake access, provenance and indexed observations."""

    def __init__(self, product: ProductMetadata) -> None:
        self.product = product
        self.sources: list[SourceCoverage] = []
        self._options = options.create_service()
        self._index = index.create_service()
        self._calendar = calendar.create_service()
        self.chains: dict[date, tuple[options.OptionsDailyRow, ...]] = {}
        self.index_close: dict[date, float] = {}
        self.option_missing: dict[date, str] = {}
        self.index_missing: dict[date, str] = {}
        self._option_records = 0

    def _export(
        self,
        service,
        request,
        dataset,
        view,
        version,
        scope_name,
        scope,
        stage,
        *,
        prepare: bool = True,
    ):
        source = SourceCoverage(
            dataset,
            view,
            version,
            (scope,) if isinstance(scope, str) else scope,
            request.start_date,
            request.end_date,
        )
        position = len(self.sources)
        self.sources.append(source)
        ensure_failed = False
        if prepare:
            started = perf_counter()
            try:
                service.ensure(request)
            except OperationError:
                ensure_failed = True
            finally:
                logger.debug("prepare %s %.6fs", stage, perf_counter() - started)

        started = perf_counter()
        try:
            exported = service.export(request)
        except OperationError as error:
            raise TradeReturnError(
                TradeReturnFailure(
                    "upstream_unavailable",
                    "A required DataLake operation is unavailable.",
                    stage=stage,
                ),
                tuple(self.sources),
            ) from error
        finally:
            logger.debug("export %s %.6fs", stage, perf_counter() - started)

        coverage = exported.coverage
        counts = (
            coverage.requested_units,
            coverage.successful_units,
            coverage.missing_units,
            coverage.pending_units,
            coverage.failed_units,
        )
        if (
            (exported.dataset, exported.view, exported.export_schema_version)
            != (dataset, view, version)
            or getattr(exported.scope, scope_name, None) != scope
            or (exported.window.start_date, exported.window.end_date)
            != (request.start_date, request.end_date)
            or any(type(count) is not int or count < 0 for count in counts)
            or sum(counts[1:]) != counts[0]
            or coverage.complete is not (counts[0] == counts[1])
        ):
            raise TradeReturnError(
                TradeReturnFailure(
                    "coverage_insufficient",
                    "The DataLake export did not match its request.",
                    stage=stage,
                ),
                tuple(self.sources),
            )
        self.sources[position] = replace(
            source,
            requested_units=counts[0],
            successful_units=counts[1],
            missing_units=counts[2],
            pending_units=counts[3],
            failed_units=counts[4],
            complete=coverage.complete,
        )
        return exported, ensure_failed

    def read_calendar(
        self, support_start: date, observation_end: date
    ) -> tuple[CalendarFacts, bool]:
        view, failed = self._export(
            self._calendar,
            calendar.TradeCalendarRange("CFFEX", support_start, observation_end),
            "tushare_trade_calendar",
            "calendar",
            1,
            "exchange",
            "CFFEX",
            "calendar",
        )
        days = {
            row.cal_date: bool(row.is_open)
            for row in view.records
            if row.exchange == "CFFEX"
            and support_start <= row.cal_date <= observation_end
            and type(row.is_open) is int
            and row.is_open in (0, 1)
        }
        facts = CalendarFacts(days, tuple(sorted(day for day, opened in days.items() if opened)))
        if (
            view.coverage.requested_units != (observation_end - support_start).days + 1
            or len(days) != len(view.records)
            or len(days) != view.coverage.successful_units
        ):
            kind: FailureKind = "upstream_unavailable" if failed else "coverage_insufficient"
            raise TradeReturnError(
                TradeReturnFailure(
                    kind, "CFFEX entry-window coverage could not be proved.", stage="calendar"
                ),
                tuple(self.sources),
            )
        return facts, failed

    def prepare_entry(self, start: date, end: date, days: tuple[date, ...]) -> None:
        if not days:
            return
        self._read_option_windows(start, end, days, "entry_options")
        self.read_index(start, end, days, "entry_index")

    def _read_option_windows(
        self, start: date, end: date, days: tuple[date, ...], stage: str
    ) -> None:
        first = start
        for offset in range(0, len(days), _OPTION_SESSIONS_PER_READ):
            stop = offset + _OPTION_SESSIONS_PER_READ
            opened = days[offset:stop]
            last = opened[-1] if stop < len(days) else end
            self._read_options(first, last, opened, stage)
            if stop < len(days):
                first = last + timedelta(days=1)

    def read_index(self, start: date, end: date, days: tuple[date, ...], stage: str) -> None:
        if not days:
            return
        scope = (self.product.underlying_index_code,)
        try:
            view, failed = self._export(
                self._index,
                index.IndexDailyRange(scope, start, end),
                "tushare_index_daily",
                "index_daily",
                1,
                "index_codes",
                scope,
                stage,
            )
        except TradeReturnError as error:
            self.index_missing.update(dict.fromkeys(days, error.failure.kind))
            return
        started = perf_counter()
        targets = set(days)
        closes = {
            row.trade_date: row.close
            for row in view.records
            if row.index_code == scope[0] and row.trade_date in targets
        }
        if (
            view.coverage.requested_units == len(days)
            and len(closes) == len(view.records) == view.coverage.successful_units
        ):
            self.index_close.update(closes)
        self.index_missing.update(
            dict.fromkeys(
                targets.difference(self.index_close),
                "upstream_unavailable" if failed else "coverage_insufficient",
            )
        )
        logger.debug("index %s %.6fs", stage, perf_counter() - started)

    def _read_options(
        self,
        start: date,
        end: date,
        days: tuple[date, ...],
        stage: str,
        *,
        prepare: bool = True,
        prior_ensure_failed: bool = False,
    ) -> None:
        scope = (self.product.product_code,)
        try:
            view, failed = self._export(
                self._options,
                options.OptionsDailyRange(scope, start, end),
                "tushare_equity_index_options",
                "options_daily",
                3,
                "product_codes",
                scope,
                stage,
                prepare=prepare,
            )
        except TradeReturnError as error:
            self.option_missing.update(dict.fromkeys(days, error.failure.kind))
            return

        self._option_records += len(view.records)
        if self._option_records > LIMITS.max_option_records:
            raise TradeReturnError(
                TradeReturnFailure(
                    "resource_limit_exceeded",
                    f"Option records ({self._option_records:,}) exceed the limit "
                    f"({LIMITS.max_option_records:,}).",
                    stage=stage,
                ),
                tuple(self.sources),
            )

        started = perf_counter()
        targets = set(days)
        groups = defaultdict(list)
        identities = set()
        malformed_days = set()
        for row in view.records:
            if row.product_code != scope[0] or row.trade_date not in targets:
                self.option_missing.update(dict.fromkeys(days, "coverage_insufficient"))
                logger.debug("index %s %.6fs", stage, perf_counter() - started)
                return
            identity = (row.trade_date, row.contract_code)
            if identity in identities:
                malformed_days.add(row.trade_date)
            identities.add(identity)
            groups[row.trade_date].append(row)

        if (
            view.coverage.requested_units != len(days)
            or len(groups) > view.coverage.successful_units
            or view.coverage.successful_units
            > len(groups)
            + sum(day < self.product.listing_date for day in days if day not in groups)
        ):
            self.option_missing.update(dict.fromkeys(days, "coverage_insufficient"))
            logger.debug("index %s %.6fs", stage, perf_counter() - started)
            return
        unresolved = []
        for day in days:
            if day in malformed_days:
                self.option_missing[day] = "coverage_insufficient"
            elif day in groups:
                self.chains[day] = tuple(groups[day])
            elif day < self.product.listing_date and view.coverage.complete:
                self.chains[day] = ()
            elif view.coverage.complete or start == end or day >= self.product.listing_date:
                self.option_missing[day] = (
                    "upstream_unavailable"
                    if failed or prior_ensure_failed
                    else "coverage_insufficient"
                )
            else:
                unresolved.append(day)
        logger.debug("index %s %.6fs", stage, perf_counter() - started)

        # A partial multi-day export cannot distinguish a successful zero-row
        # product-day from an uncovered day.
        for day in unresolved:
            self._read_options(day, day, (day,), stage, prepare=False, prior_ensure_failed=failed)

    def prepare_exit(
        self, dates: set[date], open_days: tuple[date, ...], *, stage: str = "expiry_options"
    ) -> None:
        missing = dates.difference(self.chains, self.option_missing)
        batch: list[date] = []
        for trade_day in open_days:
            if trade_day in missing:
                batch.append(trade_day)
            elif batch:
                self._read_option_windows(batch[0], batch[-1], tuple(batch), stage)
                batch.clear()
        if batch:
            self._read_option_windows(batch[0], batch[-1], tuple(batch), stage)
