"""Generate synthetic Web fixtures from public Snapshot results and HTTP DTOs.

Run from repository root with .venv/bin/python. Does not touch real caches or Demo.
"""

import sys
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "data_snapshot/tests"))
from calendar_spread_fixtures import DAY, Services  # noqa: E402
from data_snapshot.products import futures_calendar_spread as daily_product  # noqa: E402
from ui_http.products.futures_calendar_spread.schemas import DailyResponse  # noqa: E402


def save(feature, name, result):
    target = ROOT / "ui_web/src/features" / feature / "testing" / f"{name}.json"
    target.write_text(result.model_dump_json() + "\n")


def generate():
    for name, delta in [("daily", 0), ("closed", 1), ("empty", 0), ("excluded", 0)]:
        day = DAY + timedelta(days=delta)
        s = Services(day, day)
        if name == "empty":
            s.set_rows([])
        if name == "excluded":
            s.set_rows(
                [
                    replace(row, close=0.0) if row.contract_code == "IM2410.CFX" else row
                    for row in s.futures.records
                ]
            )
        r = daily_product.query_daily_spreads(s.product, day, calendar_service=s, futures_service=s)
        save(
            "futures_calendar_spread",
            name,
            DailyResponse.model_validate(
                {
                    "case": r.case,
                    "definition_version": r.definition_version,
                    "request": r.request,
                    "day": r.day,
                    "accounting": r.accounting,
                    "source_context": r.source_context,
                }
            ),
        )
