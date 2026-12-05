"""Bounded HTTP projection of complete Option Trade Return results."""

from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

from market_research_v2.studies.equity_index_options.trade_return import (
    LIMITS,
    Comparison,
    DailyCoverage,
    ExecutionTimings,
    GroupAccounting,
    GroupAnalysis,
    GroupDiagnostic,
    GroupResult,
    GroupStatus,
    GroupTrade,
    MoneynessBin,
    MoneynessGrouping,
    PairedAnalysis,
    ResearchGroup,
    ResearchResult,
    SourceCoverage,
    TradeReturnFailure,
)

from .group_body import ResearchGroupBody


@dataclass(frozen=True, slots=True)
class TraceSelection:
    group_id: str
    kind: Literal["trades", "diagnostics"]
    offset: int
    limit: int


@dataclass(frozen=True, slots=True)
class DetailPage[T]:
    items: tuple[T, ...]
    total: int
    delivered: int
    offset: int
    limit: int
    truncated: bool


@dataclass(frozen=True, slots=True)
class DiagnosticCount:
    stage: str
    reason: str
    count: int


@dataclass(frozen=True, slots=True)
class OptionTradeGroupResponse:
    group_id: str
    name: str | None
    effective_group: ResearchGroupBody | None
    status: GroupStatus
    accounting: GroupAccounting | None
    analysis: GroupAnalysis | None
    coverage: tuple[DailyCoverage, ...]
    proven_entry_dates: tuple[date, ...]
    empty_entry_dates: tuple[date, ...]
    unknown_entry_dates: tuple[date, ...]
    diagnostic_counts: tuple[DiagnosticCount, ...]
    trades: DetailPage[GroupTrade]
    diagnostics: DetailPage[GroupDiagnostic]
    failure: TradeReturnFailure | None
    moneyness_bins: tuple[MoneynessBin, ...]


@dataclass(frozen=True, slots=True)
class ResearchScopeResponse:
    product_code: str
    entry_start_date: date
    entry_end_date: date
    observation_end_date: date
    comparison: Comparison | None
    trace: TraceSelection | None
    grouping: MoneynessGrouping | None


@dataclass(frozen=True, slots=True)
class OptionTradeReturnResponse:
    case_id: Literal["equity_index_options.trade_return"]
    execution_id: str
    execution_started_at: datetime
    shanghai_execution_date: date
    request: ResearchScopeResponse
    assumptions: tuple[str, ...]
    exports: tuple[SourceCoverage, ...]
    timings: ExecutionTimings
    groups: tuple[OptionTradeGroupResponse, ...]
    comparison: PairedAnalysis | None


def _page[T](items: tuple[T, ...], trace: TraceSelection | None) -> DetailPage[T]:
    offset, limit = (trace.offset, trace.limit) if trace else (0, LIMITS.default_detail_limit)
    page = items[offset : offset + limit]
    return DetailPage(page, len(items), len(page), offset, limit, len(page) < len(items))


def _group(result: GroupResult, trace: TraceSelection | None) -> OptionTradeGroupResponse:
    group = result.group
    selected = trace if trace and trace.group_id == group.group_id else None
    effective = (
        ResearchGroupBody.from_group(group)
        if isinstance(group, ResearchGroup) and result.accounting is not None
        else None
    )
    trades = tuple(
        sorted(
            result.trades,
            key=lambda t: (
                t.entry.coordinate.entry_date,
                t.entry.coordinate.contract_code,
            ),
        )
    )
    diagnostics = tuple(
        sorted(
            result.diagnostics,
            key=lambda d: (
                d.date,
                d.contract_code or "",
                d.stage,
                d.reason,
            ),
        )
    )
    counts = Counter((item.stage, item.reason) for item in diagnostics)
    return OptionTradeGroupResponse(
        group.group_id,
        group.name,
        effective,
        result.status,
        result.accounting,
        result.analysis,
        result.coverage,
        result.proven_entry_dates,
        result.empty_entry_dates,
        result.unknown_entry_dates,
        tuple(
            DiagnosticCount(stage, reason, count)
            for (stage, reason), count in sorted(counts.items())
        ),
        _page(trades, selected if selected and selected.kind == "trades" else None),
        _page(diagnostics, selected if selected and selected.kind == "diagnostics" else None),
        result.failure,
        result.moneyness_bins,
    )


def project(
    result: ResearchResult,
    trace: TraceSelection | None,
    execution_id: str,
    started_at: datetime,
) -> OptionTradeReturnResponse:
    request = result.request
    return OptionTradeReturnResponse(
        result.case_id,
        execution_id,
        started_at,
        result.shanghai_execution_date,
        ResearchScopeResponse(
            request.product_code,
            request.entry_start_date,
            request.entry_end_date,
            request.observation_end_date,
            request.comparison,
            trace,
            request.grouping,
        ),
        result.assumptions,
        result.exports,
        result.timings,
        tuple(_group(group, trace) for group in result.groups),
        result.comparison,
    )
