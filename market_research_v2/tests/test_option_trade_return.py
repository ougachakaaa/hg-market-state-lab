from collections import Counter
from dataclasses import replace
from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from data_lake import CoverageResult, OperationError
from data_lake.datasets.tushare_equity_index_options import OptionsDailyRow
from market_research_v2.studies.equity_index_options.trade_return import (
    Comparison,
    DteAtMost,
    DteCrossBelow,
    MoneynessGrouping,
    ResearchGroup,
    ResearchRequest,
    TradeReturnError,
    UnderlyingReturnRange,
    data,
    execute_groups,
    get_metadata,
)
from market_research_v2.studies.equity_index_options.trade_return.capabilities import Signal
from market_research_v2.studies.equity_index_options.trade_return.market_panel import MarketPanel

START = date(2025, 10, 16)
EXPIRY = date(2025, 10, 17)
ROLL = date(2025, 10, 20)
NEXT_EXPIRY = date(2025, 11, 21)
FIXED = dict(
    product_code="MO", entry_start_date=START, entry_end_date=ROLL, observation_end_date=NEXT_EXPIRY
)
OCTOBER = ("202510", "202511", "202512", "202603", "202606", "202609")
NOVEMBER = ("202511", "202512", "202601", "202603", "202606", "202609")


def _dates(start, end):
    return tuple(start + timedelta(days=i) for i in range((end - start).days + 1))


def _chain(day, months):
    rows = []
    for month in months:
        expiry = data.third_friday(int(month[:4]), int(month[4:]))
        for strike in (90.0, 100.0, 130.0):
            for direction in ("CALL", "PUT"):
                code = f"MO-{month}-{strike:g}-{direction}"
                rows.append(
                    OptionsDailyRow(
                        contract_code=code,
                        product_code="MO",
                        symbol=code,
                        name=code,
                        exchange="CFFEX",
                        source_underlying_code="OP000852.SH",
                        underlying_index_code="000852.SH",
                        option_type="index",
                        exercise_type="European",
                        quote_unit="指数点",
                        settlement_month=month,
                        call_put=direction,
                        list_date=date(2025, 1, 1),
                        delist_date=expiry,
                        expiry=expiry,
                        last_exercise_date=expiry,
                        trade_date=day,
                        last_delivery_date=None,
                        per_unit=100.0,
                        opt_multiplier=100.0,
                        strike=strike,
                        pre_settle=4.0,
                        pre_close=5.0,
                        close=6.0 if day != expiry else 8.0,
                        settle=0.0 if day == EXPIRY else 14.0,
                        volume=20.0,
                        amount=1.0,
                        open_interest=2.0,
                        open=None,
                        high=None,
                        low=None,
                    )
                )
    return rows


@pytest.fixture
def source(monkeypatch):
    state = SimpleNamespace(
        calls=Counter(),
        calendar_missing=set(),
        calendar_offline=False,
        chain={
            START: _chain(START, OCTOBER),
            EXPIRY: _chain(EXPIRY, OCTOBER),
            ROLL: _chain(ROLL, NOVEMBER),
            NEXT_EXPIRY: _chain(NEXT_EXPIRY, NOVEMBER),
        },
        closes={START: 115.0, EXPIRY: 115.0, ROLL: 115.0},
    )

    class Service:
        def __init__(self, dataset, view, version, scope):
            self.dataset, self.view, self.version, self.scope = dataset, view, version, scope

        def ensure(self, request):
            state.calls[self.view, "ensure", request.start_date, request.end_date] += 1
            if self.view == "calendar" and state.calendar_offline:
                raise OperationError("Offline")

        def export(self, request):
            state.calls[self.view, "export", request.start_date, request.end_date] += 1
            days = _dates(request.start_date, request.end_date)
            if self.view == "calendar":
                if state.calendar_offline:
                    raise OperationError("Offline")
                records = tuple(
                    SimpleNamespace(exchange="CFFEX", cal_date=day, is_open=int(day.weekday() < 5))
                    for day in days
                    if day not in state.calendar_missing
                )
                units, successes = len(days), len(records)
            else:
                opened = tuple(day for day in days if day.weekday() < 5)
                if self.view == "options_daily":
                    records = tuple(row for day in opened for row in state.chain.get(day, ()))
                    successes = sum(day in state.chain for day in opened)
                else:
                    records = tuple(
                        SimpleNamespace(
                            index_code="000852.SH", trade_date=day, close=state.closes[day]
                        )
                        for day in opened
                        if day in state.closes
                    )
                    successes = len(records)
                units = len(opened)
            return SimpleNamespace(
                dataset=self.dataset,
                view=self.view,
                export_schema_version=self.version,
                scope=SimpleNamespace(**{self.scope: getattr(request, self.scope)}),
                window=SimpleNamespace(start_date=request.start_date, end_date=request.end_date),
                coverage=CoverageResult(
                    units, successes, units - successes, 0, 0, units == successes
                ),
                records=records,
            )

    for module, dataset, view, version, scope in (
        (data.calendar, "tushare_trade_calendar", "calendar", 1, "exchange"),
        (data.index, "tushare_index_daily", "index_daily", 1, "index_codes"),
        (data.options, "tushare_equity_index_options", "options_daily", 3, "product_codes"),
    ):
        service = Service(dataset, view, version, scope)
        monkeypatch.setattr(module, "create_service", lambda service=service: service)
    return state


def research_group(**overrides):
    defaults = dict(
        group_id="base",
        name="Research group",
        call_put="CALL",
        dte_range=(1, 1),
        moneyness_range=(-0.3, 0.2),
        premium_cost_range="UNLIMITED",
    )
    return ResearchGroup(**(defaults | overrides))


def peer_request(*groups, **overrides):
    return ResearchRequest(**((FIXED | dict(entry_end_date=START, groups=groups)) | overrides))


def assert_accounting(result):
    counts = result.accounting
    assert counts.known_candidates == counts.entry_excluded + counts.entry_failed + counts.qualified
    assert counts.qualified == counts.completed + counts.unfinished + counts.exit_or_compute_failed


@pytest.mark.parametrize(
    "previous_dte,current_dte,gap,expected",
    [
        (31, 30, None, Signal.TRUE),
        (31, 28, None, Signal.TRUE),
        (34, 27, None, Signal.TRUE),
        (36, 33, None, Signal.FALSE),
        (30, 29, None, Signal.FALSE),
        (31, 28, 29, Signal.UNKNOWN),
        (30, 27, 28, Signal.FALSE),
        (None, 30, None, Signal.UNKNOWN),
    ],
)
def test_crossing_requires_preceding_open_and_complete_calendar(
    previous_dte, current_dte, gap, expected
):
    current = EXPIRY - timedelta(days=current_dte)
    previous = EXPIRY - timedelta(days=previous_dte) if previous_dte is not None else current
    missing = EXPIRY - timedelta(days=gap) if gap is not None else None
    market = SimpleNamespace(
        read_calendar=lambda start, end: (
            data.CalendarFacts(
                {day: day in (previous, current) for day in _dates(start, end) if day != missing},
                (previous, current) if previous != current else (current,),
            ),
            False,
        )
    )
    panel = MarketPanel(
        peer_request(
            entry_start_date=previous, entry_end_date=current, observation_end_date=current
        ),
        market,
    )
    signal, evidence = panel.dte_crossing(EXPIRY, current, 30)
    assert signal is expected
    if signal is Signal.TRUE:
        assert evidence == previous
    if missing is not None and signal is Signal.UNKNOWN:
        assert evidence == missing


def test_crossing_window_start_peers_and_missing_price_never_defer(source):
    next_day = ROLL + timedelta(days=1)
    source.chain[next_day] = _chain(next_day, NOVEMBER)
    source.closes[next_day] = 100.0
    source.closes[ROLL] = 100.0
    source.chain[ROLL] = [
        replace(row, close=None)
        if row.expiry == NEXT_EXPIRY and row.strike == 130 and row.call_put == "CALL"
        else row
        for row in source.chain[ROLL]
    ]
    call = research_group(
        dte_range=(1, 33), moneyness_range="UNLIMITED", entry_conditions=(DteCrossBelow(33),)
    )
    put = replace(call, group_id="put", call_put="PUT")
    gated = replace(
        call,
        group_id="gated",
        entry_conditions=(
            *call.entry_conditions,
            DteCrossBelow(32),
        ),
        dte_range=(33, 33),
    )
    request = peer_request(call, put, gated, entry_start_date=ROLL, entry_end_date=next_day)
    plain = execute_groups(request)
    grouped = execute_groups(replace(request, grouping=MoneynessGrouping()))
    a, b, c = grouped.groups
    assert a.trades == plain.groups[0].trades and b.trades == plain.groups[1].trades
    assert [group.accounting.completed for group in (a, b, c)] == [2, 3, 0]
    assert a.accounting.entry_failed == 1 and a.status == "partial"
    for group in (a, b):
        assert_accounting(group)
        assert {trade.entry.coordinate.entry_date for trade in group.trades} == {ROLL}
        assert {trade.entry.dte for trade in group.trades} == {32}
        facts = group.trades[0].entry.condition_facts
        assert [(fact.instrument, fact.date) for fact in facts] == [
            ("CFFEX", EXPIRY),
            ("CFFEX", ROLL),
        ]
        assert sum(item.sample_count for item in group.moneyness_bins) == group.accounting.completed
    assert [item.lower for item in a.moneyness_bins] == [-0.1, 0]
    assert [item.lower for item in b.moneyness_bins] == [-0.3, 0, 0.1]
    for name in ("notional_return", "premium_return"):
        histograms = [
            next(
                row.distribution
                for row in group.moneyness_bins[index].metrics
                if row.metric == name
            )
            for group, index in ((a, 1), (b, 1))
        ]
        assert histograms[0].edges == histograms[1].edges
    assert not any(view == "index_daily" and start < ROLL for view, _, start, _ in source.calls)


def test_crossing_pre_window_gap_is_unknown(source):
    source.calendar_missing.add(EXPIRY)
    group = research_group(
        dte_range=(1, 33), moneyness_range="UNLIMITED", entry_conditions=(DteCrossBelow(33),)
    )
    result = execute_groups(peer_request(group, entry_start_date=ROLL, entry_end_date=ROLL)).groups[
        0
    ]
    assert result.accounting.entry_failed == 3
    assert {item.date for item in result.diagnostics if item.condition_id == "DTE_CROSS_BELOW"} == {
        EXPIRY
    }


def test_grouping_resource_budget_is_explicit(source, monkeypatch):
    from market_research_v2.studies.equity_index_options.trade_return import analysis

    monkeypatch.setattr(analysis, "LIMITS", replace(analysis.LIMITS, max_moneyness_group_bins=1))
    group = research_group(moneyness_range="UNLIMITED")
    with pytest.raises(TradeReturnError) as caught:
        execute_groups(peer_request(group, grouping=MoneynessGrouping()))
    assert caught.value.failure.kind == "resource_limit_exceeded"
    assert "(3) exceed the limit (1)" in caught.value.failure.detail


def test_peer_groups_share_facts_and_keep_contract_day_identity(source):
    base = research_group()
    strike = 130.0
    boundary = (115.0 - strike) / 115.0
    puts = research_group(group_id="puts", call_put="PUT", moneyness_range=(boundary, boundary))
    copy = replace(base, group_id="copy")
    invalid = replace(base, group_id="invalid", dte_range=(True, 2))
    empty = replace(base, group_id="empty", dte_range=(0, 0), entry_price="OPEN")
    request = peer_request(base, puts, copy, invalid, empty)

    result = execute_groups(request)
    a, b, c, bad, no_trades = result.groups
    assert [group.group for group in result.groups] == list(request.groups)
    assert (a.status, b.status, c.status, bad.status, no_trades.status) == (
        "success",
        "success",
        "success",
        "failed",
        "empty",
    )
    assert bad.failure.param == "dte_range"
    assert len(a.trades) == len(c.trades) == 3
    assert len(b.trades) == 1
    assert b.trades[0].entry.moneyness == boundary
    assert b.trades[0].entry.strike == strike
    assert len({trade.entry.coordinate for group in (a, c) for trade in group.trades}) == 6
    assert {t.entry.coordinate.contract_code for t in a.trades} == {
        t.entry.coordinate.contract_code for t in c.trades
    }
    assert a.accounting.known_candidates == len(source.chain[START])
    for group in (a, b, c, no_trades):
        assert_accounting(group)
    assert a.proven_entry_dates == (START,)
    assert {(item.dataset, item.date) for item in a.coverage} >= {
        ("tushare_equity_index_options", EXPIRY),
        ("tushare_index_daily", START),
    }
    assert all(count == 1 for count in source.calls.values())
    assert {key[2:] for key in source.calls if key[:2] == ("options_daily", "export")} == {
        (START, START),
        (EXPIRY, EXPIRY),
    }
    assert execute_groups(peer_request(base)).groups == (a,)

    trade = a.trades[0]
    assert (trade.exit_date, trade.holding_calendar_days, trade.holding_trading_days) == (
        EXPIRY,
        1,
        1,
    )
    assert trade.exit_price.basis == "FINAL_SETTLEMENT"
    assert trade.exit_price.value == 0
    metrics = trade.returns
    assert (metrics.pnl_points, metrics.pnl_amount, metrics.premium_return) == (-6, -600, -1)
    assert metrics.premium_cost_rate == 6 / 115
    assert metrics.exit_value_rate == 0
    assert metrics.notional_return == -6 / 115
    assert metrics.notional_return == metrics.exit_value_rate - metrics.premium_cost_rate


def test_peer_group_prices_and_cost_use_the_selected_field(source):
    source.chain[START] = [
        replace(row, open=2.0, high=10.0, low=1.0) for row in source.chain[START]
    ]
    fields = {"OPEN": 2.0, "HIGH": 10.0, "LOW": 1.0, "CLOSE": 6.0}
    price_groups = [
        research_group(
            group_id=field,
            entry_price=field,
            premium_cost_range=(value / 115, value / 115),
        )
        for field, value in fields.items()
    ]
    results = execute_groups(peer_request(*price_groups)).groups
    for result, (field, expected) in zip(results, fields.items(), strict=True):
        assert result.accounting.completed == 3
        for trade in result.trades:
            assert trade.entry.price.value == expected
            assert trade.entry.price.fact.field == field.lower()
            assert trade.exit_price.value == 0

    source.chain[START] = [replace(row, open=None) for row in source.chain[START]]
    opened, closed = execute_groups(peer_request(price_groups[0], price_groups[-1])).groups
    assert opened.accounting.entry_failed == 3
    assert all(d.reason == "missing_price" for d in opened.diagnostics)
    assert closed.trades == results[-1].trades
    assert (
        metric(closed, "premium_cost_rate").summary
        == metric(results[-1], "premium_cost_rate").summary
    )
    assert (
        metric(closed, "premium_cost_rate").distribution.edges
        != metric(results[-1], "premium_cost_rate").distribution.edges
    )


def test_peer_group_market_condition_warmup_and_and_semantics(source):
    previous = START - timedelta(days=1)
    source.closes[previous] = 125.0
    true = UnderlyingReturnRange(1, (-0.09, -0.07))
    false = UnderlyingReturnRange(1, (0, 1))
    unknown = UnderlyingReturnRange(2, (-1, 1))
    base = research_group()
    qualifying = replace(base, group_id="pass", entry_conditions=(true, true))
    unresolved = replace(base, group_id="unknown", entry_conditions=(true, unknown))
    excluded = replace(
        base, group_id="excluded", entry_conditions=(unknown, false), entry_price="OPEN"
    )
    result = execute_groups(peer_request(base, qualifying, unresolved, excluded))
    a, b, c, d = result.groups
    assert a.accounting.qualified == b.accounting.qualified == 3
    assert all(trade.entry.condition_facts[0].date == previous for trade in b.trades)
    assert c.accounting.entry_failed == 3
    assert {issue.condition_id for issue in c.diagnostics} == {"UNDERLYING_RETURN_RANGE"}
    assert {issue.date for issue in c.diagnostics} == {previous - timedelta(days=1)}
    assert (d.status, d.accounting.entry_excluded, d.accounting.qualified) == ("empty", 36, 0)
    assert d.diagnostics == ()
    assert a == execute_groups(peer_request(base)).groups[0]
    assert b == execute_groups(peer_request(qualifying)).groups[0]


@pytest.mark.parametrize(
    ("first_changes", "problem"),
    [
        ({}, None),
        ({"high": None}, "missing_price"),
        ({"high": 0.0}, "zero_price"),
        ({"volume": 0.0}, "invalid_exit_volume"),
    ],
)
def test_peer_group_first_active_exit_is_fixed(source, first_changes, problem):
    first = ROLL + timedelta(days=1)
    second = first + timedelta(days=1)
    source.chain[first] = [
        replace(row, **({"high": 14.0} | first_changes)) for row in _chain(first, NOVEMBER)
    ]
    source.chain[second] = [replace(row, high=50.0) for row in _chain(second, NOVEMBER)]
    source.chain[ROLL] = [replace(row, open=4.0) for row in source.chain[ROLL]]
    dte = (NEXT_EXPIRY - ROLL).days
    active = research_group(
        dte_range=(dte, dte),
        exit_condition=DteAtMost(dte),
        entry_price="OPEN",
        active_exit_price="HIGH",
    )
    expiry = replace(active, group_id="expiry", exit_condition=DteAtMost(0))
    a, b = execute_groups(
        peer_request(active, expiry, entry_start_date=ROLL, entry_end_date=ROLL)
    ).groups
    assert len(a.trades) == 3
    for trade in a.trades:
        assert trade.exit_date == first
        assert trade.exit_reason == "DTE_AT_MOST"
        assert trade.exit_price.basis == "HIGH"
        assert trade.exit_price.fact.date == first
        assert trade.entry.price.value == 4
        if problem:
            assert trade.status == "failed"
            assert trade.returns is None
        else:
            assert trade.status == "completed"
            assert trade.exit_price.value == 14
            assert trade.returns.pnl_amount == 1000
            assert trade.returns.premium_return == 2.5
    assert {d.reason for d in a.diagnostics} == ({problem} if problem else set())
    assert all(
        t.exit_price.basis == "FINAL_SETTLEMENT" and t.exit_date == NEXT_EXPIRY for t in b.trades
    )
    assert (second, second) not in {key[2:] for key in source.calls if key[0] == "options_daily"}
    assert_accounting(a)
    assert_accounting(b)


def test_peer_group_unknown_exit_and_censoring_are_distinct(source):
    unknown = ROLL + timedelta(days=1)
    source.calendar_missing.add(unknown)
    dte = (NEXT_EXPIRY - ROLL).days
    active = research_group(dte_range=(dte, dte), exit_condition=DteAtMost(dte))
    request = peer_request(active, entry_start_date=ROLL, entry_end_date=ROLL)
    result = execute_groups(request).groups[0]
    assert {d.date for d in result.diagnostics} == {unknown}
    assert {d.reason for d in result.diagnostics} == {"unknown_trading_day"}
    assert all(t.status == "failed" and t.exit_date is None for t in result.trades)

    censored = execute_groups(replace(request, observation_end_date=ROLL)).groups[0]
    assert censored.accounting.unfinished == 3
    assert censored.diagnostics == ()
    assert all(t.exit_date is None for t in censored.trades)


def test_peer_group_reports_unknown_universe_and_instrument_failure(source):
    source.calendar_missing.add(EXPIRY)
    contract = next(row for row in source.chain[START] if row.call_put == "CALL")
    source.chain[START][source.chain[START].index(contract)] = replace(
        contract, opt_multiplier=50.0
    )
    another = source.chain[START][2]
    source.chain[START][2] = replace(another, last_exercise_date=EXPIRY + timedelta(days=1))
    result = execute_groups(peer_request(research_group(), entry_end_date=ROLL)).groups[0]
    assert result.unknown_entry_dates == (EXPIRY,)
    assert result.accounting.candidate_count is None
    assert result.accounting.known_candidates == len(source.chain[START]) + len(source.chain[ROLL])
    assert result.accounting.entry_failed == 2
    assert {"invalid_contract_units", "invalid_instrument_lifecycle"} <= {
        d.reason for d in result.diagnostics
    }
    assert_accounting(result)


def test_peer_group_duplicate_identity_fails_before_data_access(source):
    base = research_group()
    with pytest.raises(TradeReturnError, match="identities must be unique"):
        execute_groups(peer_request(base, replace(base, name="Another name")))
    assert not source.calls


def metric(group, name):
    return next(item for item in group.analysis.metrics if item.metric == name)


def test_shared_bins_statistics_and_requested_pair(source):
    early = ROLL + timedelta(days=1)
    source.chain[early] = [replace(row, close=10.0) for row in _chain(early, NOVEMBER)]
    dte = (NEXT_EXPIRY - ROLL).days
    a = research_group(group_id="A", dte_range=(dte, dte))
    b = replace(a, group_id="B", exit_condition=DteAtMost(dte))
    result = execute_groups(
        peer_request(
            a,
            b,
            comparison=Comparison("A", "B"),
            entry_start_date=ROLL,
            entry_end_date=ROLL,
        )
    )
    left, right = result.groups
    assert left.analysis.sample_count == left.analysis.contract_count == 3
    assert left.analysis.entry_date_count == 1
    assert left.analysis.exit_dates == (NEXT_EXPIRY, NEXT_EXPIRY)
    assert left.analysis.win_rate == 1
    assert left.analysis.zero_return_rate == left.analysis.full_loss_rate == 0
    for name in (
        "notional_return",
        "premium_return",
        "entry_dte",
        "entry_moneyness",
        "premium_cost_rate",
    ):
        first, second = (metric(group, name).distribution for group in result.groups)
        assert first.edges == second.edges
        assert len(first.bins) <= 20
        for distribution in (first, second):
            assert sum(bin.count for bin in distribution.bins) == distribution.sample_count == 3
            assert sum(bin.frequency for bin in distribution.bins) == pytest.approx(1)
            assert distribution.bins[-1].right_inclusive
            assert not any(bin.right_inclusive for bin in distribution.bins[:-1])
    pnl = metric(right, "pnl_amount").summary
    assert (pnl.unit, pnl.mean, pnl.p99, pnl.population_standard_deviation) == ("CNY", 400, 400, 0)
    paired = result.comparison
    assert paired.interpretation == "exit_condition"
    assert paired.left_completed == paired.right_completed == paired.common_completed == 3
    assert paired.differences[0].summary.mean == pytest.approx(-4 / 115)


@pytest.mark.parametrize("settlement", (-1.0, None))
def test_invalid_settlement_preserves_other_completed_samples(source, settlement):
    source.chain[EXPIRY] = [
        replace(row, settle=settlement) if row.strike == 100 else row
        for row in source.chain[EXPIRY]
    ]
    group = execute_groups(peer_request(research_group())).groups[0]
    assert group.status == "partial"
    assert group.accounting.exit_or_compute_failed == 1
    assert group.analysis.incomplete_coverage
    assert group.analysis.sample_count == 2
    assert group.analysis.full_loss_rate == 1
    assert metric(group, "premium_return").summary.mean == -1
    assert {d.reason for d in group.diagnostics} == {"invalid_final_settlement"}
    assert_accounting(group)


def test_prelisting_unknown_empty_and_constant_extreme(source):
    first, second = date(2022, 7, 20), date(2022, 7, 21)
    source.chain[second] = []
    base = research_group()
    group = execute_groups(
        peer_request(
            base,
            entry_start_date=first,
            entry_end_date=second,
            observation_end_date=second,
        )
    ).groups[0]
    assert group.status == "failed" and group.analysis.unavailable_reason == "failed"
    assert group.unknown_entry_dates == (first,) and group.empty_entry_dates == (second,)
    assert source.calls["options_daily", "ensure", second, second] == 0
    assert source.calls["options_daily", "export", second, second] == 1

    source.chain[ROLL] = [replace(row, close=0.0001) for row in source.chain[ROLL]]
    dte = (NEXT_EXPIRY - ROLL).days
    extreme, empty = execute_groups(
        peer_request(
            replace(base, dte_range=(dte, dte)),
            replace(base, group_id="empty", dte_range=(0, 0)),
            entry_start_date=ROLL,
            entry_end_date=ROLL,
            grouping=MoneynessGrouping(),
        )
    ).groups
    premium = metric(extreme, "premium_return")
    assert premium.summary.mean > 100_000
    assert premium.summary.population_standard_deviation == 0
    assert len(premium.distribution.bins) == 1
    assert premium.distribution.bins[0].count == 3
    assert empty.analysis.unavailable_reason == "empty"
    assert metric(empty, "premium_return").distribution is None
    assert empty.moneyness_bins == ()
    assert sum(b.sample_count for b in extreme.moneyness_bins) == 3
    for bin in extreme.moneyness_bins:
        premium = next(m for m in bin.metrics if m.metric == "premium_return")
        assert premium.summary.mean > 100_000
        assert premium.distribution.bins[0].count == bin.sample_count


def test_real_parameter_limits_are_enforced_before_preparation(source):
    metadata = get_metadata()
    entry = next(item for item in metadata.conditions if item.position == "entry")
    lookback = entry.parameters[0]
    assert (lookback.kind, lookback.minimum, lookback.maximum) == ("integer", 1, None)
    condition = UnderlyingReturnRange(1, (-1, 1))
    group = research_group(
        entry_conditions=(condition,) * (metadata.limits.max_entry_conditions + 1)
    )
    failed = execute_groups(peer_request(group)).groups[0]
    assert failed.failure.kind == "resource_limit_exceeded"
    assert not source.calls
    with pytest.raises(TradeReturnError, match="Invalid research window"):
        execute_groups(peer_request(research_group(), observation_end_date=date.max))
    assert not source.calls


def test_long_window_prepares_requested_dates_and_reports_missing_coverage(source):
    listing = date(2022, 7, 22)
    request = peer_request(research_group(), entry_start_date=listing)
    result = execute_groups(request).groups[0]
    windows = sorted(
        (first, last)
        for view, operation, first, last in source.calls
        if view == "options_daily" and operation == "ensure" and first <= START
    )
    assert len(windows) > 1 and windows[0][0] == listing and windows[-1][1] == START
    assert all(
        next_start - end == timedelta(days=1)
        for (_, end), (next_start, _) in zip(windows, windows[1:], strict=False)
    )
    assert result.status == "partial"
    assert result.unknown_entry_dates[0] == listing
    assert result.accounting.candidate_count is None
    assert result.accounting.completed == 3


@pytest.mark.parametrize("calendar_gap", [False, True])
def test_lookback_can_reach_beyond_550_days_and_preserves_gaps(source, calendar_gap):
    lookback = 400
    opened = tuple(
        day
        for day in _dates(START - timedelta(days=650), START - timedelta(days=1))
        if day.weekday() < 5
    )
    expected = opened[-lookback]
    assert (START - expected).days > 550
    source.closes[expected] = 125.0
    if calendar_gap:
        source.calendar_missing.add(expected + timedelta(days=1))
    group = research_group(entry_conditions=(UnderlyingReturnRange(lookback, (-0.09, -0.07)),))
    result = execute_groups(peer_request(group)).groups[0]
    if calendar_gap:
        assert result.accounting.entry_failed == 3
        assert {issue.reason for issue in result.diagnostics} == {"lookback_calendar_gap"}
    else:
        assert result.status == "success" and result.accounting.completed == 3
        assert all(trade.entry.condition_facts[0].date == expected for trade in result.trades)


def test_common_calendar_unavailability_is_request_failure(source):
    source.calendar_offline = True
    with pytest.raises(TradeReturnError) as error:
        execute_groups(peer_request(research_group()))
    assert error.value.failure.kind == "upstream_unavailable"
    assert error.value.coverage[0].dataset == "tushare_trade_calendar"


def test_entry_zero_volume_and_zero_quote_are_distinct_exclusions(source):
    for index, row in enumerate(source.chain[START]):
        if row.call_put == "CALL" and row.settlement_month == "202510":
            if row.strike == 90:
                source.chain[START][index] = replace(row, volume=0)
            elif row.strike == 100:
                source.chain[START][index] = replace(row, close=0)
    group = execute_groups(peer_request(research_group())).groups[0]
    count_by_reason = dict(group.accounting.exclusion_reasons)
    assert count_by_reason["zero_volume"] == count_by_reason["zero_entry_price"] == 1
    assert group.accounting.entry_failed == 0
    assert group.accounting.completed == 1
    assert group.trades[0].entry.strike == 130


def test_retired_facade_is_absent():
    from market_research_v2.studies.equity_index_options import trade_return

    assert callable(trade_return.execute_groups)
    for name in (
        "Axis",
        "execute",
        "execute_sweep",
        "TradeReturnRequest",
        "TradeReturnPlan",
        "TradeReturnMetadata",
        "TradeReturnResult",
    ):
        assert not hasattr(trade_return, name)


@pytest.mark.parametrize(
    "limit_name",
    [
        "max_option_records",
        "max_candidate_checks",
        "max_qualified_coordinates",
    ],
)
def test_actual_data_budget_fails_without_truncating(source, monkeypatch, limit_name):
    from market_research_v2.studies.equity_index_options.trade_return import groups

    owner = data if limit_name == "max_option_records" else groups
    monkeypatch.setattr(owner, "LIMITS", replace(owner.LIMITS, **{limit_name: 1}))
    with pytest.raises(TradeReturnError) as error:
        execute_groups(peer_request(research_group()))
    assert error.value.failure.kind == "resource_limit_exceeded"
    assert source.calls["options_daily", "export", START, START] == 1
    assert source.calls["options_daily", "export", EXPIRY, EXPIRY] == 0
