"""Prepare aligned observations through the two published DataLake services."""

import logging
from collections import Counter
from collections.abc import Callable
from datetime import date
from math import isfinite
from time import perf_counter
from typing import TypeGuard

from data_lake import (
    CoverageResult,
    CredentialMissingError,
    EnsureResult,
    ExportEnvelope,
    InvalidRequestError,
    OperationError,
)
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
from data_lake.datasets.tushare_index_daily import create_service as create_index_service

from .models import (
    AnnualizedBasisDistributionError,
    Coverage,
    DataStage,
    Exclusions,
    IndexCoverage,
    Observation,
    PriceType,
    Product,
    Window,
    WindowCoverage,
)

logger = logging.getLogger(__name__)


def _unavailable() -> AnnualizedBasisDistributionError:
    return AnnualizedBasisDistributionError(
        "upstream_unavailable", "The required market data is unavailable or inconsistent.",
    )


def _measure[R, T](label: str, operation: Callable[[R], T], request: R) -> T:
    start = perf_counter()
    try:
        result = operation(request)
        if isinstance(result, EnsureResult):
            logger.info(
                "%s coverage: %d reused, %d attempted, %d succeeded",
                label, result.already_successful_units,
                result.attempted_units, result.succeeded_units,
            )
        return result
    finally:
        logger.info("%s took %.6f s", label, perf_counter() - start)


def _coverage_counts(coverage: CoverageResult) -> tuple[int, int, int, int, int, bool]:
    if not isinstance(coverage, CoverageResult):
        raise _unavailable()
    counts = (
        coverage.requested_units, coverage.successful_units, coverage.missing_units,
        coverage.pending_units, coverage.failed_units,
    )
    if (
        any(type(value) is not int or value < 0 for value in counts)
        or counts[0] != sum(counts[1:])
        or coverage.complete is not (counts[0] == counts[1])
    ):
        raise _unavailable()
    return (*counts, coverage.complete)


def _matches_view(
    view: ExportEnvelope, dataset: str, name: str, version: int, window: Window,
) -> bool:
    return (
        view.dataset == dataset and view.view == name and view.export_schema_version == version
        and getattr(view.window, "start_date", None) == window.start_date
        and getattr(view.window, "end_date", None) == window.end_date
    )


def _is_positive_price(value: object) -> TypeGuard[float | int]:
    return (
        isinstance(value, float | int) and not isinstance(value, bool)
        and isfinite(value) and value > 0
    )


def _candidate(
    row: FuturesDailyRow, price_type: PriceType, exclusions: Counter[str],
) -> tuple[FuturesDailyRow, int, float] | None:
    dte = (row.delist_date - row.trade_date).days
    price = getattr(row, price_type)
    if not row.list_date <= row.trade_date <= row.delist_date:
        exclusions["outside_lifecycle"] += 1
    elif dte <= 0:
        exclusions["nonpositive_dte"] += 1
    elif not _is_positive_price(price):
        exclusions["invalid_futures_price"] += 1
    else:
        return row, dte, price
    return None


def prepare(
    product: Product, price_type: PriceType, windows: tuple[Window, ...],
    calendar: WindowCoverage | None = None,
) -> tuple[list[Observation], Coverage]:
    observations: list[Observation] = []
    futures_coverage: list[WindowCoverage] = []
    index_coverage: list[IndexCoverage] = []
    exclusions: Counter[str] = Counter()
    stage: DataStage = "futures"

    def diagnostic() -> Coverage:
        observation_window = None
        if observations:
            days = [row.trade_date for row in observations]
            observation_window = Window(min(days), max(days))
        return Coverage(
            tuple(futures_coverage), tuple(index_coverage), observation_window,
            Exclusions(**exclusions), calendar,
        )

    def insufficient() -> AnnualizedBasisDistributionError:
        return AnnualizedBasisDistributionError(
            "coverage_insufficient", "Required historical market data is incomplete.",
            coverage=diagnostic(), stage=stage,
        )

    if not windows:
        return observations, diagnostic()

    underlying: str | None = None
    observed_keys: set[tuple[str, date]] = set()
    try:
        futures = create_futures_service()
        index = None
        for window in windows:
            stage = "futures"
            futures_request = FuturesDailyRange((product,), window.start_date, window.end_date)
            _measure("Futures Daily ensure", futures.ensure, futures_request)
            view = _measure("Futures Daily export", futures.export, futures_request)
            if (
                not isinstance(view, FuturesDailyExport)
                or not _matches_view(
                    view, "tushare_equity_index_futures", "futures_daily", 2, window,
                )
                or not isinstance(view.scope, FuturesDailyScope)
                or view.scope.product_codes != (product,)
            ):
                raise _unavailable()
            futures_coverage.append(WindowCoverage(
                window.start_date, window.end_date, *_coverage_counts(view.coverage),
            ))
            if not view.coverage.complete:
                raise insufficient()
            if not view.coverage.successful_units and view.records:
                raise _unavailable()

            candidates = []
            for row in view.records:
                key = (row.contract_code, row.trade_date)
                if (
                    not row.contract_code or row.product_code != product
                    or not row.underlying_index_code
                    or not window.start_date <= row.trade_date <= window.end_date
                    or key in observed_keys
                ):
                    raise _unavailable()
                observed_keys.add(key)
                if underlying is None:
                    underlying = row.underlying_index_code
                if underlying != row.underlying_index_code:
                    raise _unavailable()
                candidate = _candidate(row, price_type, exclusions)
                if candidate is not None:
                    candidates.append(candidate)

            if not candidates:
                continue
            stage = "index"
            assert underlying is not None
            days = [row.trade_date for row, _, _ in candidates]
            index_window = Window(min(days), max(days))
            index_request = IndexDailyRange(
                (underlying,), index_window.start_date, index_window.end_date,
            )
            if index is None:
                index = create_index_service()
            _measure("Index Daily ensure", index.ensure, index_request)
            index_view = _measure("Index Daily export", index.export, index_request)
            if (
                not isinstance(index_view, IndexDailyExport)
                or not _matches_view(
                    index_view, "tushare_index_daily", "index_daily", 1, index_window,
                )
                or not isinstance(index_view.scope, IndexDailyScope)
                or index_view.scope.index_codes != (underlying,)
            ):
                raise _unavailable()
            index_coverage.append(IndexCoverage(
                index_window.start_date, index_window.end_date,
                *_coverage_counts(index_view.coverage), underlying,
            ))
            if not index_view.coverage.complete:
                raise insufficient()
            index_rows: dict[date, IndexDailyRow] = {}
            for index_row in index_view.records:
                day = index_row.trade_date
                if (
                    index_row.index_code != underlying or day in index_rows
                    or not index_window.start_date <= day <= index_window.end_date
                ):
                    raise _unavailable()
                index_rows[day] = index_row
            if any(day not in index_rows for day in days):
                raise insufficient()
            if len(index_rows) != index_view.coverage.successful_units:
                raise _unavailable()

            index_price_type = "close" if price_type == "settle" else price_type
            for row, dte, futures_price in candidates:
                index_price = getattr(index_rows[row.trade_date], index_price_type)
                if not _is_positive_price(index_price):
                    exclusions["invalid_index_price"] += 1
                    continue
                basis = futures_price - index_price
                basis_rate = basis / index_price
                annualized = basis_rate * 365 / dte
                if not all(map(isfinite, (basis, basis_rate, annualized))):
                    exclusions["nonfinite_rate"] += 1
                    continue
                observations.append(Observation(
                    row.contract_code, underlying, row.trade_date, row.delist_date, dte,
                    futures_price, index_price, basis, basis_rate, annualized,
                ))
    except CredentialMissingError:
        raise AnnualizedBasisDistributionError(
            "upstream_unavailable", "Market data source credentials are missing.",
            stage=stage, coverage=diagnostic(),
        ) from None
    except (OperationError, InvalidRequestError, AttributeError):
        raise AnnualizedBasisDistributionError(
            "upstream_unavailable", "The required market data is unavailable or inconsistent.",
            stage=stage, coverage=diagnostic(),
        ) from None
    except AnnualizedBasisDistributionError as error:
        if error.stage is not None:
            raise
        raise AnnualizedBasisDistributionError(
            error.kind, error.detail, stage=stage, coverage=diagnostic(),
        ) from None
    return observations, diagnostic()
