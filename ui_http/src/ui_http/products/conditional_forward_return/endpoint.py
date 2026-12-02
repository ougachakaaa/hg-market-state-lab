"""Protected HTTP projection for the conditional forward return Case."""

import logging
from collections.abc import Callable, Coroutine
from dataclasses import dataclass, field, fields
from datetime import date
from math import isfinite
from re import fullmatch
from threading import Lock
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, FiniteFloat
from starlette.exceptions import HTTPException

from market_research_v2.studies.futures_basis.conditional_forward_return import (
    DEFAULT_CHART_MODE,
    MAX_HORIZON,
    ChartConfig,
    ChartMode,
    Coverage,
    Failure,
    ForwardDistribution,
    ForwardReturnError,
    ForwardReturnMetadata,
    ForwardReturnRequest,
    ForwardReturnResult,
    MissingChartParameter,
    Product,
    Stage,
    execute,
    get_metadata,
)

PATH = "/research/v2/futures-basis/conditional-forward-return"
_NO_STORE = {"Cache-Control": "no-store"}
_SLOT = Lock()
logger = logging.getLogger(__name__)


def _parse_date(value: object) -> date:
    if not isinstance(value, str) or not fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("Expected YYYY-MM-DD")
    return date.fromisoformat(value)


type WireDate = Annotated[date, BeforeValidator(_parse_date)]


def _positive_chart_number(value: object) -> float:
    if type(value) in (int, float):
        try:
            native = float(value)
            if isfinite(native) and native / 100 > 0:
                return native
        except OverflowError:
            pass
    raise ValueError("Expected a finite positive number representable as a ratio")


WireChartNumber = Annotated[
    float, BeforeValidator(_positive_chart_number), Field(gt=0)
]


class ForwardReturnBody(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    basis_lower_pp: FiniteFloat
    basis_upper_pp: FiniteFloat
    forward_horizon: Annotated[int, Field(ge=1, le=MAX_HORIZON)]
    product: Product = "IM"
    start_date: WireDate | None = None
    end_date: WireDate | None = None
    min_dte: Annotated[int, Field(ge=0)] | None = None
    max_dte: Annotated[int, Field(ge=0)] | None = None
    chart_mode: ChartMode = DEFAULT_CHART_MODE
    bin_width_pp: WireChartNumber = Field(default_factory=lambda: None)
    bandwidth_pp: WireChartNumber = Field(default_factory=lambda: None)


@dataclass(frozen=True)
class ForwardReturnResponse(ForwardReturnResult):
    distribution: ForwardDistribution = field(kw_only=True)


type ErrorKind = Failure | Literal["internal_error", "execution_busy"]
_STATUS: dict[ErrorKind, int] = {
    "invalid_request": 400,
    "coverage_insufficient": 409,
    "execution_busy": 409,
    "resource_limit_exceeded": 422,
    "calculation_failed": 422,
    "upstream_unavailable": 503,
    "internal_error": 500,
}


class ForwardReturnErrorBody(BaseModel):
    kind: ErrorKind
    detail: str
    param: str | None
    stage: Stage | None
    coverage: Coverage | None


class ForwardReturnErrorResponse(BaseModel):
    error: ForwardReturnErrorBody


def _error(
    kind: ErrorKind,
    detail: str,
    param: str | None = None,
    stage: Stage | None = None,
    coverage: Coverage | None = None,
) -> JSONResponse:
    body = ForwardReturnErrorResponse(
        error=ForwardReturnErrorBody(
            kind=kind,
            detail=detail,
            param=param,
            stage=stage,
            coverage=coverage,
        )
    )
    return JSONResponse(body.model_dump(mode="json"), _STATUS[kind], headers=_NO_STORE)


class ForwardReturnRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()

        async def validated(request: Request) -> Response:
            try:
                return await handler(request)
            except RequestValidationError as error:
                param = next(
                    (
                        field
                        for item in error.errors()
                        for field in item["loc"][1:]
                        if isinstance(field, str) and field in ForwardReturnBody.model_fields
                    ),
                    None,
                )
                return _error("invalid_request", "Enter valid research parameters.", param)
            except HTTPException as error:
                if error.status_code != 400:
                    raise
                return _error("invalid_request", "Enter valid research parameters.")
            except (OverflowError, RecursionError):
                return _error("invalid_request", "Enter valid research parameters.")

        return validated


router = APIRouter(route_class=ForwardReturnRoute)
_ERRORS: dict[int | str, dict[str, Any]] = {
    status: {"model": ForwardReturnErrorResponse} for status in (400, 409, 422, 503, 500)
}


@router.get(
    PATH + "/metadata",
    operation_id="get_conditional_forward_return_metadata",
    response_model=ForwardReturnMetadata,
    responses={500: _ERRORS[500]},
)
def metadata(response: Response) -> ForwardReturnMetadata | Response:
    response.headers.update(_NO_STORE)
    try:
        return get_metadata()
    except Exception:
        logger.exception("Forward return metadata failed")
        return _error("internal_error", "Research metadata could not be read.")


@router.post(
    PATH,
    operation_id="execute_conditional_forward_return",
    response_model=ForwardReturnResponse,
    responses=_ERRORS,
)
def run(body: ForwardReturnBody, response: Response) -> ForwardReturnResponse | Response:
    response.headers.update(_NO_STORE)
    if not _SLOT.acquire(blocking=False):
        return _error("execution_busy", "A forward return execution is already in progress.")
    try:
        omitted = MissingChartParameter.OMITTED
        result = execute(
            ForwardReturnRequest(
                body.basis_lower_pp,
                body.basis_upper_pp,
                body.forward_horizon,
                body.product,
                body.start_date,
                body.end_date,
                body.min_dte,
                body.max_dte,
                ChartConfig(
                    body.chart_mode,
                    body.bin_width_pp if "bin_width_pp" in body.model_fields_set else omitted,
                    body.bandwidth_pp if "bandwidth_pp" in body.model_fields_set else omitted,
                ),
            )
        )
        if result.distribution is None:
            raise RuntimeError("A chart-enabled Case result must include its distribution.")
        return ForwardReturnResponse(**{
            item.name: getattr(result, item.name) for item in fields(ForwardReturnResult)
        })
    except ForwardReturnError as error:
        return _error(error.kind, error.detail, error.param, error.stage, error.coverage)
    except Exception:
        logger.exception("Forward return execution failed")
        return _error("internal_error", "The research request could not be completed.")
    finally:
        _SLOT.release()
