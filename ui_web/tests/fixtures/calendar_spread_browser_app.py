"""Composed FastAPI/Auth with synthetic public Snapshot inputs; no real market cache."""

import sys
from pathlib import Path

from data_snapshot.products import futures_calendar_spread as daily_product
from ui_http.app import create_app as composed_app
from ui_http.products.futures_calendar_spread.endpoint import (
    get_daily_execution,
    get_daily_query,
    get_history_query,
)

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "data_snapshot/tests"))
from calendar_spread_fixtures import Services  # noqa: E402
from test_calendar_spread_history import HistoryExports  # noqa: E402


def daily(code, day):
    services = HistoryExports(code)
    return daily_product.query_daily_spreads(
        code, day, calendar_service=services, futures_service=services, index_service=services,
    )


def execute_daily(code, day):
    services = Services(day, day, code)
    return daily_product.execute_daily_spreads(
        code, day, calendar_service=services, futures_service=services,
    )


def create_app():
    app = composed_app()
    app.dependency_overrides[get_daily_query] = lambda: daily
    app.dependency_overrides[get_history_query] = lambda: lambda code: HistoryExports(code).history(code)
    app.dependency_overrides[get_daily_execution] = lambda: execute_daily
    return app
