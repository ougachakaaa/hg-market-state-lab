"""Financial calculations shared by the Case entry points."""

from datetime import date
from math import isfinite
from typing import Protocol

from data_lake.datasets.tushare_equity_index_options import OptionsDailyRow

from .models import ReturnMetrics


class InstrumentIdentity(Protocol):
    @property
    def product_code(self) -> str: ...
    @property
    def underlying_index_code(self) -> str: ...
    @property
    def settlement_month(self) -> str: ...
    @property
    def strike(self) -> float: ...
    @property
    def call_put(self) -> str: ...
    @property
    def expiry(self) -> date: ...
    @property
    def delist_date(self) -> date: ...
    @property
    def last_exercise_date(self) -> date: ...


def valid_units(row: OptionsDailyRow) -> bool:
    return row.per_unit == row.opt_multiplier == 100 and row.quote_unit == "指数点"


def same_instrument(row: OptionsDailyRow, entry: InstrumentIdentity) -> bool:
    return (
        row.exchange == "CFFEX"
        and row.product_code == entry.product_code
        and row.underlying_index_code == entry.underlying_index_code
        and row.settlement_month == entry.settlement_month
        and row.strike == entry.strike
        and row.call_put == entry.call_put
        and row.expiry == entry.expiry
        and row.delist_date == entry.delist_date
        and row.last_exercise_date == entry.last_exercise_date
    )


def final_settlement(row: OptionsDailyRow, entry: InstrumentIdentity, day: date) -> float | None:
    if (
        row.expiry == row.delist_date == row.last_exercise_date == day
        and same_instrument(row, entry)
        and valid_units(row)
        and row.settle is not None
        and isfinite(row.settle)
        and row.settle >= 0
    ):
        return row.settle
    return None


def return_metrics(
    entry_price: float, exit_value: float, underlying_close: float, multiplier: float
) -> ReturnMetrics:
    pnl = exit_value - entry_price
    metrics = ReturnMetrics(
        pnl,
        pnl * multiplier,
        pnl / entry_price,
        pnl / underlying_close,
        entry_price / underlying_close,
        exit_value / underlying_close,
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
    return metrics
