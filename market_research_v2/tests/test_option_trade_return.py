from collections import Counter
from dataclasses import replace
from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from data_lake import CoverageResult, OperationError
from data_lake.datasets.tushare_equity_index_options import OptionsDailyRow
from market_research_v2.studies.equity_index_options.trade_return import (
    Axis,
    TradeReturnError,
    TradeReturnPlan,
    TradeReturnRequest,
    case,
    data,
    execute,
    execute_sweep,
    get_metadata,
)
from market_research_v2.studies.equity_index_options.trade_return.computation import (
    _expected_months,
    _settlement_month,
    _strike,
)

START = date(2025, 10, 16)
EXPIRY = date(2025, 10, 17)
ROLL = date(2025, 10, 20)
NEXT_EXPIRY = date(2025, 11, 21)
FIXED = dict(
    product_code="MO", entry_start_date=START, entry_end_date=ROLL, observation_end_date=NEXT_EXPIRY
)
CHOICE = dict(call_put="CALL", expiry_slot="M0", strike_rank="ATM")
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
            assert self.view != "calendar" or not state.calendar_offline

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


def single(**overrides):
    return execute(TradeReturnRequest(**(FIXED | CHOICE | overrides)))


@pytest.mark.parametrize(
    ("day", "closed", "expected"),
    [
        (date(2022, 7, 22), (), ("202208", "202209", "202210", "202212", "202303", "202306")),
        (EXPIRY, (), OCTOBER),
        (ROLL, (), NOVEMBER),
        (ROLL, (EXPIRY,), OCTOBER),
        (date(2025, 10, 21), (EXPIRY,), NOVEMBER),
        (date(2025, 12, 22), (), ("202601", "202602", "202603", "202606", "202609", "202612")),
    ],
)
def test_expiry_slot_structure(day, closed, expected):
    days = {
        item: item.weekday() < 5 and item not in closed
        for item in _dates(
            day.replace(day=1),
            day,
        )
    }
    facts = data.CalendarFacts(days, tuple(item for item, opened in days.items() if opened))
    months = _expected_months(day, "MO", facts)
    assert tuple(_settlement_month(month) for month in months) == expected


@pytest.mark.parametrize(
    ("direction", "rank", "expected"),
    [
        ("CALL", "ATM", 100),
        ("PUT", "OTM 1", 100),
        ("CALL", "OTM 1", 130),
        ("CALL", "ITM 2", 90),
        ("PUT", "ITM 1", 130),
        ("PUT", "OTM 2", 90),
        ("PUT", "ITM 2", None),
        ("CALL", "OTM " + "9" * 5000, None),
    ],
)
def test_strike_geometry(direction, rank, expected):
    assert _strike((90.0, 100.0, 130.0), 115.0, rank, direction) == expected


def test_outcomes_coverage_statistics_and_trace(source):
    result = single()
    group = result.combinations[0]
    assert group.status == "success"
    assert [day.status for day in group.candidates] == [
        "completed",
        "entry_ineligible",
        "completed",
    ]
    assert group.accounting.candidate_days == 3
    assert group.accounting.completed == 2
    assert group.benchmark == "same_combination_statistics"
    first, second = result.samples
    assert first.entry.entry_date == START and first.entry.entry_premium == 6.0
    assert first.entry.entry_dte == 1 and first.entry.contract_multiplier == 100
    assert first.entry.moneyness == pytest.approx(-15 / 115)
    assert first.exit.exit_date == EXPIRY and first.exit.exit_value == 0.0
    assert first.exit.holding_calendar_days == first.exit.holding_trading_days == 1
    assert first.returns.pnl_points == -6 and first.returns.pnl_amount == -600
    assert second.exit.holding_calendar_days == 32 and second.exit.holding_trading_days == 24
    assert first.entry.contract_code != second.entry.contract_code
    for candidate in (group.candidates[0], group.candidates[2]):
        outcome = result.samples[candidate.sample_index]
        assert candidate.contract_code == outcome.entry.contract_code
        r = outcome.returns
        assert r.notional_return == pytest.approx(r.exit_value_rate - r.premium_cost_rate)
    assert group.statistics.mean_exit_value_points == 7
    assert group.statistics.win_rate == group.statistics.total_loss_rate == 0.5
    assert group.statistics.notional_return.mean == pytest.approx(1 / 115)
    assert sum(bin.count for bin in group.statistics.notional_distribution.bins) == 2
    assert source.calls["options_daily", "export", NEXT_EXPIRY, NEXT_EXPIRY] == 1


def test_zero_volume_and_zero_close_do_not_renumber(source):
    source.chain[START] = [
        replace(row, volume=0.0) if row.strike == 100 else row for row in source.chain[START]
    ]
    result = single(call_put="PUT", strike_rank="OTM 1", entry_end_date=START)
    excluded = result.combinations[0].candidates[0]
    assert excluded.status == "entry_ineligible" and excluded.reason == "nonpositive_volume"
    assert "-100-" in excluded.contract_code
    source.chain[START] = [
        replace(row, close=0.0, volume=20.0) if row.strike == 100 else row
        for row in source.chain[START]
    ]
    assert (
        single(entry_end_date=START).combinations[0].candidates[0].reason == "invalid_entry_close"
    )


@pytest.mark.parametrize("breakage", ("month", "leg"))
def test_incomplete_chain_fails_with_candidate_evidence(source, breakage):
    source.chain[START] = [
        row
        for i, row in enumerate(source.chain[START])
        if (row.settlement_month != "202510" if breakage == "month" else i != 0)
    ]
    group = single().combinations[0]
    assert group.status == "failed" and group.failure.kind == "coverage_insufficient"
    assert group.accounting.missing_data == 1 and group.accounting.completed == 1
    assert group.statistics is None


def test_observation_boundary_and_missing_settlement_are_distinct(source):
    source.chain.pop(NEXT_EXPIRY)
    missing = single().combinations[0]
    assert missing.failure.kind == "coverage_insufficient"
    assert missing.candidates[-1].reason == "expiry_options_coverage_insufficient"
    source.calls.clear()
    pending = single(observation_end_date=ROLL).combinations[0]
    assert pending.status == "success"
    assert pending.candidates[-1].status == "not_expired"
    assert pending.candidates[-1].entry.delist_date == NEXT_EXPIRY
    assert source.calls["options_daily", "export", NEXT_EXPIRY, NEXT_EXPIRY] == 0


@pytest.mark.parametrize("settle", (-1.0, None))
def test_invalid_final_settlement_is_excluded(source, settle):
    source.chain[NEXT_EXPIRY] = [
        replace(row, settle=settle) if row.strike == 100 else row
        for row in source.chain[NEXT_EXPIRY]
    ]
    group = single().combinations[0]
    assert group.candidates[-1].reason == "invalid_final_settlement"
    source.chain[NEXT_EXPIRY] = [
        row
        for row in source.chain[NEXT_EXPIRY]
        if not (row.strike == 100 and row.call_put == "CALL")
    ]
    group = single().combinations[0]
    assert group.candidates[-1].status == "missing_data"


def test_empty_prelisting_and_constant_extreme_distribution(source):
    prior = date(2022, 7, 21)
    source.chain[prior] = []
    result = single(entry_start_date=prior, entry_end_date=prior, observation_end_date=prior)
    group = result.combinations[0]
    assert group.status == "empty" and group.statistics is None
    assert group.candidates[0].status == "pre_listing"
    source.chain[START] = [replace(row, close=0.0001) for row in source.chain[START]]
    result = single(entry_end_date=START, expiry_slot="M1", observation_end_date=NEXT_EXPIRY)
    summary = result.combinations[0].statistics
    assert summary.premium_return.mean > 100_000
    assert summary.premium_return.population_std_dev == 0
    histogram = summary.premium_distribution
    assert len(histogram.bins) == histogram.bins[0].count == 1
    assert histogram.edges[0] <= summary.premium_return.mean <= histogram.edges[1]


def test_partial_prelisting_coverage_uses_read_only_confirmation(source):
    first = date(2022, 7, 20)
    second = date(2022, 7, 21)
    source.chain[second] = []
    result = single(entry_start_date=first, entry_end_date=second, observation_end_date=second)
    group = result.combinations[0]
    assert group.status == "failed"
    assert [candidate.status for candidate in group.candidates] == ["missing_data", "pre_listing"]
    for day in (first, second):
        assert source.calls["options_daily", "ensure", day, day] == 0
        assert source.calls["options_daily", "export", day, day] == 1


def test_sweep_expiry_gap_affects_only_dependent_combination(source):
    source.chain.pop(NEXT_EXPIRY)
    result = execute_sweep(
        TradeReturnPlan(
            **(FIXED | {"entry_end_date": START}),
            axes=(
                Axis("expiry_slot", ("M0", "M1")),
                Axis("call_put", ("CALL",)),
                Axis("strike_rank", ("ATM",)),
            ),
        )
    )
    unaffected, affected = result.combinations
    assert unaffected.status == "success"
    assert affected.status == "failed"
    assert affected.failure.kind == "coverage_insufficient"
    assert unaffected.accounting.completed == affected.accounting.missing_data == 1


def test_sweep_order_isolation_and_reuse(source):
    expected = single().combinations[0]
    source.calls.clear()
    axes = (
        Axis("strike_rank", ("ATM", "OTM 99")),
        Axis("call_put", ("PUT", "BAD", "CALL")),
        Axis("expiry_slot", ("M0", "M1")),
    )
    result = execute_sweep(TradeReturnPlan(**FIXED, axes=axes))
    assert [
        (group.parameters.strike_rank, group.parameters.call_put, group.parameters.expiry_slot)
        for group in result.combinations[:4]
    ] == [
        ("ATM", "PUT", "M0"),
        ("ATM", "PUT", "M1"),
        ("ATM", "BAD", "M0"),
        ("ATM", "BAD", "M1"),
    ]
    assert result.combinations[2].failure.kind == "invalid_request"
    assert result.combinations[4].statistics == expected.statistics
    assert result.combinations[4].accounting == expected.accounting
    assert result.combinations[6].status == "empty"
    assert source.calls["options_daily", "ensure", START, ROLL] == 1
    assert source.calls["options_daily", "export", NEXT_EXPIRY, NEXT_EXPIRY] == 1
    assert source.calls["index_daily", "ensure", START, ROLL] == 1
    assert source.calls["calendar", "ensure", START, NEXT_EXPIRY] == 1
    assert result == execute_sweep(TradeReturnPlan(**FIXED, axes=axes))


def test_sweep_validation_before_io_and_calendar_failure(source, monkeypatch):
    assert sum(len(axis.values) for axis in get_metadata().default_axes) == 11
    with pytest.raises(TradeReturnError, match="supported and unique"):
        execute_sweep(TradeReturnPlan(**FIXED, axes=(Axis("unknown", ("CALL",)),)))
    with pytest.raises(TradeReturnError) as error:
        execute_sweep(
            TradeReturnPlan(
                **FIXED, axes=(Axis("strike_rank", tuple(f"OTM {n}" for n in range(1, 44))),)
            )
        )
    assert error.value.failure.kind == "resource_limit_exceeded"
    with pytest.raises(TradeReturnError):
        single(observation_end_date=START)
    assert not source.calls

    monkeypatch.setattr(case, "MAX_TRACE_REFERENCES", 3)
    with pytest.raises(TradeReturnError) as error:
        execute_sweep(TradeReturnPlan(**FIXED))
    assert error.value.failure.kind == "resource_limit_exceeded"
    assert {dataset for dataset, *_ in source.calls} == {"calendar"}
    source.calendar_missing.add(START)
    result = execute_sweep(TradeReturnPlan(**FIXED))
    assert len(result.combinations) == 36
    assert all(
        group.accounting is None and group.failure.kind == "coverage_insufficient"
        for group in result.combinations
    )
    with pytest.raises(TradeReturnError) as error:
        single()
    assert error.value.failure.kind == "coverage_insufficient"
