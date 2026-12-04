"""Measure the formal Options public service and summarize its validated exports."""

import argparse
import json
import logging
import platform
import subprocess
from collections import Counter, defaultdict
from contextlib import ExitStack
from dataclasses import asdict
from datetime import date
from pathlib import Path
from statistics import median
from threading import Event, Thread
from time import perf_counter
from unittest.mock import patch

from data_lake._runtime import database_path
from data_lake.adapters.outbound.sqlite import Repository
from data_lake.datasets.tushare_equity_index_options import (
    OptionsDailyExport,
    OptionsDailyRange,
    OptionsDailyService,
    _composition,
    _domain,
    _service,
    _source,
    create_service,
)
from data_lake.datasets.tushare_trade_calendar import _service as calendar_service
from data_lake.results import OperationError

HERE = Path(__file__).resolve().parent
DATASET = "tushare_equity_index_options"
DB = HERE.parents[1] / "datasets" / DATASET / "data" / f"{DATASET}.sqlite3"
MO_FIRST = date(2022, 7, 22)


class Measurements(logging.Handler):
    def __init__(self):
        super().__init__(logging.DEBUG)
        self.totals = defaultdict(Counter)

    def emit(self, record):
        if record.name != "data_lake.providers.tushare._executor":
            return
        event = record.msg.split()[0]
        if event not in {"request_start", "request_complete", "request_failed"}:
            return
        endpoint = record.args[0]
        metrics = self.totals[endpoint]
        metrics[event] += 1
        if event == "request_start":
            metrics["wait_seconds"] += record.args[-1]
        else:
            metrics["provider_seconds"] += record.args[-1]
        if event == "request_complete" and isinstance(record.args[1], int):
            metrics["response_rows"] += record.args[1]

    def measure(self, scope, name):
        original = getattr(scope, name)

        def timed(*args, **kwargs):
            if scope is Repository and args[0].dataset != DATASET:
                return original(*args, **kwargs)
            started = perf_counter()
            metrics = self.totals[name]
            metrics["calls"] += 1
            try:
                result = original(*args, **kwargs)
                if name == "succeed":
                    metrics["records"] += result
                elif name == "normalize_daily":
                    metrics["records"] += len(result.records)
                elif name == "__call__":
                    metrics["records"] += len(args[2].records)
                return result
            finally:
                metrics["seconds"] += perf_counter() - started

        return patch.object(scope, name, timed)


def rss_bytes():
    path = Path("/proc/self/status")
    if path.exists():
        for line in path.read_text().splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) * 1024
    return None


def attempt(operation, request, measurements):
    measurements.totals.clear()
    started = perf_counter()
    stop = Event()
    rss = []
    monitor = None
    if operation.__name__ == "export" and (baseline := rss_bytes()) is not None:
        rss.append(baseline)

        def sample():
            while not stop.wait(0.02):
                rss.append(rss_bytes())

        monitor = Thread(target=sample, daemon=True)
        monitor.start()
    try:
        result = operation(request)
        outcome = {}
    except OperationError as error:
        result = None
        outcome = {"operation_error": type(error).__name__, "reason": str(error)}
    finally:
        elapsed = perf_counter() - started
        if monitor is not None:
            stop.set()
            monitor.join()
            rss.append(rss_bytes())
    outcome.update(seconds=elapsed, measurements=dict(measurements.totals))
    if rss:
        outcome.update(sampled_peak_rss_bytes=max(rss), start_rss_bytes=rss[0])
    return result, outcome


def summarize(view):
    counts = Counter((row.product_code, row.trade_date) for row in view.records)
    by_product = defaultdict(dict)
    for (product, trade_date), count in counts.items():
        by_product[product][str(trade_date)] = count
    zero_units = view.coverage.successful_units - len(counts)
    distribution = [*counts.values(), *([0] * zero_units)]
    return {
        "coverage": asdict(view.coverage),
        "export_schema_version": view.export_schema_version,
        "records": len(view.records),
        "coverage_pct": (
            100 * view.coverage.successful_units / view.coverage.requested_units
            if view.coverage.requested_units
            else 100
        ),
        "nonempty_product_days": len(counts),
        "zero_record_product_days": zero_units,
        "min_contracts": min(distribution, default=None),
        "median_contracts": median(distribution) if distribution else None,
        "max_contracts": max(distribution, default=None),
        "daily_contracts": by_product,
    }


def consumer_checks(view: OptionsDailyExport, service: OptionsDailyService):
    if not view.records:
        return {}
    contract, _ = Counter(row.contract_code for row in view.records).most_common(1)[0]
    expiry, _ = Counter(row.expiry for row in view.records).most_common(1)[0]
    series = [row for row in view.records if row.contract_code == contract]
    expiry_panel = [row for row in view.records if row.expiry == expiry]
    day = max(row.trade_date for row in view.records)
    expected = tuple(row for row in view.records if row.trade_date == day)
    day_view = service.export(OptionsDailyRange(view.scope.product_codes, day, day))
    strike, leg = expected[0].strike, expected[0].call_put
    selected = [row for row in expected if row.strike == strike and row.call_put == leg]
    settle_only = sum(row.open is None and row.settle is not None for row in view.records)
    settle_sample = next((row for row in view.records if row.open is None and row.pre_settle), None)
    settle_return = settle_sample.settle / settle_sample.pre_settle - 1 if settle_sample else None
    opens = sum(row.open is not None for row in view.records)
    previous_closes = sum(row.pre_close is not None for row in view.records)
    return {
        "single_day": str(day),
        "single_day_records": len(expected),
        "single_day_export_matches": day_view.coverage.complete and day_view.records == expected,
        "contract": contract,
        "contract_rows": len(series),
        "contract_start": str(series[0].trade_date),
        "contract_end": str(series[-1].trade_date),
        "expiry": str(expiry),
        "expiry_rows": len(expiry_panel),
        "expiry_days": len({row.trade_date for row in expiry_panel}),
        "strike": strike,
        "call_put": leg,
        "strike_and_leg_rows": len(selected),
        "settle_available_with_missing_open": settle_only,
        "settle_return_sample": settle_return,
        "settle_return_sample_contract": settle_sample.contract_code if settle_sample else None,
        "open_available": opens,
        "pre_close_available": previous_closes,
        "unique_panel_keys": len({(row.trade_date, row.contract_code) for row in view.records}),
    }


def windows(last_day):
    yield "smoke", "MO", MO_FIRST, MO_FIRST
    yield "listing_expiry", "MO", MO_FIRST, date(2022, 8, 19)
    yield "first_month", "MO", MO_FIRST, date(2022, 8, 22)
    yield "year_2023", "MO", date(2023, 1, 1), date(2023, 12, 31)
    yield "full_mo", "MO", MO_FIRST, last_day
    yield "io_listing", "IO", date(2019, 12, 23), date(2019, 12, 27)
    yield "ho_listing", "HO", date(2022, 12, 19), date(2022, 12, 23)
    yield "io_mature", "IO", date(2024, 9, 27), date(2024, 9, 30)
    yield "ho_mature", "HO", date(2024, 9, 27), date(2024, 9, 30)


def isolated_service(root):
    root.mkdir(parents=False, exist_ok=False)
    calendar_id = "tushare_trade_calendar"
    calendar = calendar_service._create_service(
        Repository(database_path(calendar_id, root), calendar_id, "tushare"),
        calendar_service.prepare_source,
    )
    path = database_path(DATASET, root)
    service = _service._create_service(
        Repository(path, DATASET, "tushare"), calendar, _composition.prepare_source
    )
    return service, path


def run(last_day, destination, selected=None, isolated_root=None, *, export_only=False):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logger = logging.getLogger("data_lake.providers.tushare._executor")
    metrics = Measurements()
    logger.setLevel(logging.DEBUG)
    logger.addHandler(metrics)
    logger.propagate = False
    service, database = (
        isolated_service(isolated_root) if isolated_root is not None else (create_service(), DB)
    )
    stages = tuple(windows(last_day)) if selected is None else (selected,)
    batch = {
        "environment": {
            "git": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
            "python": platform.python_version(),
            "platform": platform.platform(),
            "latest_target": str(last_day),
            "storage": "isolated" if isolated_root else "canonical",
        },
        "windows": {},
    }

    def checkpoint():
        with destination.open("w") as output:
            json.dump(batch, output, default=str, indent=2)

    with ExitStack() as stack:
        stack.enter_context(metrics.measure(_source, "normalize_daily"))
        stack.enter_context(metrics.measure(_domain.CompletenessChecker, "__call__"))
        stack.enter_context(metrics.measure(Repository, "succeed"))
        for name, product, start, end in stages:
            if end > last_day:
                continue
            print(f"{name} {product} {start} through {end}", flush=True)
            request = OptionsDailyRange((product,), start, end)
            window = {"product": product, "start": str(start), "end": str(end)}
            batch["windows"][name] = window
            if not export_only:
                initial, stats = attempt(service.coverage, request, metrics)
                window["initial_coverage"] = {**stats, **(asdict(initial) if initial else {})}
                ensured, stats = attempt(service.ensure, request, metrics)
                window["ensure"] = {**stats, **(asdict(ensured) if ensured else {})}
            window["sqlite_main_bytes"] = database.stat().st_size if database.exists() else 0
            checkpoint()
            view, stats = attempt(service.export, request, metrics)
            window["export"] = {**stats, **(summarize(view) if view else {})}
            final, stats = attempt(service.coverage, request, metrics)
            window["coverage"] = {**stats, **(asdict(final) if final else {})}
            if view is not None and final is not None:
                window["coverage_agrees"] = view.coverage == final
            if end == last_day and view is not None:
                try:
                    window["consumer"] = consumer_checks(view, service)
                except OperationError as error:
                    window["consumer"] = {
                        "operation_error": type(error).__name__,
                        "reason": str(error),
                    }
            if (
                not export_only
                and name in {"full_mo", "explicit"}
                and view
                and view.coverage.complete
                and view.coverage == final
            ):
                del view
                warm, stats = attempt(service.ensure, request, metrics)
                window["warm_ensure"] = {**stats, **(asdict(warm) if warm else {})}
            checkpoint()
            print(
                f"{name}: export={window['export'].get('records')} "
                f"coverage={window['coverage'].get('successful_units')}/"
                f"{window['coverage'].get('requested_units')}",
                flush=True,
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--last-day", type=date.fromisoformat, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--window", nargs=3, metavar=("PRODUCT", "START", "END"))
    parser.add_argument("--isolated-root", type=Path, help="new directory for both Dataset caches")
    parser.add_argument("--export-only", action="store_true", help="fresh-process read benchmark")
    args = parser.parse_args()
    selected = None
    if args.window:
        product, start, end = args.window
        selected = ("explicit", product, date.fromisoformat(start), date.fromisoformat(end))
        OptionsDailyRange((product,), selected[2], selected[3])
        if selected[3] > args.last_day:
            parser.error("window ends after --last-day")
    run(args.last_day, args.output, selected, args.isolated_root, export_only=args.export_only)
