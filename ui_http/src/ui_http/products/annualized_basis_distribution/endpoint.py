"""HTTP delivery for the synchronous Annualized Basis Distribution Case."""

from collections.abc import Callable, Coroutine
from datetime import date
from re import fullmatch
from threading import Lock
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, FiniteFloat
from starlette.exceptions import HTTPException

from market_research_v2.studies.futures_basis.annualized_basis_distribution import (
    AnnualizedBasisDistributionError,
    AnnualizedBasisDistributionRequest,
    AnnualizedBasisDistributionResult,
    Combination,
    Coverage,
    PriceType,
    Product,
    execute,
)

PATH = "/research/v2/futures-basis/annualized-basis-distribution"
_SLOT = Lock()
_NO_STORE = {"Cache-Control": "no-store"}
_PARAMS = frozenset({
    "product", "price_type", "bin_width_pp", "combinations", "id", "name",
    "start_date", "end_date", "min_dte", "max_dte",
})

type AnnualizedBasisDistributionErrorKind = Literal[
    "invalid_request", "invalid_bin_width", "coverage_insufficient", "upstream_unavailable",
    "execution_busy", "internal_error",
]
_STATUS: dict[AnnualizedBasisDistributionErrorKind, int] = {
    "invalid_request": 400,
    "invalid_bin_width": 400,
    "coverage_insufficient": 409,
    "execution_busy": 409,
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


class AnnualizedBasisDistributionBody(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    product: Product = "IM"
    price_type: PriceType = "close"
    bin_width_pp: Annotated[FiniteFloat, Field(json_schema_extra={"exclusiveMinimum": 0})] = 1.0
    combinations: Annotated[list[CombinationBody], Field(min_length=1)]


class AnnualizedBasisDistributionErrorBody(BaseModel):
    kind: AnnualizedBasisDistributionErrorKind
    detail: str
    param: str | None
    coverage: Coverage | None


class AnnualizedBasisDistributionErrorResponse(BaseModel):
    error: AnnualizedBasisDistributionErrorBody


def _error(
    kind: AnnualizedBasisDistributionErrorKind, detail: str,
    param: str | None = None, coverage: Coverage | None = None,
) -> JSONResponse:
    body = AnnualizedBasisDistributionErrorResponse(error=AnnualizedBasisDistributionErrorBody(
        kind=kind, detail=detail, param=param, coverage=coverage,
    ))
    return JSONResponse(
        body.model_dump(mode="json"), status_code=_STATUS[kind], headers=_NO_STORE,
    )


def _invalid_request(param: str | None = None) -> JSONResponse:
    return _error("invalid_request", "Body must match the research request schema.", param)


def _internal_error() -> JSONResponse:
    return _error("internal_error", "The research request could not be completed.")


class AnnualizedBasisDistributionRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()

        async def validated(request: Request) -> Response:
            if request.query_params:
                return _error("invalid_request", "This operation accepts no query parameters.")
            media_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
            if media_type != "application/json":
                return _invalid_request()
            try:
                return await handler(request)
            except RequestValidationError as error:
                param = next(
                    (part for item in error.errors() for part in reversed(item["loc"])
                     if isinstance(part, str) and part in _PARAMS), None,
                )
                return _invalid_request(param)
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
    for status in (400, 409, 503, 500)
}


@router.post(
    PATH,
    operation_id="execute_annualized_basis_distribution",
    response_model=AnnualizedBasisDistributionResult,
    responses=_ERROR_RESPONSES,
)
def execute_annualized_basis_distribution(body: AnnualizedBasisDistributionBody) -> JSONResponse:
    if not _SLOT.acquire(blocking=False):
        return _error("execution_busy", "A research execution is already in progress.")
    try:
        request = AnnualizedBasisDistributionRequest(
            tuple(Combination(
                item.id, item.name, item.start_date, item.end_date, item.min_dte, item.max_dte,
            ) for item in body.combinations),
            body.product, body.price_type, body.bin_width_pp,
        )
        result = execute(request)
        return JSONResponse(jsonable_encoder(result), headers=_NO_STORE)
    except AnnualizedBasisDistributionError as error:
        return _error(
            error.kind, error.detail, error.param if error.param in _PARAMS else None,
            error.coverage if error.kind == "coverage_insufficient" else None,
        )
    except Exception:
        return _internal_error()
    finally:
        _SLOT.release()
