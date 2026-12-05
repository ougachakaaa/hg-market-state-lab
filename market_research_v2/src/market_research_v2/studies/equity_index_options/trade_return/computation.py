"""Case-owned contract selection, entry observations and expiry evaluation."""

from bisect import bisect_right
from dataclasses import dataclass
from datetime import date
from math import isfinite

from data_lake.datasets.tushare_equity_index_options import OptionsDailyRow

from .data import CalendarFacts, MarketFacts, third_friday
from .models import (
    Candidate,
    EntryObservation,
    ExitResult,
    ReturnMetrics,
    TradeOutcome,
    TradeReturnRequest,
)

SLOTS = ("M0", "M1", "M2", "Q1", "Q2", "Q3")


@dataclass(frozen=True, slots=True)
class StrikeLadder:
    strikes: tuple[float, ...]
    contracts: dict[tuple[float, str], OptionsDailyRow]


@dataclass(frozen=True, slots=True)
class EntryDay:
    date: date
    close: float = 0.0
    ladders: tuple[StrikeLadder, ...] = ()
    exclusion: Candidate | None = None


def _month_number(year: int, month: int) -> int:
    return year * 12 + month - 1


def _month_parts(number: int) -> tuple[int, int]:
    year, offset = divmod(number, 12)
    return year, offset + 1


def _settlement_month(number: int) -> str:
    year, month = _month_parts(number)
    return f"{year:04d}{month:02d}"


def _expected_months(day: date, product: str, calendar: CalendarFacts) -> tuple[int, ...] | None:
    front = _month_number(day.year, day.month)
    if product == "MO" and (day.year, day.month) == (2022, 7):
        front += 1
    else:
        nominal = third_friday(day.year, day.month)
        if day > nominal:
            if not calendar.covers(nominal, day):
                return None
            # The original front month trades on the first open day on or after
            # the nominal expiry. It rolls on the subsequent open day.
            previous_open = bisect_right(calendar.open_days, day) - 2
            if previous_open >= 0 and calendar.open_days[previous_open] >= nominal:
                front += 1
    third = front + 2
    first_quarter = third + (3 - (third + 1) % 3 or 3)
    return front, front + 1, third, first_quarter, first_quarter + 3, first_quarter + 6


def _lifecycle_valid(row: OptionsDailyRow, month: int, day: date, calendar: CalendarFacts) -> bool:
    nominal = third_friday(*_month_parts(month))
    if not (
        row.list_date <= day <= row.delist_date
        and row.delist_date == row.expiry == row.last_exercise_date
        and row.delist_date >= nominal
    ):
        return False
    if calendar.days.get(row.delist_date) is False:
        return False
    before_expiry = bisect_right(calendar.open_days, row.delist_date) - 1
    if before_expiry >= 0 and calendar.open_days[before_expiry] == row.delist_date:
        before_expiry -= 1
    return before_expiry < 0 or calendar.open_days[before_expiry] < nominal


def _ladder(
    rows: list[OptionsDailyRow],
    month: int,
    day: date,
    calendar: CalendarFacts,
) -> StrikeLadder | None:
    contracts = {(row.strike, row.call_put): row for row in rows}
    strikes = tuple(sorted({row.strike for row in rows}))
    if (
        len({row.delist_date for row in rows}) != 1
        or len(contracts) != len(rows)
        or len(contracts) != 2 * len(strikes)
        or any(not isfinite(strike) or strike <= 0 for strike in strikes)
        or any(
            row.call_put not in ("CALL", "PUT")
            or row.exchange != "CFFEX"
            or not _lifecycle_valid(row, month, day, calendar)
            for row in rows
        )
    ):
        return None
    return StrikeLadder(strikes, contracts)


def prepare_day(day: date, market: MarketFacts, calendar: CalendarFacts) -> EntryDay:
    chain = market.chains.get(day)
    if chain is None:
        reason = market.option_missing.get(day, "coverage_insufficient")
        return EntryDay(day, exclusion=Candidate(day, "missing_data", f"entry_options_{reason}"))
    if not chain:
        return EntryDay(day, exclusion=Candidate(day, "pre_listing", "proven_empty_universe"))
    if day < market.product.listing_date:
        return EntryDay(
            day, exclusion=Candidate(day, "missing_data", "unexpected_pre_listing_rows")
        )

    close = market.index_close.get(day)
    if close is None or not isfinite(close) or close <= 0:
        reason = market.index_problem or "coverage_insufficient"
        return EntryDay(day, exclusion=Candidate(day, "missing_data", f"entry_index_{reason}"))

    months = _expected_months(day, market.product.product_code, calendar)
    if months is None:
        return EntryDay(
            day, exclusion=Candidate(day, "missing_data", "calendar_slot_coverage_insufficient")
        )
    by_month: dict[str, list[OptionsDailyRow]] = {}
    for row in chain:
        by_month.setdefault(row.settlement_month, []).append(row)
    expected = tuple(_settlement_month(month) for month in months)
    if by_month.keys() != set(expected):
        return EntryDay(day, exclusion=Candidate(day, "missing_data", "unexpected_listed_months"))

    ladders = []
    for month, code in zip(months, expected, strict=True):
        rows = by_month[code]
        ladder = _ladder(rows, month, day, calendar)
        if ladder is None or any(
            row.underlying_index_code != market.product.underlying_index_code for row in rows
        ):
            return EntryDay(
                day, exclusion=Candidate(day, "missing_data", "inconsistent_contract_universe")
            )
        ladders.append(ladder)
    return EntryDay(day, close, tuple(ladders))


def _strike(strikes: tuple[float, ...], close: float, rank: str, direction: str) -> float | None:
    if rank == "ATM":
        return min(strikes, key=lambda strike: (abs(strike - close), strike))
    kind, digits = rank.split(" ")
    above = (kind == "OTM") == (direction == "CALL")
    eligible = (
        [strike for strike in strikes if strike > close]
        if above
        else [strike for strike in reversed(strikes) if strike < close]
    )
    # Compare the decimal rank to the chain depth before converting it to int.
    depth = str(len(eligible))
    if (len(digits), digits) > (len(depth), depth):
        return None
    return eligible[int(digits) - 1]


def observe_entry(parameters: TradeReturnRequest, day: EntryDay) -> EntryObservation | Candidate:
    if day.exclusion is not None:
        return day.exclusion
    ladder = day.ladders[SLOTS.index(parameters.expiry_slot)]
    strike = _strike(ladder.strikes, day.close, parameters.strike_rank, parameters.call_put)
    if strike is None:
        return Candidate(day.date, "rank_unavailable", "insufficient_strike_depth")

    row = ladder.contracts[(strike, parameters.call_put)]
    if day.date >= row.delist_date:
        return Candidate(day.date, "entry_ineligible", "final_trading_day", row.contract_code)
    if row.close is None or not isfinite(row.close) or row.close <= 0:
        return Candidate(day.date, "entry_ineligible", "invalid_entry_close", row.contract_code)
    if row.volume is None or not isfinite(row.volume) or row.volume <= 0:
        return Candidate(day.date, "entry_ineligible", "nonpositive_volume", row.contract_code)
    if not _valid_units(row):
        return Candidate(day.date, "missing_data", "inconsistent_contract_units", row.contract_code)

    moneyness = (strike - day.close) / day.close
    if parameters.call_put == "PUT":
        moneyness = -moneyness
    if not isfinite(moneyness):
        return Candidate(
            day.date, "entry_ineligible", "unrepresentable_moneyness", row.contract_code
        )
    return EntryObservation(
        row.product_code,
        row.underlying_index_code,
        row.contract_code,
        day.date,
        parameters.call_put,
        parameters.expiry_slot,
        parameters.strike_rank,
        row.settlement_month,
        strike,
        row.expiry,
        row.delist_date,
        row.last_exercise_date,
        day.close,
        row.close,
        (row.expiry - day.date).days,
        moneyness,
        row.per_unit,
        row.volume,
    )


def _valid_units(row: OptionsDailyRow) -> bool:
    return row.per_unit == row.opt_multiplier == 100 and row.quote_unit == "指数点"


def evaluate_expiry(
    entry: EntryObservation,
    observation_end: date,
    market: MarketFacts,
    calendar: CalendarFacts,
    settlements: dict[tuple[date, str], OptionsDailyRow],
) -> ExitResult | Candidate:
    day = entry.delist_date
    if day > observation_end:
        return Candidate(
            entry.entry_date,
            "not_expired",
            "after_observation_end",
            entry.contract_code,
            entry=entry,
        )

    problem: str | None = None
    row = settlements.get((day, entry.contract_code))
    if market.product.settlement_readiness != "verified":
        problem = market.product.settlement_readiness
    elif not calendar.days.get(day) or not calendar.covers(entry.entry_date, day):
        problem = "exit_calendar_coverage_insufficient"
    elif row is None:
        problem = f"expiry_options_{market.option_missing.get(day, 'coverage_insufficient')}"
    elif (
        (
            row.product_code,
            row.underlying_index_code,
            row.settlement_month,
            row.strike,
            row.call_put,
            row.expiry,
            row.delist_date,
            row.last_exercise_date,
        )
        != (
            entry.product_code,
            entry.underlying_index_code,
            entry.settlement_month,
            entry.strike,
            entry.call_put,
            day,
            day,
            day,
        )
        or row.exchange != "CFFEX"
        or not _valid_units(row)
        or row.settle is None
        or not isfinite(row.settle)
        or row.settle < 0
    ):
        problem = "invalid_final_settlement"

    if problem is not None:
        return Candidate(
            entry.entry_date, "missing_data", problem, entry.contract_code, entry=entry
        )
    assert row is not None
    return ExitResult(
        day,
        row.settle,
        (day - entry.entry_date).days,
        bisect_right(calendar.open_days, day) - bisect_right(calendar.open_days, entry.entry_date),
    )


def trade_outcome(entry: EntryObservation, exit: ExitResult) -> TradeOutcome:
    pnl = exit.exit_value - entry.entry_premium
    metrics = ReturnMetrics(
        pnl,
        pnl * entry.contract_multiplier,
        pnl / entry.entry_premium,
        pnl / entry.underlying_close,
        entry.entry_premium / entry.underlying_close,
        exit.exit_value / entry.underlying_close,
    )
    if not all(
        isfinite(value)
        for value in (
            metrics.pnl_points,
            metrics.pnl_amount,
            metrics.premium_return,
            metrics.notional_return,
            metrics.premium_cost_rate,
            metrics.exit_value_rate,
        )
    ):
        raise ArithmeticError("Trade return exceeds the numerical representation.")
    return TradeOutcome(entry, exit, metrics)
