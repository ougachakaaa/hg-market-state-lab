"""Application and computation for peer groups over real instrument days."""

from __future__ import annotations

import datetime as dt
from bisect import bisect_left, bisect_right
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime
from logging import getLogger
from math import isfinite
from time import perf_counter
from zoneinfo import ZoneInfo

from data_lake.datasets.tushare_equity_index_options import OptionsDailyRow

from .analysis import analyze
from .analysis_models import Comparison, MoneynessGrouping
from .capabilities import (
    AT_EXPIRY,
    DTE_THRESHOLD,
    LOOKBACK,
    MAX_DTE,
    PRICES,
    RETURN_BOUNDS,
    TARGET_DTE,
    UNDERLYING_RETURN,
    Signal,
    bounded,
    positive,
)
from .data import PRODUCTS, MarketFacts, third_friday
from .finance import final_settlement, return_metrics, same_instrument, valid_units
from .group_models import (
    DteAtMost,
    DteCrossBelow,
    ExecutionTimings,
    FactReference,
    GroupAccounting,
    GroupDiagnostic,
    GroupEntry,
    GroupResult,
    GroupStatus,
    GroupTrade,
    PriceResult,
    RejectedGroup,
    ResearchGroup,
    ResearchRequest,
    ResearchResult,
    TradeCoordinate,
    UnderlyingReturnRange,
)
from .limits import LIMITS
from .market_panel import CALENDAR, INDEX, OPTIONS, MarketPanel, dates
from .models import FailureKind, TradeReturnError, TradeReturnFailure

logger = getLogger(__name__)


def _invalid(detail: str, param: str) -> TradeReturnFailure:
    return TradeReturnFailure("invalid_request", detail, param)


def _validate_request(request: ResearchRequest, today: date) -> None:
    if not isinstance(request, ResearchRequest):
        raise TradeReturnError(_invalid("Provide a ResearchRequest.", "request"))
    if type(request.product_code) is not str or request.product_code not in PRODUCTS:
        raise TradeReturnError(_invalid("Select a supported product.", "product_code"))
    for param in ("entry_start_date", "entry_end_date", "observation_end_date"):
        if type(getattr(request, param)) is not date:
            raise TradeReturnError(_invalid("Enter a calendar date.", param))
    if (
        not request.entry_start_date
        <= request.entry_end_date
        <= request.observation_end_date
        <= today
    ):
        raise TradeReturnError(_invalid("Invalid research window.", "observation_end_date"))
    groups = request.groups
    if (
        type(groups) is not tuple
        or not groups
        or any(
            not isinstance(group, ResearchGroup | RejectedGroup)
            or type(group.group_id) is not str
            or not group.group_id.strip()
            for group in groups
        )
    ):
        raise TradeReturnError(_invalid("Supply one or more groups with identities.", "groups"))
    if len(groups) > LIMITS.max_groups:
        raise TradeReturnError(_resource("Too many research groups.", "groups"))
    if len({group.group_id for group in groups}) != len(groups):
        raise TradeReturnError(_invalid("Group identities must be unique.", "group_id"))

    grouping = request.grouping
    if grouping is not None and (
        not isinstance(grouping, MoneynessGrouping)
        or grouping.dimension != "entry_moneyness"
        or not _finite_number(grouping.bin_width)
        or grouping.bin_width <= 0
    ):
        raise TradeReturnError(_invalid("Invalid moneyness grouping.", "grouping"))

    comparison = request.comparison
    if comparison is not None:
        ids = {group.group_id for group in groups}
        if (
            not isinstance(comparison, Comparison)
            or type(comparison.left_group_id) is not str
            or type(comparison.right_group_id) is not str
            or comparison.left_group_id == comparison.right_group_id
            or {comparison.left_group_id, comparison.right_group_id} - ids
        ):
            raise TradeReturnError(_invalid("Specify two distinct requested groups.", "comparison"))


def _resource(detail: str, param: str) -> TradeReturnFailure:
    return TradeReturnFailure("resource_limit_exceeded", detail, param, "resource")


def _finite_number(value: object) -> bool:
    if not isinstance(value, int | float) or type(value) not in (int, float):
        return False
    try:
        return isfinite(value)
    except OverflowError:
        return False


def _bounds(value: object, *, integer: bool = False, minimum: float | None = None) -> bool:
    if type(value) is not tuple or len(value) != 2:
        return False
    valid = (
        all(type(limit) is int for limit in value)
        if integer
        else all(_finite_number(limit) for limit in value)
    )
    return valid and value[0] <= value[1] and (minimum is None or value[0] >= minimum)


def _valid_entry_condition(condition: UnderlyingReturnRange | DteCrossBelow) -> bool:
    if type(condition) is DteCrossBelow:
        return type(condition.target_dte) is int and condition.target_dte >= (
            TARGET_DTE.minimum or 1
        )
    return (
        type(condition) is UnderlyingReturnRange
        and type(condition.lookback_trading_days) is int
        and condition.lookback_trading_days >= (LOOKBACK.minimum or 1)
        and _bounds(condition.bounds, minimum=RETURN_BOUNDS.minimum)
    )


def _validate_group(group: ResearchGroup) -> TradeReturnFailure | None:
    conditions = group.entry_conditions
    if type(conditions) is tuple and len(conditions) > LIMITS.max_entry_conditions:
        return _resource("Too many entry conditions.", "entry_conditions")
    exit_condition = group.exit_condition
    for param, valid in (
        ("name", type(group.name) is str and bool(group.name.strip())),
        ("call_put", group.call_put in ("CALL", "PUT")),
        ("dte_range", _bounds(group.dte_range, integer=True, minimum=0)),
        ("moneyness_range", group.moneyness_range == "UNLIMITED" or _bounds(group.moneyness_range)),
        (
            "premium_cost_range",
            group.premium_cost_range == "UNLIMITED" or _bounds(group.premium_cost_range, minimum=0),
        ),
        (
            "entry_conditions",
            type(group.entry_conditions) is tuple
            and all(_valid_entry_condition(condition) for condition in group.entry_conditions),
        ),
        (
            "exit_condition",
            exit_condition == AT_EXPIRY.id
            or (
                type(exit_condition) is DteAtMost
                and type(exit_condition.max_dte) is int
                and exit_condition.max_dte >= (MAX_DTE.minimum or 0)
            ),
        ),
        ("entry_price", type(group.entry_price) is str and group.entry_price in PRICES),
        (
            "active_exit_price",
            type(group.active_exit_price) is str and group.active_exit_price in PRICES,
        ),
    ):
        if not valid:
            return _invalid("Invalid group configuration.", param)
    return None


@dataclass(frozen=True, slots=True)
class EntryDayCoverage:
    proven: tuple[date, ...]
    empty: tuple[date, ...]
    unknown: tuple[date, ...]
    diagnostics: tuple[GroupDiagnostic, ...]


def _entry_day_coverage(panel: MarketPanel) -> EntryDayCoverage:
    proven: list[date] = []
    empty: list[date] = []
    unknown: list[date] = []
    diagnostics: list[GroupDiagnostic] = []
    request = panel.request
    for day in dates(request.entry_start_date, request.entry_end_date):
        if day not in panel.calendar.days:
            problem = panel.calendar_missing[day]
            stage = "entry_calendar"
        elif not panel.calendar.days[day]:
            continue
        elif (chain := panel.market.chains.get(day)) is None:
            problem = panel.market.option_missing.get(day, "coverage_insufficient")
            stage = "entry_options"
        else:
            (proven if chain else empty).append(day)
            continue
        unknown.append(day)
        diagnostics.append(GroupDiagnostic(stage, problem, day))
    return EntryDayCoverage(tuple(proven), tuple(empty), tuple(unknown), tuple(diagnostics))


@dataclass(slots=True)
class GroupWork:
    group: ResearchGroup
    calendar_start: date
    calendar_end: date
    usage: dict[str, set[date]] = field(
        default_factory=lambda: {CALENDAR: set(), INDEX: set(), OPTIONS: set()}
    )
    excluded: Counter[str] = field(default_factory=Counter)
    diagnostics: list[GroupDiagnostic] = field(default_factory=list)
    entries: list[tuple[GroupEntry, OptionsDailyRow]] = field(default_factory=list)
    entry_failures: int = 0

    def use_calendar(self, start: date, end: date) -> None:
        self.calendar_start = min(self.calendar_start, start)
        self.calendar_end = max(self.calendar_end, end)

    def fail_entry(
        self,
        row: OptionsDailyRow,
        stage: str,
        reason: str,
        fact: FactReference | None = None,
    ) -> None:
        self.entry_failures += 1
        self.diagnostics.append(
            GroupDiagnostic(
                stage, reason, row.trade_date, row.contract_code, row.trade_date, fact=fact
            )
        )


def _lifecycle_problem(panel: MarketPanel, work: GroupWork, row: OptionsDailyRow) -> str | None:
    if not (
        row.exchange == "CFFEX"
        and row.underlying_index_code == panel.market.product.underlying_index_code
        and row.list_date <= row.trade_date <= row.expiry
        and row.expiry == row.delist_date == row.last_exercise_date
        and positive(row.strike)
    ):
        return "invalid_instrument_lifecycle"
    month = row.settlement_month
    if len(month) != 6 or not month.isascii() or not month.isdigit():
        return "invalid_settlement_month"
    try:
        nominal = third_friday(int(month[:4]), int(month[4:]))
    except ValueError:
        return "invalid_settlement_month"
    if nominal > row.expiry:
        return "invalid_expiry_date"

    observed_end = min(row.expiry, panel.request.observation_end_date)
    if nominal <= observed_end:
        work.use_calendar(nominal, observed_end)
        calendar = panel.calendar
        first = bisect_left(calendar.open_days, nominal)
        if first < len(calendar.open_days) and calendar.open_days[first] < row.expiry:
            return "invalid_expiry_date"
        if calendar.days.get(row.expiry) is False:
            return "invalid_expiry_date"
        # Calendar gaps beyond entry do not make an already known contract-day unknown.
        # They are checked before committing an exit which needs those facts.
        if not calendar.covers(nominal, min(row.trade_date, observed_end)):
            return "expiry_calendar_gap"
    return None


def _entry_signals(
    panel: MarketPanel, work: GroupWork, row: OptionsDailyRow
) -> tuple[bool, list[GroupDiagnostic], tuple[FactReference, ...]]:
    diagnostics: list[GroupDiagnostic] = []
    refs: list[FactReference] = []
    problem: str | None
    day = row.trade_date
    for condition in work.group.entry_conditions:
        if isinstance(condition, DteCrossBelow):
            signal, support = panel.dte_crossing(row.expiry, day, condition.target_dte)
            missing = support
            problem = "crossing_calendar_gap"
            if support is not None:
                work.use_calendar(support, day)
                if signal is Signal.TRUE:
                    refs.extend(
                        panel.reference(CALENDAR, "CFFEX", observed, "is_open")
                        for observed in (support, day)
                    )
        else:
            feature = panel.historical_return(condition.lookback_trading_days, day)
            work.use_calendar(feature.start, day)
            work.usage[INDEX].add(feature.start)
            signal = UNDERLYING_RETURN.evaluate(feature.value, condition.bounds)
            missing, problem = feature.missing_date, feature.problem
            if signal is Signal.TRUE:
                refs.append(
                    panel.reference(INDEX, row.underlying_index_code, feature.start, "close")
                )
        if signal is Signal.FALSE:
            return False, [], ()
        if signal is Signal.UNKNOWN:
            assert missing is not None and problem is not None
            diagnostics.append(
                GroupDiagnostic(
                    "entry_condition",
                    problem,
                    missing,
                    row.contract_code,
                    day,
                    condition.id,
                )
            )
    return True, diagnostics, tuple(refs)


def _screen(panel: MarketPanel, work: GroupWork, row: OptionsDailyRow) -> None:
    group, day = work.group, row.trade_date
    if row.call_put != group.call_put:
        work.excluded["call_put"] += 1
        return
    dte = (row.expiry - day).days
    if dte < 0:
        work.fail_entry(row, "entry_instrument", "invalid_instrument_lifecycle")
        return
    if dte == 0 or not bounded(dte, group.dte_range):
        work.excluded["final_trading_day" if dte == 0 else "dte_range"] += 1
        return
    if row.volume == 0:
        work.excluded["zero_volume"] += 1
        return

    work.usage[INDEX].add(day)
    close = panel.market.index_close.get(day)
    underlying_fact = panel.reference(INDEX, row.underlying_index_code, day, "close")
    entry_problems: list[GroupDiagnostic] = []
    moneyness = None
    if close is not None and positive(close):
        moneyness = panel.moneyness(row, close)
        if (
            isfinite(moneyness)
            and group.moneyness_range != "UNLIMITED"
            and not bounded(moneyness, group.moneyness_range)
        ):
            work.excluded["moneyness_range"] += 1
            return
    else:
        reason = panel.market.index_missing.get(day, "invalid_index_close")
        entry_problems.append(
            GroupDiagnostic(
                "entry_index",
                reason,
                day,
                row.contract_code,
                day,
                fact=underlying_fact,
            )
        )

    applies, unknown, condition_facts = _entry_signals(panel, work, row)
    if not applies:
        work.excluded["entry_condition_false"] += 1
        return
    entry_problems.extend(unknown)

    definition = PRICES[group.entry_price]
    price_fact = panel.reference(OPTIONS, row.contract_code, day, definition.field)
    price = definition.resolve(row, price_fact)
    if price.problem == "zero_price":
        work.excluded["zero_entry_price"] += 1
        return
    if close is not None and positive(close) and price.value is not None:
        cost = price.value / close
        if (
            isfinite(cost)
            and group.premium_cost_range != "UNLIMITED"
            and not bounded(cost, group.premium_cost_range)
        ):
            work.excluded["premium_cost_range"] += 1
            return

    problem = _lifecycle_problem(panel, work, row)
    volume_fact = panel.reference(OPTIONS, row.contract_code, day, "volume")
    for stage, issue, fact in (
        ("entry_instrument", problem, None),
        ("entry_instrument", None if valid_units(row) else "invalid_contract_units", None),
        (
            "entry_volume",
            None if positive(row.volume) else "invalid_volume",
            volume_fact,
        ),
        ("entry_price", price.problem, price_fact),
        (
            "entry_index",
            "unrepresentable_moneyness"
            if moneyness is not None and not isfinite(moneyness)
            else None,
            underlying_fact,
        ),
    ):
        if issue is not None:
            entry_problems.append(
                GroupDiagnostic(stage, issue, day, row.contract_code, day, fact=fact)
            )
    if entry_problems:
        work.entry_failures += 1
        work.diagnostics.extend(entry_problems)
        return

    assert close is not None and price.value is not None and moneyness is not None
    coordinate = TradeCoordinate(group.group_id, row.product_code, row.contract_code, day)
    entry = GroupEntry(
        coordinate,
        row.call_put,
        row.strike,
        row.expiry,
        dte,
        moneyness,
        close,
        underlying_fact,
        row.per_unit,
        price,
        volume_fact,
        condition_facts,
    )
    work.entries.append((entry, row))


@dataclass(frozen=True, slots=True)
class ExitMatch:
    date: date | None = None
    reason: str | None = None
    unknown: dt.date | None = None


class ExitMatcher:
    def __init__(self, panel: MarketPanel) -> None:
        self.panel = panel
        self._signals: dict[tuple[date, DteAtMost], tuple[tuple[date, ...], tuple[date, ...]]] = {}

    def _dates(
        self, expiry: date, condition: DteAtMost
    ) -> tuple[tuple[date, ...], tuple[date, ...]]:
        key = expiry, condition
        if key not in self._signals:
            panel = self.panel
            start = date.fromordinal(
                max(
                    panel.request.entry_start_date.toordinal(),
                    expiry.toordinal() - condition.max_dte,
                )
            )
            end = min(expiry.toordinal() - 1, panel.request.observation_end_date.toordinal())
            opened = panel.calendar.open_days
            missing = panel.missing_observation_days
            evaluate = DTE_THRESHOLD.evaluate
            hits = tuple(
                day
                for day in opened[
                    bisect_left(opened, start) : bisect_right(opened, end, key=date.toordinal)
                ]
                if evaluate((expiry - day).days, condition) is Signal.TRUE
            )
            unknowns = missing[
                bisect_left(missing, start) : bisect_right(missing, end, key=date.toordinal)
            ]
            self._signals[key] = hits, unknowns
        return self._signals[key]

    def match(self, row: OptionsDailyRow, group: ResearchGroup) -> ExitMatch:
        entry, expiry = row.trade_date, row.expiry
        if isinstance(group.exit_condition, DteAtMost):
            hits, unknowns = self._dates(expiry, group.exit_condition)
            hit, unknown = bisect_right(hits, entry), bisect_right(unknowns, entry)
            first = hits[hit] if hit < len(hits) else None
            if unknown < len(unknowns) and (first is None or unknowns[unknown] < first):
                return ExitMatch(unknown=unknowns[unknown])
            if first is not None:
                return ExitMatch(first, group.exit_condition.id)
        if expiry <= self.panel.request.observation_end_date:
            return ExitMatch(expiry, AT_EXPIRY.id)
        return ExitMatch()


def _resolve_exit(
    panel: MarketPanel,
    work: GroupWork,
    entry: GroupEntry,
    instrument: OptionsDailyRow,
    match: ExitMatch,
) -> GroupTrade:
    day, reason = match.date, match.reason
    end = match.unknown or day or panel.request.observation_end_date
    work.use_calendar(entry.coordinate.entry_date, end)
    contract = instrument.contract_code

    def failed(
        stage: str, problem: str, observed: date, price: PriceResult | None = None
    ) -> GroupTrade:
        work.diagnostics.append(
            GroupDiagnostic(
                stage,
                problem,
                observed,
                contract,
                instrument.trade_date,
                reason if stage == "exit_condition" else None,
                price.fact if price else None,
            )
        )
        return GroupTrade(entry, "failed", day, reason, price)

    if match.unknown is not None:
        reason = DTE_THRESHOLD.description.id
        return failed("exit_condition", "unknown_trading_day", match.unknown)
    if gap := panel.first_observation_gap(instrument.trade_date, end):
        return failed("exit_calendar", panel.calendar_missing[gap], gap)
    if day is None:
        return GroupTrade(entry, "unfinished")
    if not panel.calendar.days.get(day):
        return failed("exit_calendar", "exit_day_not_open", day)
    expiry_exit = reason == AT_EXPIRY.id
    readiness = panel.market.product.settlement_readiness
    if expiry_exit and readiness != "verified":
        return failed("settlement", readiness, day)

    work.usage[OPTIONS].add(day)
    row = panel.exit_row(day, contract)
    if row is None:
        problem = panel.market.option_missing.get(day, "missing_exit_instrument")
        return failed("settlement" if expiry_exit else "exit_price", problem, day)

    exit_volume_fact = None
    if expiry_exit:
        fact = panel.reference(OPTIONS, contract, day, "settle")
        value = final_settlement(row, instrument, day)
        price = PriceResult(
            "FINAL_SETTLEMENT",
            fact,
            day,
            "settlement_publication",
            value,
            "invalid_final_settlement" if value is None else None,
        )
    else:
        definition = PRICES[work.group.active_exit_price]
        fact = panel.reference(OPTIONS, contract, day, definition.field)
        exit_volume_fact = panel.reference(OPTIONS, contract, day, "volume")
        price = definition.resolve(row, fact)
        if not same_instrument(row, instrument) or not valid_units(row):
            price = PriceResult(
                definition.id, fact, day, definition.known_at, None, "invalid_exit_instrument"
            )
        elif not positive(row.volume):
            work.diagnostics.append(
                GroupDiagnostic(
                    "exit_volume",
                    "invalid_exit_volume",
                    day,
                    contract,
                    instrument.trade_date,
                    fact=exit_volume_fact,
                )
            )
            return GroupTrade(
                entry, "failed", day, reason, price, exit_volume_fact=exit_volume_fact
            )

    if price.problem is not None:
        return failed("settlement" if expiry_exit else "exit_price", price.problem, day, price)
    assert price.value is not None and entry.price.value is not None
    try:
        returns = return_metrics(
            entry.price.value, price.value, entry.underlying_close, entry.contract_multiplier
        )
    except ArithmeticError:
        return failed("return", "unrepresentable_return", day, price)
    opened = panel.calendar.open_days
    return GroupTrade(
        entry,
        "completed",
        day,
        reason,
        price,
        (day - instrument.trade_date).days,
        bisect_right(opened, day) - bisect_right(opened, instrument.trade_date),
        returns,
        exit_volume_fact,
    )


def _finish_group(
    panel: MarketPanel,
    work: GroupWork,
    coverage: EntryDayCoverage,
    known: int,
    trades: tuple[GroupTrade, ...],
) -> GroupResult:
    counts = Counter(trade.status for trade in trades)
    accounting = GroupAccounting(
        known,
        None if coverage.unknown else known,
        sum(work.excluded.values()),
        work.entry_failures,
        len(trades),
        counts["completed"],
        counts["unfinished"],
        counts["failed"],
        tuple(sorted(work.excluded.items())),
    )
    status: GroupStatus
    if coverage.unknown or counts["failed"] or work.entry_failures:
        status = "partial" if counts["completed"] or counts["unfinished"] else "failed"
    else:
        status = "success" if trades else "empty"
    work.usage[CALENDAR].update(dates(work.calendar_start, work.calendar_end))
    work.usage[OPTIONS].update(panel.entry_days)
    return GroupResult(
        work.group,
        status,
        accounting,
        trades,
        panel.coverage(work.usage),
        coverage.proven,
        coverage.empty,
        coverage.unknown,
        coverage.diagnostics + tuple(work.diagnostics),
    )


def execute_groups(request: ResearchRequest) -> ResearchResult:
    today = datetime.now(ZoneInfo("Asia/Shanghai")).date()
    _validate_request(request, today)
    results = {}
    active = []
    for group in request.groups:
        failure = group.failure if isinstance(group, RejectedGroup) else _validate_group(group)
        if failure is not None:
            results[group.group_id] = GroupResult(group, "failed", failure=failure)
        else:
            assert isinstance(group, ResearchGroup)
            active.append(group)
    if not active:
        analyzed, paired = analyze(tuple(results.values()), request.comparison)
        return ResearchResult(request, today, analyzed, comparison=paired)

    started = perf_counter()
    market = MarketFacts(PRODUCTS[request.product_code])
    panel = MarketPanel(request, market)
    rules = tuple(rule for group in active for rule in group.entry_conditions)
    panel.prepare_entries(
        max(
            (
                rule.lookback_trading_days
                for rule in rules
                if isinstance(rule, UnderlyingReturnRange)
            ),
            default=0,
        ),
        crossing=any(isinstance(rule, DteCrossBelow) for rule in rules),
    )
    coverage = _entry_day_coverage(panel)
    known = sum(len(market.chains[day]) for day in coverage.proven)
    if not coverage.proven and not coverage.empty and coverage.unknown:
        kind: FailureKind = (
            "upstream_unavailable"
            if all(d.reason == "upstream_unavailable" for d in coverage.diagnostics)
            else "coverage_insufficient"
        )
        raise TradeReturnError(
            TradeReturnFailure(
                kind, "Common entry coverage could not be established.", stage="entry"
            ),
            tuple(market.sources),
        )
    checks = known * len(active)
    if checks > LIMITS.max_candidate_checks:
        raise TradeReturnError(
            _resource(
                f"Candidate checks ({checks:,}) exceed the limit "
                f"({LIMITS.max_candidate_checks:,}).",
                "groups",
            )
        )
    preparation_time = perf_counter() - started
    works = [GroupWork(group, request.entry_start_date, request.entry_end_date) for group in active]
    started = perf_counter()
    qualified = 0
    for work in works:
        for day in coverage.proven:
            prior = len(work.entries)
            for row in market.chains[day]:
                _screen(panel, work, row)
            qualified += len(work.entries) - prior
            if qualified > LIMITS.max_qualified_coordinates:
                raise TradeReturnError(
                    _resource(
                        f"Qualified coordinates ({qualified:,}) exceed the limit "
                        f"({LIMITS.max_qualified_coordinates:,}).",
                        "groups",
                    )
                )
    screening_time = perf_counter() - started

    started = perf_counter()
    matcher = ExitMatcher(panel)
    matches = [tuple(matcher.match(row, work.group) for _, row in work.entries) for work in works]
    matching_time = perf_counter() - started
    started = perf_counter()
    panel.prepare_exits(
        {
            match.date
            for work, group_matches in zip(works, matches, strict=True)
            for (_, row), match in zip(work.entries, group_matches, strict=True)
            if match.date is not None
            and panel.calendar.days.get(match.date)
            and panel.first_observation_gap(row.trade_date, match.date) is None
            and (market.product.settlement_readiness == "verified" or match.reason != AT_EXPIRY.id)
        }
    )
    preparation_time += perf_counter() - started
    started = perf_counter()
    for work, group_matches in zip(works, matches, strict=True):
        trades = tuple(
            _resolve_exit(panel, work, entry, row, match)
            for (entry, row), match in zip(work.entries, group_matches, strict=True)
        )
        results[work.group.group_id] = _finish_group(panel, work, coverage, known, trades)
    returns_time = perf_counter() - started
    started = perf_counter()
    analyzed, paired = analyze(
        tuple(results[group.group_id] for group in request.groups),
        request.comparison,
        request.grouping,
    )
    timings = ExecutionTimings(
        preparation_time,
        screening_time,
        matching_time,
        returns_time,
        perf_counter() - started,
    )
    logger.debug(
        "Peer group computation: %d option records, %d index records, %d groups, %s",
        sum(map(len, market.chains.values())),
        len(market.index_close),
        len(works),
        timings,
    )
    return ResearchResult(request, today, analyzed, tuple(market.sources), paired, timings=timings)
