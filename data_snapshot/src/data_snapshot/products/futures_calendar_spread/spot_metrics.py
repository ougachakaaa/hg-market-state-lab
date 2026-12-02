"""Pure financial operations shared by Daily and historical futures–spot reads."""

from datetime import date
from math import isfinite, log


def remaining_contract_days(delist_date: date, trade_date: date) -> int:
    days = (delist_date - trade_date).days
    if days < 0:
        raise ValueError("Negative remaining contract life")
    return days


def _finite(value: float) -> float:
    if not isfinite(value):
        raise ArithmeticError("Nonfinite futures–spot intermediate")
    return value


def calculate_spot_metrics(
    futures_close: float, underlying_close: float, dte: int,
) -> tuple[float, float | None, float | None]:
    """Calculate Daily metrics for validated positive closes and nonnegative DTE."""
    spread = _finite(futures_close - underlying_close)
    if dte == 0:
        return spread, None, None
    point = _finite(_finite(spread * 365) / dte)
    price_ratio = _finite(futures_close / underlying_close)
    ratio = _finite(_finite(365 * _finite(log(price_ratio))) / dte)
    return spread, point, ratio
