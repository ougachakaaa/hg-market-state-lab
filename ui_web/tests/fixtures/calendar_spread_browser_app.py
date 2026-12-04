"""Composed FastAPI/Auth with synthetic public Snapshot inputs; no real market cache."""

import sys
from dataclasses import replace
from pathlib import Path

from data_snapshot.products import futures_calendar_spread as daily_product
from ui_http.app import create_app as composed_app
from ui_http.products.futures_calendar_spread.endpoint import (
    get_daily_execution,
    get_daily_price_query,
    get_daily_query,
    get_history_execution,
    get_history_query,
)

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "data_snapshot/tests"))
from calendar_spread_fixtures import Services  # noqa: E402
from test_calendar_spread_history import HistoryExecutionServices, HistoryExports  # noqa: E402


def daily(code, day):
    services = HistoryExports(code)
    return daily_product.query_daily_spreads(
        code, day, calendar_service=services, futures_service=services, index_service=services,
    )


def priced_services(code):
    services = HistoryExecutionServices(code)
    services.futures_rows = tuple(
        replace(
            row, open=row.close + 1, high=row.close + 4, low=row.close - 4, settle=row.close + 0.5,
        )
        for row in services.futures_rows
    )
    services.index_rows = tuple(
        replace(row, open=row.close + 0.5, high=row.close + 2, low=row.close - 2)
        for row in services.index_rows
    )
    return services


def daily_price(code, day, *, price_basis):
    services = priced_services(code)
    return daily_product.query_daily_spreads_by_price(
        code, day, price_basis=price_basis,
        calendar_service=services, futures_service=services, index_service=services,
    )


def history(code, *, price_basis="close"):
    return priced_services(code).history(code, price_basis=price_basis)


def execute_history(code, *, price_basis, start_date, end_date):
    services = priced_services(code)
    return services.execute(price_basis=price_basis, start_date=start_date, end_date=end_date)


def execute_daily(code, day):
    services = Services(day, day, code)
    return daily_product.execute_daily_spreads(
        code, day, calendar_service=services, futures_service=services,
    )


def create_app():
    app = composed_app()
    app.dependency_overrides[get_daily_query] = lambda: daily
    app.dependency_overrides[get_daily_price_query] = lambda: daily_price
    app.dependency_overrides[get_history_query] = lambda: history
    app.dependency_overrides[get_history_execution] = lambda: execute_history
    app.dependency_overrides[get_daily_execution] = lambda: execute_daily
    return app
