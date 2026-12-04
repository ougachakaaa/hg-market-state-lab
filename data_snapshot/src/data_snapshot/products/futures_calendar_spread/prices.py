"""Price selection from validated Futures and Index daily source facts."""

from dataclasses import dataclass
from typing import Literal, get_args

from data_lake.datasets.tushare_equity_index_futures import FuturesDailyRow
from data_lake.datasets.tushare_index_daily import IndexDailyRow

IndexPriceField = Literal["open", "close", "high", "low"]
PriceBasis = Literal["open", "close", "high", "low", "settle"]


@dataclass(frozen=True, slots=True)
class PriceSelection:
    futures_field: PriceBasis
    index_field: IndexPriceField

    def futures(self, row: FuturesDailyRow) -> float:
        return getattr(row, self.futures_field)

    def index(self, row: IndexDailyRow) -> float:
        return getattr(row, self.index_field)


def select_prices(price_basis: PriceBasis) -> PriceSelection:
    if type(price_basis) is not str or price_basis not in get_args(PriceBasis):
        raise ValueError("Expected open/close/high/low/settle")
    return PriceSelection(price_basis, "close" if price_basis == "settle" else price_basis)
