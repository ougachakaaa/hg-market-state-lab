"""Protected HTTP transport for Option Trade Return."""

from collections.abc import Callable, Coroutine
from datetime import UTC, date, datetime
from json import loads
from logging import getLogger
from re import fullmatch
from threading import Lock
from time import perf_counter
from typing import Annotated, Any, Literal
from uuid import uuid4

from fastapi import APIRouter, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from pydantic import BaseModel, BeforeValidator, Field, SkipValidation, TypeAdapter, ValidationError
from starlette.exceptions import HTTPException

from market_research_v2.studies.equity_index_options.trade_return import (
    LIMITS,
    Comparison,
    MoneynessGrouping,
    RejectedGroup,
    ResearchGroup,
    ResearchMetadata,
    ResearchRequest,
    ResearchResult,
    SourceCoverage,
    TradeReturnError,
    TradeReturnFailure,
    execute_groups,
    get_metadata,
)

from .group_body import ResearchGroupBody, StrictBody
from .projection import OptionTradeReturnResponse, TraceSelection, project

PATH = "/research/v2/equity-index-options/trade-return"
_NO_STORE = {"Cache-Control": "no-store"}
_SLOT = Lock()
logger = getLogger(__name__)
_RESULT = TypeAdapter(OptionTradeReturnResponse)


def _parse_date(value: object) -> date:
    if not isinstance(value, str) or not fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("Expected YYYY-MM-DD")
    return date.fromisoformat(value)


type WireDate = Annotated[date, BeforeValidator(_parse_date)]


class ComparisonBody(StrictBody):
    left_group_id: str
    right_group_id: str


class TraceBody(StrictBody):
    group_id: str
    kind: Literal["trades", "diagnostics"] = "trades"
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=LIMITS.default_detail_limit, ge=1, le=LIMITS.max_detail_limit)


class GroupingBody(StrictBody):
    dimension: Literal["entry_moneyness"]
    bin_width: float = Field(default=MoneynessGrouping().bin_width, gt=0)


class OptionTradeReturnBody(StrictBody):
    product_code: str
    entry_start_date: WireDate
    entry_end_date: WireDate
    observation_end_date: WireDate
    # Publish typed groups and decode each independently after envelope validation.
    groups: list[SkipValidation[ResearchGroupBody]]
    comparison: ComparisonBody | None = None
    trace: TraceBody | None = None
    grouping: GroupingBody | None = None


def _groups(rows: list[Any]) -> tuple[ResearchGroup | RejectedGroup, ...]:
    groups: list[ResearchGroup | RejectedGroup] = []
    for row in rows:
        if (
            not isinstance(row, dict)
            or type(identity := row.get("group_id")) is not str
            or not identity.strip()
        ):
            raise TradeReturnError(
                TradeReturnFailure(
                    "invalid_request",
                    "Each group must be an object with a nonempty group ID.",
                    "groups",
                )
            )
        try:
            groups.append(ResearchGroupBody.model_validate(row).to_group())
        except ValidationError as error:
            loc = error.errors()[0]["loc"]
            name = row.get("name")
            groups.append(
                RejectedGroup(
                    identity,
                    name if isinstance(name, str) else None,
                    TradeReturnFailure(
                        "invalid_request",
                        "Invalid group configuration.",
                        ".".join(map(str, loc)) or None,
                        "group_validation",
                    ),
                )
            )
    return tuple(groups)


def _unique_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError("Duplicate JSON field")
        fields[key] = value
    return fields


def _reject_constant(_: str) -> None:
    raise ValueError("Invalid JSON constant")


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
                if request.method == "POST":
                    body = bytearray()
                    async for chunk in request.stream():
                        if len(body) + len(chunk) > LIMITS.max_http_body_bytes:
                            return _error(
                                "resource_limit_exceeded", "Request body exceeds the byte limit."
                            )
                        body.extend(chunk)
                    raw = bytes(body)
                    loads(
                        raw.decode("utf-8"),
                        object_pairs_hook=_unique_fields,
                        parse_constant=_reject_constant,
                    )
                    # Replay the bounded body for FastAPI's typed request validation.
                    request._body = raw
                return await handler(request)
            except RequestValidationError as error:
                location = error.errors()[0]["loc"]
                param = location[1] if len(location) > 1 and isinstance(location[1], str) else None
                return _error("invalid_request", "Enter valid option research parameters.", param)
            except HTTPException as error:
                if error.status_code != 400:
                    raise
                return _error("invalid_request", "Enter valid option research parameters.")
            except (ValueError, OverflowError, RecursionError):
                return _error("invalid_request", "Enter valid option research parameters.")

        return validated


router = APIRouter(route_class=OptionTradeReturnRoute)
_ERRORS: dict[int | str, dict[str, Any]] = {
    status: {"model": OptionTradeReturnErrorResponse} for status in (400, 409, 422, 503, 500)
}


@router.get(
    PATH + "/metadata",
    operation_id="get_option_trade_return_metadata",
    response_model=ResearchMetadata,
    responses={400: _ERRORS[400], 500: _ERRORS[500]},
)
def metadata(response: Response) -> ResearchMetadata | Response:
    response.headers.update(_NO_STORE)
    try:
        return get_metadata()
    except Exception:
        logger.exception("Option trade return metadata failed")
        return _error("internal_error", "Research metadata could not be read.")


def _run(call: Callable[[], ResearchResult], trace: TraceSelection | None) -> Response:
    if not _SLOT.acquire(blocking=False):
        return _error("execution_busy", "An option trade return execution is already in progress.")
    try:
        execution_start = datetime.now(UTC)
        result = call()
        started = perf_counter()
        content = _RESULT.dump_json(
            project(result, trace, str(uuid4()), execution_start), warnings="error"
        )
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
    response_model=OptionTradeReturnResponse,
    responses=_ERRORS,
)
def execute(body: OptionTradeReturnBody) -> Response:
    trace = TraceSelection(**body.trace.model_dump()) if body.trace else None

    def run() -> ResearchResult:
        if len(body.groups) > LIMITS.max_groups:
            raise TradeReturnError(
                TradeReturnFailure(
                    "resource_limit_exceeded",
                    "Too many research groups.",
                    "groups",
                    "resource",
                )
            )
        groups = _groups(body.groups)
        if trace and not any(group.group_id == trace.group_id for group in groups):
            raise TradeReturnError(
                TradeReturnFailure(
                    "invalid_request",
                    "Trace group must be a requested group.",
                    "trace.group_id",
                )
            )
        comparison = Comparison(**body.comparison.model_dump()) if body.comparison else None
        return execute_groups(
            ResearchRequest(
                product_code=body.product_code,
                entry_start_date=body.entry_start_date,
                entry_end_date=body.entry_end_date,
                observation_end_date=body.observation_end_date,
                groups=groups,
                comparison=comparison,
                grouping=MoneynessGrouping(bin_width=body.grouping.bin_width)
                if body.grouping
                else None,
            )
        )

    return _run(run, trace)
