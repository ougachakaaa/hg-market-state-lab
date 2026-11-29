"""Case defaults and read-only CFFEX calendar proof."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from data_lake import InvalidRequestError, OperationError
from data_lake.datasets.tushare_trade_calendar import (
    TradeCalendarExport,
    TradeCalendarRange,
    TradeCalendarRecord,
    create_service,
)

from .data import _coverage_counts, _matches_view, _measure
from .models import (
    AnnualizedBasisDistributionError,
    AnnualizedBasisDistributionMetadata,
    CalendarStatus,
    Constraints,
    Coverage,
    Defaults,
    Exclusions,
    PriceType,
    Product,
    ProductMetadata,
    Window,
    WindowCoverage,
)

LISTING: dict[Product, date] = {
    "IF": date(2010, 4, 16),
    "IH": date(2015, 4, 16),
    "IC": date(2015, 4, 16),
    "IM": date(2022, 7, 22),
}
PRICE_TYPES: tuple[PriceType, ...] = ("open", "high", "low", "close", "settle")
DEFAULTS = Defaults()
CONSTRAINTS = Constraints()
ONE_DAY = timedelta(days=1)
SHANGHAI = ZoneInfo("Asia/Shanghai")


def today() -> date:
    return datetime.now(SHANGHAI).date()


def _proof(
    view: TradeCalendarExport,
    window: Window,
) -> tuple[date | None, WindowCoverage]:
    if (
        not isinstance(view, TradeCalendarExport)
        or not _matches_view(view, "tushare_trade_calendar", "calendar", 1, window)
        or view.scope.exchange != "CFFEX"
    ):
        raise ValueError("Invalid Calendar export")
    counts = _coverage_counts(view.coverage)
    if counts[0] != 31 or counts[1] != len(view.records):
        raise ValueError("Inconsistent Calendar coverage")
    previous_open = None
    previous_day = window.start_date - ONE_DAY
    for row in view.records:
        if (
            not isinstance(row, TradeCalendarRecord)
            or row.exchange != "CFFEX"
            or type(row.cal_date) is not date
            or not previous_day < row.cal_date <= window.end_date
            or type(row.is_open) is not int
            or row.is_open not in (0, 1)
            or (row.pretrade_date is not None and type(row.pretrade_date) is not date)
        ):
            raise ValueError("Invalid Calendar record")
        if (row.cal_date - previous_day).days != 1:
            previous_open = None
        if row.is_open:
            previous_open = row.cal_date
        previous_day = row.cal_date
    return (
        previous_open if previous_day == window.end_date else None,
        WindowCoverage(window.start_date, window.end_date, *counts),
    )


def resolve_end(
    execution_date: date,
    *,
    ensure: bool,
) -> tuple[date | None, CalendarStatus, WindowCoverage | None]:
    window = Window(execution_date - timedelta(days=31), execution_date - ONE_DAY)
    request = TradeCalendarRange("CFFEX", window.start_date, window.end_date)
    coverage = None
    try:
        service = create_service()
        end, coverage = _proof(_measure("Trade Calendar export", service.export, request), window)
        if end is None and ensure:
            _measure("Trade Calendar ensure", service.ensure, request)
            end, coverage = _proof(
                _measure("Trade Calendar export", service.export, request), window
            )
    except (
        OperationError,
        InvalidRequestError,
        AnnualizedBasisDistributionError,
        ValueError,
        AttributeError,
    ):
        return None, "upstream_unavailable", coverage
    return end, "available" if end is not None else "coverage_insufficient", coverage


def require_end(execution_date: date) -> tuple[date, WindowCoverage | None]:
    end, status, coverage = resolve_end(execution_date, ensure=True)
    if end is None:
        kind = (
            "upstream_unavailable" if status == "upstream_unavailable" else "coverage_insufficient"
        )
        detail = (
            "The required CFFEX calendar is unavailable or inconsistent."
            if kind == "upstream_unavailable"
            else "The previous CFFEX trading day could not be proved."
        )
        raise AnnualizedBasisDistributionError(
            kind,
            detail,
            stage="calendar",
            coverage=Coverage((), (), None, Exclusions(), coverage),
        )
    return end, coverage


def get_metadata() -> AnnualizedBasisDistributionMetadata:
    execution_date = today()
    end, status, _ = resolve_end(execution_date, ensure=False)
    return AnnualizedBasisDistributionMetadata(
        tuple(ProductMetadata(product, listed) for product, listed in LISTING.items()),
        PRICE_TYPES,
        DEFAULTS,
        CONSTRAINTS,
        execution_date,
        end,
        status,
    )
