"""HTTP delivery for the synchronous Annualized Basis Distribution Case."""

import logging
from collections.abc import Callable, Coroutine
from datetime import date
from re import fullmatch
from threading import Lock
from time import perf_counter
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, FiniteFloat, TypeAdapter
from starlette.exceptions import HTTPException

from market_research_v2.studies.futures_basis.annualized_basis_distribution import (
    AnnualizedBasisDistributionError,
    AnnualizedBasisDistributionMetadata,
    AnnualizedBasisDistributionRequest,
    AnnualizedBasisDistributionResult,
    Combination,
    Constraints,
    Coverage,
    DataStage,
    Defaults,
    PriceType,
    Product,
    execute,
    get_metadata,
)

PATH = "/research/v2/futures-basis/annualized-basis-distribution"
_SLOT = Lock()
_DEFAULTS = Defaults()
_CONSTRAINTS = Constraints()
logger = logging.getLogger(__name__)
type WireResult = Annotated[AnnualizedBasisDistributionResult, Field(discriminator="chart_mode")]
_RESULT = TypeAdapter(WireResult)
_METADATA = TypeAdapter(AnnualizedBasisDistributionMetadata)
_NO_STORE = {"Cache-Control": "no-store"}
_PARAMS = frozenset(
    {
        "product",
        "price_type",
        "bin_width_pp",
        "combinations",
        "id",
        "name",
        "start_date",
        "end_date",
        "min_dte",
        "max_dte",
        "chart_mode",
        "bandwidth_pp",
        "lower_tail_exclusion_pct",
        "upper_tail_exclusion_pct",
    }
)

type AnnualizedBasisDistributionErrorKind = Literal[
    "invalid_request",
    "invalid_bin_width",
    "coverage_insufficient",
    "upstream_unavailable",
    "execution_busy",
    "internal_error",
    "resource_limit_exceeded",
    "calculation_failed",
]
_STATUS: dict[AnnualizedBasisDistributionErrorKind, int] = {
    "invalid_request": 400,
    "invalid_bin_width": 400,
    "coverage_insufficient": 409,
    "execution_busy": 409,
    "resource_limit_exceeded": 422,
    "calculation_failed": 422,
    "upstream_unavailable": 503,
    "internal_error": 500,
}


def _parse_date(value: object) -> date:
    if not isinstance(value, str) or not fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("Expected YYYY-MM-DD")
    return date.fromisoformat(value)


type WireDate = Annotated[date, BeforeValidator(_parse_date)]


class CombinationBody(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: Annotated[str, Field(min_length=1)]
    name: Annotated[str, Field(min_length=1)]
    start_date: WireDate | None = None
    end_date: WireDate | None = None
    min_dte: Annotated[int, Field(ge=0)] | None = None
    max_dte: Annotated[int, Field(ge=0)] | None = None


class ExecuteBody(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    product: Product = _DEFAULTS.product
    price_type: PriceType = _DEFAULTS.price_type
    lower_tail_exclusion_pct: Annotated[FiniteFloat, Field(ge=0, lt=100)] = (
        _DEFAULTS.lower_tail_exclusion_pct
    )
    upper_tail_exclusion_pct: Annotated[FiniteFloat, Field(ge=0, lt=100)] = (
        _DEFAULTS.upper_tail_exclusion_pct
    )
    combinations: Annotated[
        list[CombinationBody],
        Field(
            min_length=_CONSTRAINTS.min_combinations,
            max_length=_CONSTRAINTS.max_combinations,
        ),
    ]


class HistogramBody(ExecuteBody):
    chart_mode: Literal["histogram"] = "histogram"
    bin_width_pp: Annotated[FiniteFloat, Field(json_schema_extra={"exclusiveMinimum": 0})] = (
        _DEFAULTS.bin_width_pp
    )


class KDEBody(ExecuteBody):
    chart_mode: Literal["kde"]
    bandwidth_pp: Annotated[FiniteFloat, Field(gt=0)] = _DEFAULTS.bandwidth_pp


class AnnualizedBasisDistributionErrorBody(BaseModel):
    kind: AnnualizedBasisDistributionErrorKind
    detail: str
    param: str | None
    combination_id: str | None
    stage: DataStage | None
    coverage: Coverage | None


class AnnualizedBasisDistributionErrorResponse(BaseModel):
    error: AnnualizedBasisDistributionErrorBody


def _error(
    kind: AnnualizedBasisDistributionErrorKind,
    detail: str,
    param: str | None = None,
    coverage: Coverage | None = None,
    *,
    combination_id: str | None = None,
    stage: DataStage | None = None,
) -> JSONResponse:
    body = AnnualizedBasisDistributionErrorResponse(
        error=AnnualizedBasisDistributionErrorBody(
            kind=kind,
            detail=detail,
            param=param,
            coverage=coverage,
            combination_id=combination_id,
            stage=stage,
        )
    )
    return JSONResponse(
        body.model_dump(mode="json"),
        status_code=_STATUS[kind],
        headers=_NO_STORE,
    )


def _invalid_request(
    param: str | None = None,
    combination_id: str | None = None,
) -> JSONResponse:
    return _error(
        "invalid_request",
        "Body must match the research request schema.",
        param,
        combination_id=combination_id,
    )


def _validation_error(error: RequestValidationError) -> JSONResponse:
    entries = error.errors()
    # The schema union has two branches. Prefer the one selected by the submitted mode.
    body = error.body
    if isinstance(body, dict) and body.get("chart_mode", "histogram") in ("histogram", "kde"):
        branch = "KDEBody" if body.get("chart_mode") == "kde" else "HistogramBody"
        entries = [item for item in entries if branch in item["loc"]] or entries
    for item in entries:
        location = item["loc"]
        param = next(
            (part for part in reversed(location) if isinstance(part, str) and part in _PARAMS), None
        )
        if param is None:
            continue
        groups = body.get("combinations") if isinstance(body, dict) else None
        index = next((part for part in location if type(part) is int), None)
        group = (
            groups[index]
            if isinstance(groups, list) and index is not None and 0 <= index < len(groups)
            else None
        )
        ident = group.get("id") if isinstance(group, dict) else None
        return _invalid_request(param, ident if isinstance(ident, str) and ident else None)
    return _invalid_request()


def _internal_error() -> JSONResponse:
    return _error("internal_error", "The research request could not be completed.")


class AnnualizedBasisDistributionRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()

        async def validated(request: Request) -> Response:
            if request.query_params:
                return _error("invalid_request", "This operation accepts no query parameters.")
            if request.method == "GET":
                if await request.body():
                    return _invalid_request()
            else:
                media_type = (
                    request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
                )
                if media_type != "application/json":
                    return _invalid_request()
            try:
                return await handler(request)
            except RequestValidationError as error:
                return _validation_error(error)
            except HTTPException as error:
                if error.status_code != 400:
                    raise
                return _invalid_request()
            except (OverflowError, RecursionError):
                return _invalid_request()

        return validated


router = APIRouter(route_class=AnnualizedBasisDistributionRoute)
_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    status: {"model": AnnualizedBasisDistributionErrorResponse}
    for status in (400, 409, 422, 503, 500)
}


@router.get(
    PATH + "/metadata",
    operation_id="get_annualized_basis_distribution_metadata",
    response_model=AnnualizedBasisDistributionMetadata,
    responses={status: _ERROR_RESPONSES[status] for status in (400, 500)},
)
def get_annualized_basis_distribution_metadata() -> Response:
    try:
        return Response(
            _METADATA.dump_json(get_metadata()), media_type="application/json", headers=_NO_STORE
        )
    except Exception:
        return _internal_error()


@router.post(
    PATH,
    operation_id="execute_annualized_basis_distribution",
    response_model=WireResult,
    responses=_ERROR_RESPONSES,
)
def execute_annualized_basis_distribution(body: HistogramBody | KDEBody) -> Response:
    if not _SLOT.acquire(blocking=False):
        return _error("execution_busy", "A research execution is already in progress.")
    try:
        chart_parameter = (
            {"bin_width_pp": body.bin_width_pp}
            if isinstance(body, HistogramBody)
            else {"bandwidth_pp": body.bandwidth_pp}
        )
        request = AnnualizedBasisDistributionRequest(
            combinations=tuple(
                Combination(
                    item.id,
                    item.name,
                    item.start_date,
                    item.end_date,
                    item.min_dte,
                    item.max_dte,
                )
                for item in body.combinations
            ),
            product=body.product,
            price_type=body.price_type,
            chart_mode=body.chart_mode,
            lower_tail_exclusion_pct=body.lower_tail_exclusion_pct,
            upper_tail_exclusion_pct=body.upper_tail_exclusion_pct,
            **chart_parameter,
        )
        result = execute(request)
        started = perf_counter()
        content = _RESULT.dump_json(result)
        logger.info("Result serialization took %.6f s", perf_counter() - started)
        return Response(content, media_type="application/json", headers=_NO_STORE)
    except AnnualizedBasisDistributionError as error:
        return _error(
            error.kind,
            error.detail,
            error.param if error.param in _PARAMS else None,
            error.coverage,
            combination_id=error.combination_id,
            stage=error.stage,
        )
    except Exception:
        return _internal_error()
    finally:
        _SLOT.release()
