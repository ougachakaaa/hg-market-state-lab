"""Synchronous single-group Basis Conditional Forward Return & Attribution."""

from collections import Counter
from dataclasses import replace
from datetime import date
from math import isfinite
from typing import TypeGuard, cast

from data_lake.datasets.tushare_equity_index_futures import FuturesDailyRow
from data_lake.datasets.tushare_index_daily import IndexDailyRow

from . import data
from .distribution import project_distribution, validate_chart
from .models import (
    ANNUALIZATION_DAYS,
    MAX_HORIZON,
    MAX_SAMPLES,
    BasisCondition,
    CalendarStatus,
    DteBounds,
    EntryExclusion,
    ExcessReason,
    ForwardReturnError,
    ForwardReturnMetadata,
    ForwardReturnRequest,
    ForwardReturnResult,
    Group,
    Returns,
    SampleTrace,
)
from .summaries import SERIES_UNITS, check_attribution, summarize

ENTRY_EXCLUSIONS: tuple[EntryExclusion, ...] = (
    "outside_lifecycle",
    "nonpositive_dte",
    "invalid_futures_price",
    "index_unavailable",
    "invalid_index_price",
)


def get_metadata() -> ForwardReturnMetadata:
    execution = data.today()
    try:
        upper = data.MarketData().upper_bound(execution, ensure=False)
    except ForwardReturnError as error:
        status: CalendarStatus = (
            "coverage_insufficient"
            if error.kind == "coverage_insufficient"
            else "upstream_unavailable"
        )
        return ForwardReturnMetadata(dict(data.LISTING), "IM", execution, None, status)
    return ForwardReturnMetadata(dict(data.LISTING), "IM", execution, upper, "available")


def _invalid(param: str, detail: str) -> ForwardReturnError:
    return ForwardReturnError("invalid_request", detail, param=param)


def _finite(value: object) -> TypeGuard[float | int]:
    try:
        return type(value) in (int, float) and isfinite(cast("float | int", value))
    except OverflowError:
        return False


def _positive(value: object) -> TypeGuard[float | int]:
    return _finite(value) and value > 0


def _validate(request: ForwardReturnRequest, execution: date) -> BasisCondition:
    if not isinstance(request, ForwardReturnRequest):
        raise _invalid("request", "A single research parameter set is required.")
    if type(request.product) is not str or request.product not in data.LISTING:
        raise _invalid("product", "Select IF, IH, IC or IM.")
    listing = data.LISTING[request.product]
    for name, value in (("start_date", request.start_date), ("end_date", request.end_date)):
        if value is not None and (type(value) is not date or not listing <= value <= execution):
            raise _invalid(name, "Use a date between product listing and the execution date.")
    if request.start_date and request.end_date and request.start_date > request.end_date:
        raise _invalid("start_date", "Start date must be on or before end date.")
    for name, bound in (("min_dte", request.min_dte), ("max_dte", request.max_dte)):
        if bound is not None and (type(bound) is not int or bound < 0):
            raise _invalid(name, "DTE bounds must be nonnegative integers.")
    if (
        request.min_dte is not None
        and request.max_dte is not None
        and request.min_dte > request.max_dte
    ):
        raise _invalid("min_dte", "Minimum DTE must be on or below maximum DTE.")
    horizon = request.forward_horizon
    if type(horizon) is not int or not 1 <= horizon <= MAX_HORIZON:
        raise _invalid("forward_horizon", f"Use a whole number from 1 through {MAX_HORIZON}.")
    lower, upper = request.basis_lower_pp, request.basis_upper_pp
    if not _finite(lower):
        raise _invalid("basis_lower_pp", "Use a finite annualized basis percentage.")
    if not _finite(upper) or lower > upper:
        raise _invalid(
            "basis_upper_pp",
            "Use a finite basis percentage at or above the lower bound.",
        )
    return BasisCondition(lower, upper, lower / 100, upper / 100)


def _entry_exclusion(row: FuturesDailyRow, dte: int) -> EntryExclusion | None:
    if not row.list_date <= row.trade_date <= row.delist_date:
        return "outside_lifecycle"
    if dte <= 0:
        return "nonpositive_dte"
    if not _positive(row.close):
        return "invalid_futures_price"
    return None


def _select_entries(
    candidates: list[FuturesDailyRow],
    indexes: dict[date, IndexDailyRow],
    request: ForwardReturnRequest,
    basis_condition: BasisCondition,
) -> tuple[list[SampleTrace], dict[EntryExclusion, int], int]:
    exclusions: Counter[EntryExclusion] = Counter()
    accepted = []
    dte_excluded = 0
    for row in candidates:
        dte = (row.delist_date - row.trade_date).days
        reason = _entry_exclusion(row, dte)
        if reason is not None:
            exclusions[reason] += 1
            continue
        index = indexes.get(row.trade_date)
        if index is None:
            exclusions["index_unavailable"] += 1
            continue
        futures_close, index_close = row.close, index.close
        assert futures_close is not None
        if not _positive(index_close):
            exclusions["invalid_index_price"] += 1
            continue
        basis = futures_close - index_close
        rate = basis / index_close
        annualized = rate * ANNUALIZATION_DAYS / dte
        if not all(map(isfinite, (basis, rate, annualized))):
            raise ForwardReturnError("calculation_failed", "Entry basis derivation is nonfinite.")
        if (request.min_dte is not None and dte < request.min_dte) or (
            request.max_dte is not None and dte > request.max_dte
        ):
            dte_excluded += 1
            continue
        accepted.append(
            SampleTrace(
                row.contract_code,
                row.underlying_index_code,
                row.trade_date,
                row.delist_date,
                dte,
                futures_close,
                index_close,
                basis,
                rate,
                annualized,
                basis_condition.lower_ratio <= annualized <= basis_condition.upper_ratio,
                "horizon_not_observable",
            )
        )
        if len(accepted) > MAX_SAMPLES:
            raise ForwardReturnError(
                "resource_limit_exceeded",
                f"More than {MAX_SAMPLES:,} qualified entry samples. "
                "Narrow the entry dates or DTE range.",
            )
    return accepted, {reason: exclusions[reason] for reason in ENTRY_EXCLUSIONS}, dte_excluded


def _forward(
    entry: SampleTrace,
    terminal: date | None,
    market: data.MarketData,
    futures: dict[tuple[str, date], FuturesDailyRow],
    indexes: dict[date, IndexDailyRow],
) -> SampleTrace:
    if terminal is None:
        return entry
    if terminal > entry.delist_date:
        return replace(
            entry, terminal_trade_date=terminal, forward_status="terminal_beyond_lifecycle"
        )
    end = futures.get((entry.contract_code, terminal))
    if end is None:
        raise market.unavailable("futures")
    index = indexes.get(terminal)
    if not _positive(end.close) or (index is not None and not _positive(index.close)):
        return replace(entry, terminal_trade_date=terminal, forward_status="invalid_terminal_price")
    if index is None:
        return replace(
            entry, terminal_trade_date=terminal, forward_status="terminal_index_unavailable"
        )

    f0, s0 = entry.futures_close, entry.index_close
    f1, s1 = end.close, index.close
    assert s1 is not None
    basis1 = f1 - s1
    returns = Returns((f1 - f0) / f0, (basis1 - entry.basis) / f0, (s1 - s0) / f0, (s1 - s0) / s0)
    check_attribution(returns)
    return replace(
        entry,
        terminal_trade_date=terminal,
        forward_status="retained",
        terminal_futures_close=f1,
        terminal_index_close=s1,
        terminal_basis=basis1,
        returns=returns,
    )


def _excess(conditional: Group, benchmark: Group) -> tuple[Returns | None, ExcessReason | None]:
    if conditional.status != "ok":
        return None, (
            "conditional_empty"
            if conditional.status == "empty"
            else "conditional_statistics_failed"
        )
    if benchmark.status != "ok":
        return None, (
            "benchmark_empty" if benchmark.status == "empty" else "benchmark_statistics_failed"
        )
    assert conditional.statistics is not None and benchmark.statistics is not None
    excess = Returns(
        **{
            series: getattr(conditional.statistics, series).mean
            - getattr(benchmark.statistics, series).mean
            for series in SERIES_UNITS
        }
    )
    check_attribution(excess)
    return excess, None


def execute(request: ForwardReturnRequest) -> ForwardReturnResult:
    execution = data.today()
    condition = _validate(request, execution)
    chart = validate_chart(request.chart)
    market = data.MarketData()
    dates = market.dates(
        request.start_date or data.LISTING[request.product],
        request.end_date,
        execution,
        request.forward_horizon,
    )
    futures: dict[tuple[str, date], FuturesDailyRow] = {}
    indexes = {}
    candidates = []
    if dates.observation is not None:
        futures, underlying = market.futures(request.product, dates, dates.observation)
        candidates = sorted(
            (row for row in futures.values() if row.trade_date <= dates.entry.end_date),
            key=lambda row: (row.trade_date, row.contract_code),
        )
        if any(
            _entry_exclusion(row, (row.delist_date - row.trade_date).days) is None
            for row in candidates
        ):
            assert underlying is not None
            indexes = market.index(underlying, dates.observation)

    entries, exclusions, dte_excluded = _select_entries(candidates, indexes, request, condition)
    trace = [
        _forward(entry, dates.terminals.get(entry.entry_trade_date), market, futures, indexes)
        for entry in entries
    ]
    conditional_rows = [row for row in trace if row.conditional_member]
    open_count = len(dates.entry_days)
    conditional = summarize(conditional_rows, open_count, len(trace) - len(conditional_rows))
    benchmark = summarize(trace, open_count, None)
    admissible_count = len(candidates) - sum(exclusions.values())
    if admissible_count != dte_excluded + len(trace):
        raise ForwardReturnError("calculation_failed", "Candidate counts could not be reconciled.")
    excess, reason = _excess(conditional, benchmark)
    return ForwardReturnResult(
        request.product,
        execution,
        dates.entry,
        dates.upper_bound,
        dates.observation,
        request.forward_horizon,
        condition,
        DteBounds(request.min_dte, request.max_dte),
        market.coverage,
        len(candidates),
        exclusions,
        admissible_count,
        dte_excluded,
        len(trace),
        open_count,
        conditional,
        benchmark,
        excess,
        reason,
        tuple(trace),
        dict(SERIES_UNITS),
        {series: f"{unit}_squared" for series, unit in SERIES_UNITS.items()},
        distribution=project_distribution(trace, chart) if chart is not None else None,
    )
