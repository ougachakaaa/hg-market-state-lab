"""Normalize source dates and comparable prices without imputation."""

import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import NamedTuple

import numpy as np
import pandas as pd

from .models import SourceRows

OHLC = ("open", "high", "low", "close")
FUTURES_FIELDS = (*OHLC, "settle")

DATE_TEXT = re.compile(r"(?:[0-9]{8}|[0-9]{4}-[0-9]{2}-[0-9]{2})")


class Price(NamedTuple):
    raw: object
    value: Decimal | None
    issue: str | None


def trade_date(raw: object) -> date | None:
    if type(raw) is date:
        return raw
    if type(raw) is str and DATE_TEXT.fullmatch(raw):
        try:
            return date.fromisoformat(raw)
        except ValueError:
            return None
    return None


def price(raw: object) -> Price:
    if raw is None or raw is pd.NA or raw is pd.NaT:
        return Price(raw, None, "missing_price")
    if isinstance(raw, np.datetime64 | np.timedelta64):
        return Price(raw, None, "missing_price" if np.isnat(raw) else "invalid_price")
    if type(raw) not in (int, float, str, Decimal) and not isinstance(
        raw, np.integer | np.floating
    ):
        return Price(raw, None, "invalid_price")
    try:
        value = Decimal(str(raw))
    except InvalidOperation:
        return Price(raw, None, "invalid_price")
    if not value.is_finite():
        return Price(raw, None, "nonfinite_price")
    return Price(raw, value, None)


def field(rows: SourceRows, name: str) -> Price:
    issue = rows.record_issue
    if issue is not None:
        return Price(None, None, issue)
    field_names = rows.provenance.get("price_fields", {})
    return price(rows.records[0].get(field_names.get(name, name)))
