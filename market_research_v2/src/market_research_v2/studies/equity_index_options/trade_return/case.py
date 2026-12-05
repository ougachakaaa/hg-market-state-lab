"""Application boundary for single and swept option trade returns."""

from collections import Counter
from datetime import date, datetime
from logging import getLogger
from re import fullmatch
from time import perf_counter
from zoneinfo import ZoneInfo

from data_lake.datasets.tushare_equity_index_options import OptionsDailyRow
from market_research_v2.execution import MAX_COMBINATIONS, Axis, PlanError, expand_axes
from market_statistics import StatisticalFailure

from .analysis import summarize
from .computation import SLOTS, evaluate_expiry, observe_entry, prepare_day, trade_outcome
from .data import PRODUCTS, CalendarFacts, MarketFacts
from .models import (
    CASE_ID,
    MAX_TRACE_REFERENCES,
    Accounting,
    Candidate,
    CombinationResult,
    EntryObservation,
    FailureKind,
    TradeOutcome,
    TradeReturnError,
    TradeReturnFailure,
    TradeReturnMetadata,
    TradeReturnPlan,
    TradeReturnRequest,
    TradeReturnResult,
)

logger = getLogger(__name__)
_SHANGHAI = ZoneInfo("Asia/Shanghai")
_DIRECTIONS = ("CALL", "PUT")
DEFAULT_AXES = (
    Axis("call_put", _DIRECTIONS),
    Axis("expiry_slot", SLOTS[:3]),
    Axis("strike_rank", ("ATM", *(f"OTM {rank}" for rank in range(1, 6)))),
)


def _today() -> date:
    return datetime.now(_SHANGHAI).date()


def get_metadata() -> TradeReturnMetadata:
    return TradeReturnMetadata(
        CASE_ID,
        tuple(PRODUCTS.values()),
        _DIRECTIONS,
        SLOTS,
        ("ATM", "OTM", "ITM"),
        ("UNCONDITIONAL",),
        ("AT_EXPIRY",),
        DEFAULT_AXES,
        MAX_COMBINATIONS,
        MAX_TRACE_REFERENCES,
        _today(),
    )


def _validate(request: TradeReturnRequest, today: date) -> TradeReturnFailure | None:
    if type(request.product_code) is not str or request.product_code not in PRODUCTS:
        return TradeReturnFailure("invalid_request", "Select a supported product.", "product_code")
    for param in ("entry_start_date", "entry_end_date", "observation_end_date"):
        if type(getattr(request, param)) is not date:
            return TradeReturnFailure("invalid_request", "Enter a calendar date.", param)
    if request.entry_end_date < request.entry_start_date:
        return TradeReturnFailure(
            "invalid_request", "Entry end must be on or after entry start.", "entry_end_date"
        )
    if not request.entry_end_date <= request.observation_end_date <= today:
        return TradeReturnFailure(
            "invalid_request",
            "Observation end must be between entry end and today.",
            "observation_end_date",
        )
    for param, allowed in (
        ("call_put", _DIRECTIONS),
        ("expiry_slot", SLOTS),
        ("entry_rule", ("UNCONDITIONAL",)),
        ("exit_rule", ("AT_EXPIRY",)),
    ):
        if type(value := getattr(request, param)) is not str or value not in allowed:
            return TradeReturnFailure("invalid_request", "Select a supported value.", param)
    rank = request.strike_rank
    if type(rank) is not str or fullmatch(r"ATM|(?:OTM|ITM) [1-9][0-9]*", rank) is None:
        return TradeReturnFailure(
            "invalid_request", "Use ATM, OTM N or ITM N with a positive rank.", "strike_rank"
        )
    return None


def execute(request: TradeReturnRequest) -> TradeReturnResult:
    if not isinstance(request, TradeReturnRequest):
        raise TradeReturnError(
            TradeReturnFailure("invalid_request", "Provide a single combination request.")
        )
    today = _today()
    if failure := _validate(request, today):
        raise TradeReturnError(failure)
    return _execute(request, (request,), today)


def execute_sweep(plan: TradeReturnPlan) -> TradeReturnResult:
    if not isinstance(plan, TradeReturnPlan):
        raise TradeReturnError(
            TradeReturnFailure("invalid_request", "Provide a Trade Return sweep plan.")
        )
    try:
        combinations = expand_axes(plan.axes, DEFAULT_AXES)
    except PlanError as error:
        raise TradeReturnError(TradeReturnFailure(error.kind, str(error), error.param)) from error
    requests = tuple(
        TradeReturnRequest(
            product_code=plan.product_code,
            entry_start_date=plan.entry_start_date,
            entry_end_date=plan.entry_end_date,
            observation_end_date=plan.observation_end_date,
            entry_rule=plan.entry_rule,
            exit_rule=plan.exit_rule,
            call_put=combination["call_put"],
            expiry_slot=combination["expiry_slot"],
            strike_rank=combination["strike_rank"],
        )
        for combination in combinations
    )
    return _execute(plan, requests, _today())


def _account(candidates: list[Candidate]) -> Accounting:
    counts = Counter(candidate.status for candidate in candidates)
    completed = [
        candidate.entry_date for candidate in candidates if candidate.status == "completed"
    ]
    return Accounting(
        len(candidates),
        counts["completed"],
        counts["rank_unavailable"],
        counts["entry_ineligible"],
        counts["not_expired"],
        counts["missing_data"],
        counts["pre_listing"],
        counts["calculation_failed"],
        completed[0] if completed else None,
        completed[-1] if completed else None,
    )


def _finish(
    identity: int,
    request: TradeReturnRequest,
    entries: tuple[EntryObservation | Candidate, ...],
    market: MarketFacts,
    calendar: CalendarFacts,
    settlements: dict[tuple[date, str], OptionsDailyRow],
    samples: list[TradeOutcome],
    sample_ids: dict[TradeOutcome, int],
) -> CombinationResult:
    outcomes = []
    candidates = []
    failure = None
    started = perf_counter()
    for entry in entries:
        if isinstance(entry, Candidate):
            candidates.append(entry)
            continue
        exit = evaluate_expiry(entry, request.observation_end_date, market, calendar, settlements)
        if isinstance(exit, Candidate):
            candidates.append(exit)
            continue
        try:
            outcome = trade_outcome(entry, exit)
        except ArithmeticError:
            failure = TradeReturnFailure(
                "calculation_failed", "A trade return could not be represented.", stage="returns"
            )
            candidates.append(
                Candidate(
                    entry.entry_date,
                    "calculation_failed",
                    "return_out_of_range",
                    entry.contract_code,
                    entry=entry,
                )
            )
            continue
        outcomes.append(outcome)
        sample_id = sample_ids.get(outcome)
        if sample_id is None:
            sample_id = len(samples)
            sample_ids[outcome] = sample_id
            samples.append(outcome)
        candidates.append(
            Candidate(
                entry.entry_date,
                "completed",
                contract_code=entry.contract_code,
                sample_index=sample_id,
            )
        )
    logger.debug("exit evaluation %.6fs", perf_counter() - started)

    started = perf_counter()
    accounting = _account(candidates)
    if accounting.missing_data and failure is None:
        upstream = any(
            (reason := candidate.reason) is not None and reason.endswith("_upstream_unavailable")
            for candidate in candidates
            if candidate.status == "missing_data"
        )
        kind: FailureKind = "upstream_unavailable" if upstream else "coverage_insufficient"
        failure = TradeReturnFailure(
            kind, "Required option research facts could not be proved.", stage="market_facts"
        )

    statistics = None
    if outcomes and failure is None:
        try:
            statistics = summarize(outcomes)
        except StatisticalFailure:
            failure = TradeReturnFailure(
                "calculation_failed",
                "Trade statistics could not be calculated.",
                stage="statistics",
            )
    logger.debug("statistics %.6fs", perf_counter() - started)

    return CombinationResult(
        identity,
        request,
        request,
        "failed" if failure else "success" if statistics else "empty",
        failure,
        accounting,
        tuple(candidates),
        statistics,
        "same_combination_statistics" if statistics else None,
    )


def _execute(
    request: TradeReturnRequest | TradeReturnPlan,
    requests: tuple[TradeReturnRequest, ...],
    today: date,
) -> TradeReturnResult:
    results: dict[int, CombinationResult] = {}
    valid = {}
    for identity, parameters in enumerate(requests):
        if failure := _validate(parameters, today):
            results[identity] = CombinationResult(identity, parameters, None, "failed", failure)
        else:
            valid[identity] = parameters

    if not valid:
        return TradeReturnResult(CASE_ID, request, today, tuple(results.values()), (), ())

    market = MarketFacts(PRODUCTS[request.product_code])
    try:
        calendar = market.calendar(
            request.entry_start_date,
            request.entry_end_date,
            request.observation_end_date,
        )
    except TradeReturnError as error:
        if isinstance(request, TradeReturnRequest):
            raise
        for identity, parameters in valid.items():
            results[identity] = CombinationResult(
                identity, parameters, parameters, "failed", error.failure
            )
        return TradeReturnResult(
            CASE_ID,
            request,
            today,
            tuple(results[i] for i in range(len(requests))),
            (),
            error.coverage,
        )

    opened = tuple(
        day
        for day in calendar.open_days
        if request.entry_start_date <= day <= request.entry_end_date
    )
    if len(opened) * len(valid) > MAX_TRACE_REFERENCES:
        raise TradeReturnError(
            TradeReturnFailure(
                "resource_limit_exceeded", "Reduce the entry window or the number of combinations."
            ),
            tuple(market.sources),
        )

    market.prepare_entry(request.entry_start_date, request.entry_end_date, opened)
    started = perf_counter()
    entry_days = tuple(prepare_day(day, market, calendar) for day in opened)
    logger.debug("index entry_ladders %.6fs", perf_counter() - started)

    started = perf_counter()
    entries = {
        identity: tuple(observe_entry(parameters, day) for day in entry_days)
        for identity, parameters in valid.items()
    }
    logger.debug("contract selection %.6fs", perf_counter() - started)

    required = {
        (entry.delist_date, entry.contract_code)
        for observations in entries.values()
        for entry in observations
        if isinstance(entry, EntryObservation)
        and market.product.settlement_readiness == "verified"
        and entry.delist_date <= request.observation_end_date
        and calendar.days.get(entry.delist_date)
    }
    dates = {day for day, _ in required}
    market.prepare_exit(dates, calendar.open_days)
    started = perf_counter()
    settlements = {
        (day, row.contract_code): row
        for day in dates
        for row in market.chains.get(day, ())
        if (day, row.contract_code) in required
    }
    logger.debug("index expiry_settlements %.6fs", perf_counter() - started)

    samples: list[TradeOutcome] = []
    sample_ids: dict[TradeOutcome, int] = {}
    for identity, parameters in valid.items():
        results[identity] = _finish(
            identity,
            parameters,
            entries[identity],
            market,
            calendar,
            settlements,
            samples,
            sample_ids,
        )

    started = perf_counter()
    result = TradeReturnResult(
        CASE_ID,
        request,
        today,
        tuple(results[i] for i in range(len(requests))),
        tuple(samples),
        tuple(market.sources),
    )
    logger.debug("sweep aggregation %.6fs", perf_counter() - started)
    return result
