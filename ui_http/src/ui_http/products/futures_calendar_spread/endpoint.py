"""Daily delivery delegates solely to the public Calendar Spread facade."""

from collections.abc import Callable
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Response
from starlette.concurrency import run_in_threadpool

from data_snapshot.products.futures_calendar_spread import (
    BasisHistoryResult,
    CalendarSpreadQueryError,
    DailyPriceSpreadsResult,
    DailySpreadsResult,
    PriceBasis,
    execute_basis_history,
    execute_daily_spreads,
    get_basis_history_metadata,
    query_basis_history,
    query_daily_spreads,
    query_daily_spreads_by_price,
)

from .schemas import (
    BasisHistoryExecutionRequest,
    BasisHistoryMetadataResponse,
    BasisHistoryRequest,
    BasisHistoryResponse,
    DailyErrorResponse,
    DailyPriceRequest,
    DailyPriceResponse,
    DailyRequest,
    DailyResponse,
    PriceContract,
    Product,
)
from .transport import (
    HISTORY_EXECUTION_PATH,
    HISTORY_METADATA_PATH,
    HISTORY_PATH,
    PRICE_DAILY_PATH,
    CalendarSpreadRoute,
    execute,
)

ROUTE_PATH = "/data/futures-calendar-spread"
router = APIRouter(tags=["Futures Calendar Spread"], route_class=CalendarSpreadRoute)


def get_daily_query() -> Callable[..., DailySpreadsResult]:
    return query_daily_spreads


def get_daily_price_query() -> Callable[..., DailyPriceSpreadsResult]:
    return query_daily_spreads_by_price


def get_daily_execution() -> Callable[..., DailySpreadsResult]:
    return execute_daily_spreads


def get_history_query() -> Callable[..., BasisHistoryResult]:
    return query_basis_history


def get_history_execution() -> Callable[..., BasisHistoryResult]:
    return execute_basis_history


def project_history(
    result: BasisHistoryResult, product: Product, basis: PriceBasis,
    start: date | None, end: date | None,
) -> BasisHistoryResponse:
    if (result.product_code, result.price_basis) != (product, basis):
        raise ValueError("History result request mismatch")
    actual = result.read_window
    if start is not None and (actual.start_date, actual.end_date) != (start, end):
        raise ValueError("History result window mismatch")
    return BasisHistoryResponse.model_validate(result)


def responses(model: type[DailyErrorResponse]) -> dict[int | str, dict[str, Any]]:
    return {status: {"model": model} for status in (400, 409, 413, 422, 500, 502, 503)}


@router.get(
    HISTORY_PATH,
    operation_id="query_futures_calendar_spread_history",
    response_model=BasisHistoryResponse,
    responses={status: {"model": DailyErrorResponse} for status in (400, 413, 500, 502, 503)},
)
async def history(
    params: Annotated[BasisHistoryRequest, Query()],
    query: Annotated[Callable[..., BasisHistoryResult], Depends(get_history_query)],
) -> Response:
    def query_and_project() -> BasisHistoryResponse:
        dates = {} if params.start_date is None else {
            "start_date": params.start_date, "end_date": params.end_date,
        }
        return project_history(
            query(params.product_code, price_basis=params.price_basis, **dates),
            params.product_code, params.price_basis, params.start_date, params.end_date,
        )

    return await run_in_threadpool(execute, query_and_project, CalendarSpreadQueryError)


@router.post(
    HISTORY_EXECUTION_PATH,
    operation_id="execute_futures_calendar_spread_history",
    response_model=BasisHistoryResponse,
    responses={status: {"model": DailyErrorResponse} for status in (400, 413, 500, 502, 503)},
)
async def history_execution(
    body: BasisHistoryExecutionRequest,
    operation: Annotated[Callable[..., BasisHistoryResult], Depends(get_history_execution)],
) -> Response:
    def prepare_and_project() -> BasisHistoryResponse:
        result = operation(
            body.product_code, price_basis=body.price_basis,
            start_date=body.start_date, end_date=body.end_date,
        )
        return project_history(
            result, body.product_code, body.price_basis, body.start_date, body.end_date,
        )

    return await run_in_threadpool(execute, prepare_and_project, CalendarSpreadQueryError)


@router.get(
    HISTORY_METADATA_PATH,
    operation_id="get_futures_calendar_spread_history_metadata",
    response_model=BasisHistoryMetadataResponse,
    responses={status: {"model": DailyErrorResponse} for status in (400, 413, 500, 503)},
)
async def history_metadata() -> Response:
    def project_metadata() -> BasisHistoryMetadataResponse:
        metadata = get_basis_history_metadata()
        return BasisHistoryMetadataResponse.model_validate({
            "today": metadata.today, "listing_dates": dict(metadata.listing_dates),
        })

    return await run_in_threadpool(execute, project_metadata, CalendarSpreadQueryError)


@router.get(
    ROUTE_PATH,
    operation_id="query_futures_calendar_spread",
    response_model=DailyResponse,
    responses=responses(DailyErrorResponse),
)
async def daily(
    params: Annotated[DailyRequest, Query()],
    query: Annotated[Callable[..., DailySpreadsResult], Depends(get_daily_query)],
) -> Response:
    return await run_in_threadpool(
        execute,
        lambda: project_daily(query(params.product_code, params.trade_date)),
        CalendarSpreadQueryError,
    )


@router.get(
    PRICE_DAILY_PATH,
    operation_id="query_futures_calendar_spread_daily_by_price",
    response_model=DailyPriceResponse,
    responses=responses(DailyErrorResponse),
)
async def daily_price(
    params: Annotated[DailyPriceRequest, Query()],
    query: Annotated[Callable[..., DailyPriceSpreadsResult], Depends(get_daily_price_query)],
) -> Response:
    def query_and_project() -> DailyPriceResponse:
        result = query(params.product_code, params.trade_date, price_basis=params.price_basis)
        request = result.request
        if (request.product_code, request.trade_date, request.price_basis) != (
            params.product_code, params.trade_date, params.price_basis,
        ):
            raise ValueError("Daily price result request mismatch")
        return project_daily_price(result)

    return await run_in_threadpool(execute, query_and_project, CalendarSpreadQueryError)


@router.post(
    ROUTE_PATH + "/query",
    operation_id="execute_futures_calendar_spread",
    response_model=DailyResponse,
    responses=responses(DailyErrorResponse),
)
async def daily_execution(
    body: DailyRequest,
    operation: Annotated[Callable[..., DailySpreadsResult], Depends(get_daily_execution)],
) -> Response:
    return await run_in_threadpool(
        execute,
        lambda: project_daily(operation(body.product_code, body.trade_date)),
        CalendarSpreadQueryError,
    )


def project_daily(result: DailySpreadsResult) -> DailyResponse:
    reference = result.underlying_index
    # Evidence and original provider failures stay in the owning Product.
    dto = DailyResponse.model_validate({
        "case": result.case,
        "definition_version": result.definition_version,
        "request": result.request,
        "day": result.day,
        "accounting": result.accounting,
        "source_context": result.source_context,
        "futures_spot_comparisons": tuple({
            "product_code": item.product_code,
            "trade_date": item.trade_date,
            "slot": item.slot,
            "futures": item.futures,
            "underlying_index": item.underlying_index,
            "remaining_days": item.remaining_days,
            "expiry_stage": item.expiry_stage,
            "signed_spread": item.signed_spread,
            "annualized_point_spread": item.annualized_point_spread,
            "annualized_spread_ratio": item.annualized_spread_ratio,
            "outcome": item.outcome,
            "reason": item.reason,
            "failure_category": item.failure_category,
            "definition_version": item.definition_version,
        } for item in result.futures_spot_comparisons),
        "underlying_index": {
            "index_code": reference.index_code,
            "trade_date": reference.trade_date,
            "close": reference.close,
            "availability": reference.availability,
            "reason_code": reference.reason_code,
            "failure_category": reference.failure_category,
        },
    })
    return dto


def project_daily_price(result: DailyPriceSpreadsResult) -> DailyPriceResponse:
    day = result.day
    contracts: dict[str, PriceContract] = {}
    if day.resolution is not None:
        for mapping in day.resolution.mappings:
            contract = mapping.contract
            if contract is not None:
                code = contract.contract_code
                contracts[code] = PriceContract(
                    contract_code=code,
                    price=result.futures_prices[code],
                    delist_date=contract.delist_date,
                )
    return DailyPriceResponse.model_validate({
        "case": result.case,
        "definition_version": result.definition_version,
        "request": result.request,
        "futures_price_field": result.futures_price_field,
        "index_price_field": result.index_price_field,
        "day": {
            "trade_date": day.trade_date,
            "status": day.status,
            "reason": day.reason,
            "observations": tuple({
                "product_code": pair.product_code,
                "trade_date": pair.trade_date,
                "near_slot": pair.near_slot,
                "far_slot": pair.far_slot,
                "near": None if pair.near is None else contracts[pair.near.contract_code],
                "far": None if pair.far is None else contracts[pair.far.contract_code],
                "delta_days": pair.delta_days,
                "near_dte_days": pair.near_dte_days,
                "expiry_stage": pair.expiry_stage,
                "metrics": pair.metrics,
                "outcome": pair.outcome,
                "reason": pair.reason,
            } for pair in day.observations),
        },
        "accounting": result.accounting,
        "source_context": result.source_context,
        "underlying_index": result.underlying_index,
        "futures_spot_comparisons": tuple({
            "product_code": item.product_code,
            "trade_date": item.trade_date,
            "slot": item.slot,
            "futures": None if item.futures is None else contracts[item.futures.contract_code],
            "underlying_index": item.underlying_index,
            "remaining_days": item.remaining_days,
            "expiry_stage": item.expiry_stage,
            "signed_spread": item.signed_spread,
            "annualized_point_spread": item.annualized_point_spread,
            "annualized_spread_ratio": item.annualized_spread_ratio,
            "outcome": item.outcome,
            "reason": item.reason,
            "failure_category": item.failure_category,
            "definition_version": item.definition_version,
        } for item in result.futures_spot_comparisons),
    })
