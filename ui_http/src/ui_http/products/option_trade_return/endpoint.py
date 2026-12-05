"""Protected HTTP transport for Option Trade Return."""

from collections.abc import Callable, Coroutine
from datetime import date
from logging import getLogger
from re import fullmatch
from threading import Lock
from time import perf_counter
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, TypeAdapter
from starlette.exceptions import HTTPException

from market_research_v2.studies.equity_index_options.trade_return import (
    Axis,
    SourceCoverage,
    TradeReturnError,
    TradeReturnMetadata,
    TradeReturnPlan,
    TradeReturnRequest,
    TradeReturnResult,
    execute,
    execute_sweep,
    get_metadata,
)

PATH = "/research/v2/equity-index-options/trade-return"
_NO_STORE = {"Cache-Control": "no-store"}
_SLOT = Lock()
logger = getLogger(__name__)
_RESULT = TypeAdapter(TradeReturnResult)


def _parse_date(value: object) -> date:
    if not isinstance(value, str) or not fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("Expected YYYY-MM-DD")
    return date.fromisoformat(value)


type WireDate = Annotated[date, BeforeValidator(_parse_date)]


class OptionTradeReturnFixedBody(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    product_code: str
    entry_start_date: WireDate
    entry_end_date: WireDate
    observation_end_date: WireDate
    entry_rule: str = "UNCONDITIONAL"
    exit_rule: str = "AT_EXPIRY"


class OptionTradeReturnBody(OptionTradeReturnFixedBody):
    call_put: str
    expiry_slot: str
    strike_rank: str


class OptionTradeReturnAxisBody(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    name: str
    values: list[str]


class OptionTradeReturnSweepBody(OptionTradeReturnFixedBody):
    axes: list[OptionTradeReturnAxisBody] = Field(default_factory=list)


type OptionTradeReturnErrorKind = Literal[
    "invalid_request",
    "coverage_insufficient",
    "execution_busy",
    "resource_limit_exceeded",
    "calculation_failed",
    "upstream_unavailable",
    "internal_error",
]
_STATUS: dict[OptionTradeReturnErrorKind, int] = {
    "invalid_request": 400,
    "coverage_insufficient": 409,
    "execution_busy": 409,
    "resource_limit_exceeded": 422,
    "calculation_failed": 422,
    "upstream_unavailable": 503,
    "internal_error": 500,
}


class OptionTradeReturnErrorBody(BaseModel):
    kind: OptionTradeReturnErrorKind
    detail: str
    param: str | None
    stage: str | None
    coverage: tuple[SourceCoverage, ...] | None


class OptionTradeReturnErrorResponse(BaseModel):
    error: OptionTradeReturnErrorBody


def _error(
    kind: OptionTradeReturnErrorKind,
    detail: str,
    param: str | None = None,
    stage: str | None = None,
    coverage: tuple[SourceCoverage, ...] | None = None,
) -> JSONResponse:
    body = OptionTradeReturnErrorResponse(
        error=OptionTradeReturnErrorBody(
            kind=kind,
            detail=detail,
            param=param,
            stage=stage,
            coverage=coverage,
        ),
    )
    return JSONResponse(body.model_dump(mode="json"), status_code=_STATUS[kind], headers=_NO_STORE)


class OptionTradeReturnRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()

        async def validated(request: Request) -> Response:
            if request.query_params:
                return _error("invalid_request", "This operation does not accept query parameters.")
            try:
                return await handler(request)
            except RequestValidationError as error:
                location = error.errors()[0]["loc"]
                param = location[1] if len(location) > 1 and isinstance(location[1], str) else None
                return _error("invalid_request", "Enter valid option research parameters.", param)
            except HTTPException as error:
                if error.status_code != 400:
                    raise
                return _error("invalid_request", "Enter valid option research parameters.")
            except (OverflowError, RecursionError):
                return _error("invalid_request", "Enter valid option research parameters.")

        return validated


router = APIRouter(route_class=OptionTradeReturnRoute)
_ERRORS: dict[int | str, dict[str, Any]] = {
    status: {"model": OptionTradeReturnErrorResponse} for status in (400, 409, 422, 503, 500)
}


@router.get(
    PATH + "/metadata",
    operation_id="get_option_trade_return_metadata",
    response_model=TradeReturnMetadata,
    responses={400: _ERRORS[400], 500: _ERRORS[500]},
)
def metadata(response: Response) -> TradeReturnMetadata | Response:
    response.headers.update(_NO_STORE)
    try:
        return get_metadata()
    except Exception:
        logger.exception("Option trade return metadata failed")
        return _error("internal_error", "Research metadata could not be read.")


def _run(call: Callable[[], TradeReturnResult]) -> Response:
    if not _SLOT.acquire(blocking=False):
        return _error("execution_busy", "An option trade return execution is already in progress.")
    try:
        result = call()
        started = perf_counter()
        content = _RESULT.dump_json(result, warnings="error")
        logger.debug("HTTP serialization %.6fs", perf_counter() - started)
        return Response(content, media_type="application/json", headers=_NO_STORE)
    except TradeReturnError as error:
        failure = error.failure
        return _error(
            failure.kind, failure.detail, failure.param, failure.stage, error.coverage or None
        )
    except Exception:
        logger.exception("Option trade return execution failed")
        return _error("internal_error", "The research request could not be completed.")
    finally:
        _SLOT.release()


@router.post(
    PATH,
    operation_id="execute_option_trade_return",
    response_model=TradeReturnResult,
    responses=_ERRORS,
)
def single(body: OptionTradeReturnBody) -> Response:
    return _run(lambda: execute(TradeReturnRequest(**body.model_dump())))


@router.post(
    PATH + "/sweep",
    operation_id="sweep_option_trade_return",
    response_model=TradeReturnResult,
    responses=_ERRORS,
)
def sweep(body: OptionTradeReturnSweepBody) -> Response:
    axes = None
    if "axes" in body.model_fields_set:
        axes = tuple(Axis(axis.name, tuple(axis.values)) for axis in body.axes)
    plan = TradeReturnPlan(**body.model_dump(exclude={"axes"}), axes=axes)
    return _run(lambda: execute_sweep(plan))
