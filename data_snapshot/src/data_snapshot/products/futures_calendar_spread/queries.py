"""Synchronous Daily Calendar Spread application operations."""

from dataclasses import replace
from datetime import date
from typing import cast

from .construction import construct_spread_days
from .daily_index import ExecutionIndexService, IndexService, prepare_daily_index
from .daily_spot import construct_daily_spot_comparisons
from .inputs import CalendarSpreadRequest, InputPreparationError
from .pair_days import CalendarSpreadDays, SpreadDayConstructionError
from .preparation import (
    CalendarService,
    ExecutionCalendarService,
    ExecutionFuturesService,
    FuturesService,
    prepare_inputs,
    prepare_inputs_for_execution,
)
from .query_models import CalendarSpreadQueryError, DailySpreadsRequest, DailySpreadsResult
from .source_context import EXECUTION_SOURCE_CONTEXT, SourceContext
from .validation import PublicInputError, validate_request


def _validate(product_code: str, start: date, end: date) -> None:
    try:
        validate_request(CalendarSpreadRequest(product_code, start, end))
    except PublicInputError as exc:
        raise CalendarSpreadQueryError(
            "invalid_request", "query_validation", "request", str(exc)
        ) from exc


def _collect(
    product_code: str,
    start: date,
    end: date,
    calendar_service: CalendarService | None,
    futures_service: FuturesService | None,
    *,
    execution: bool = False,
) -> CalendarSpreadDays:
    try:
        prepare = prepare_inputs_for_execution if execution else prepare_inputs
        prepared = prepare(
            product_code,
            start,
            end,
            calendar_service=cast(ExecutionCalendarService | None, calendar_service),
            futures_service=cast(ExecutionFuturesService | None, futures_service),
        )
        return construct_spread_days(prepared)
    except InputPreparationError as exc:
        raise CalendarSpreadQueryError(
            exc.category,
            exc.stage,
            exc.dependency,
            "Input preparation failed",
            evidence=exc.evidence,
            reason_code=exc.reason_code,
            operation=exc.operation,
            attempts=exc.attempts,
        ) from exc
    except SpreadDayConstructionError as exc:
        raise CalendarSpreadQueryError(
            exc.category,
            exc.stage,
            exc.dependency,
            "Observation construction failed",
            method="compute_calendar_spread" if exc.dependency == "financial_core" else None,
            trade_date=exc.trade_date,
            near_slot=exc.near_slot,
            far_slot=exc.far_slot,
            evidence=prepared.evidence,
            prepared_inputs=prepared,
            attempts=prepared.attempts,
        ) from exc


def query_daily_spreads(
    product_code: str,
    trade_date: date,
    *,
    calendar_service: CalendarService | None = None,
    futures_service: FuturesService | None = None,
    index_service: IndexService | None = None,
) -> DailySpreadsResult:
    return _daily_spreads(
        product_code,
        trade_date,
        calendar_service=calendar_service,
        futures_service=futures_service,
        index_service=index_service,
        execution=False,
    )


def execute_daily_spreads(
    product_code: str,
    trade_date: date,
    *,
    calendar_service: ExecutionCalendarService | None = None,
    futures_service: ExecutionFuturesService | None = None,
    index_service: ExecutionIndexService | None = None,
) -> DailySpreadsResult:
    return _daily_spreads(
        product_code,
        trade_date,
        calendar_service=calendar_service,
        futures_service=futures_service,
        index_service=index_service,
        execution=True,
    )


def _daily_spreads(
    product_code: str,
    trade_date: date,
    *,
    calendar_service: CalendarService | None = None,
    futures_service: FuturesService | None = None,
    index_service: IndexService | None = None,
    execution: bool,
) -> DailySpreadsResult:
    _validate(product_code, trade_date, trade_date)
    collection = _collect(
        product_code, trade_date, trade_date, calendar_service, futures_service, execution=execution
    )
    reference, evidence = prepare_daily_index(
        product_code, trade_date, calendar_service=calendar_service,
        index_service=index_service, execution=execution,
    )
    source = EXECUTION_SOURCE_CONTEXT if execution else SourceContext()
    source = replace(source, limitations=(*source.limitations,
        "Daily SSE Calendar and Index exports are independent snapshots; the same-day "
        "index Close supplies independent Daily futures–spot comparisons, never "
        "calendar-spread or historical calculations. "
        "Reference preparation follows the selected read-only or explicit execution permission.",
    ))
    return DailySpreadsResult(
        DailySpreadsRequest(product_code, trade_date),
        collection,
        reference,
        evidence,
        construct_daily_spot_comparisons(
            collection.days[0], collection.prepared_inputs, reference, evidence
        ),
        source,
    )
