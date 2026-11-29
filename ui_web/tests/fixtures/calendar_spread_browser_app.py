"""Composed FastAPI/Auth with synthetic public Research inputs; no real market cache."""

import sys
from pathlib import Path

from data_snapshot.products import futures_calendar_spread as daily_product
from market_research.descriptive.cases import futures_calendar_spread as case
from ui_http.app import create_app as composed_app
from ui_http.products.calendar_spread_relative_value.endpoint import get_historical_query
from ui_http.products.futures_calendar_spread.endpoint import get_daily_execution, get_daily_query

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "data_snapshot/tests"))
from calendar_spread_fixtures import Services  # noqa: E402


def daily(code, day):
    services = Services(day, day, code)
    return daily_product.query_daily_spreads(
        code, day, calendar_service=services, futures_service=services
    )


def execute_daily(code, day):
    services = Services(day, day, code)
    return daily_product.execute_daily_spreads(
        code, day, calendar_service=services, futures_service=services,
    )


def history(code, start, end, **kwargs):
    services = Services(start, end, code)
    return case.execute_historical_relative_value(
        code, start, end, calendar_service=services, futures_service=services, **kwargs
    )


def create_app():
    app = composed_app()
    app.dependency_overrides[get_daily_query] = lambda: daily
    app.dependency_overrides[get_daily_execution] = lambda: execute_daily
    app.dependency_overrides[get_historical_query] = lambda: history
    return app
