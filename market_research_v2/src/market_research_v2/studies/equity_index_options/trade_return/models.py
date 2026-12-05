"""Shared Option Trade Return financial and provenance values."""

from dataclasses import dataclass
from datetime import date
from typing import Literal

type FailureKind = Literal[
    "invalid_request",
    "resource_limit_exceeded",
    "coverage_insufficient",
    "upstream_unavailable",
    "calculation_failed",
]

CASE_ID: Literal["equity_index_options.trade_return"] = "equity_index_options.trade_return"


@dataclass(frozen=True, slots=True)
class ProductMetadata:
    product_code: str
    underlying_index_code: str
    listing_date: date
    settlement_readiness: Literal["verified", "DATA_READINESS_NOT_VERIFIED"]


@dataclass(frozen=True, slots=True)
class SourceCoverage:
    dataset: str
    view: str
    export_schema_version: int
    scope: tuple[str, ...]
    start_date: date
    end_date: date
    requested_units: int | None = None
    successful_units: int | None = None
    missing_units: int | None = None
    pending_units: int | None = None
    failed_units: int | None = None
    complete: bool | None = None


@dataclass(frozen=True, slots=True)
class TradeReturnFailure:
    kind: FailureKind
    detail: str
    param: str | None = None
    stage: str | None = None


class TradeReturnError(ValueError):
    def __init__(
        self, failure: TradeReturnFailure, coverage: tuple[SourceCoverage, ...] = ()
    ) -> None:
        super().__init__(failure.detail)
        self.failure = failure
        self.coverage = coverage


@dataclass(frozen=True, slots=True)
class ReturnMetrics:
    pnl_points: float
    pnl_amount: float
    premium_return: float
    notional_return: float
    premium_cost_rate: float
    exit_value_rate: float
