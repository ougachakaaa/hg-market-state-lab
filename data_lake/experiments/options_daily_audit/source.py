"""Probe the formal Tushare Provider without touching any Dataset cache."""

import argparse
import json
import math
from collections import Counter, defaultdict
from datetime import date
from hashlib import sha256
from pathlib import Path
from time import perf_counter

from data_lake.datasets.tushare_equity_index_options._domain import (
    UNDERLYING,
    absent,
    daily,
    reconcile_catalog,
)
from data_lake.datasets.tushare_equity_index_options._source import BASIC_FIELDS, DAILY_FIELDS, rows
from data_lake.domain import ExecutionFailure
from data_lake.providers.tushare import TushareExecutor
from data_lake.results import OperationError

BASIC = "opt_basic"
DAILY = "opt_daily"
SAMPLES = (
    "20191223",
    "20220722",
    "20220818",
    "20220819",
    "20220822",
    "20221219",
    "20230404",
    "20230406",
    "20240927",
    "20240930",
    "20241008",
    "20261125",
    "20261201",
)


def identify(row):
    return row.get("trade_date"), row.get("ts_code")


def counts(records):
    return Counter(identify(row) for row in records)


def difference(left, right):
    a, b = counts(left), counts(right)
    return {
        "left_only_or_extra": sorted((str(key), num) for key, num in (a - b).items()),
        "right_only_or_extra": sorted((str(key), num) for key, num in (b - a).items()),
    }


class Probe:
    def __init__(self, executor):
        self.executor = executor
        self.requests = []

    def page(self, endpoint, *, offset, limit, **params):
        entry = dict(endpoint=endpoint, offset=offset, limit=limit, **params)
        entry.pop("fields")
        self.requests.append(entry)
        started = perf_counter()
        try:
            result = rows(
                self.executor.call(endpoint, exchange="CFFEX", offset=offset, limit=limit, **params)
            )
        except ExecutionFailure as error:
            entry["error"] = error.reason
            raise
        finally:
            entry["seconds"] = perf_counter() - started
        entry["rows"] = len(result)
        return result

    def exhaust(self, endpoint, *, limit=4000, **params):
        result = []
        signatures = set()
        for _ in range(100):
            page = self.page(endpoint, offset=len(result), limit=limit, **params)
            if not page:
                return result
            signature = sha256(repr(page).encode()).digest()
            if signature in signatures:
                raise ExecutionFailure("Repeated source page", "pagination")
            signatures.add(signature)
            result.extend(page)
        raise ExecutionFailure("Audit page bound reached", "pagination")

    def overlap(self, endpoint, **params):
        first = self.page(endpoint, offset=0, limit=11, **params)
        shifted = self.page(endpoint, offset=7, limit=11, **params)
        combined = self.page(endpoint, offset=0, limit=18, **params)
        return {
            "sizes": [len(first), len(shifted), len(combined)],
            "first_agrees": [identify(row) for row in first]
            == [identify(row) for row in combined[:11]],
            "shifted_agrees": [identify(row) for row in shifted]
            == [identify(row) for row in combined[7:]],
        }


def catalog_stats(raw, catalog, latest):
    raw_by_code = {row["ts_code"]: row for row in raw}
    stats = {}
    for product in UNDERLYING:
        selected = [m for m in catalog if m["product_code"] == product]
        years = defaultdict(Counter)
        ticks = Counter()
        prices = []
        for meta in selected:
            row = raw_by_code[meta["contract_code"]]
            year = years[meta["list_date"][:4]]
            year["contracts"] += 1
            for field in ("min_price_chg", "list_price"):
                value = row.get(field)
                if absent(value):
                    year[f"{field}_missing"] += 1
                    continue
                try:
                    parsed = float(value)
                except (ValueError, TypeError):
                    year[f"{field}_invalid"] += 1
                    continue
                if (
                    not math.isfinite(parsed)
                    or parsed < 0
                    or (field == "min_price_chg" and parsed == 0)
                ):
                    year[f"{field}_invalid"] += 1
                    continue
                if field == "min_price_chg":
                    ticks[str(value)] += 1
                else:
                    prices.append(parsed)
                    if parsed == 0:
                        year["list_price_zero"] += 1
        stats[product] = {
            "contracts": len(selected),
            "first_list_date": min((m["list_date"] for m in selected), default=None),
            "first_delist_date": min((m["delist_date"] for m in selected), default=None),
            "latest_delist_date": max((m["delist_date"] for m in selected), default=None),
            "already_delisted": sum(m["delist_date"] < latest.isoformat() for m in selected),
            "future_list_date": sum(m["list_date"] > latest.isoformat() for m in selected),
            "expiry_differs_from_delist": sum(m["expiry"] != m["delist_date"] for m in selected),
            "tick_sizes": ticks,
            "list_price_range": [min(prices), max(prices)] if prices else None,
            "by_listing_year": years,
        }
    return stats


def audit_day(day, records, catalog):
    result = {}
    target = date.fromisoformat(day)
    for product in UNDERLYING:
        meta_by_code = {m["contract_code"]: m for m in catalog if m["product_code"] == product}
        expected = {
            code
            for code, meta in meta_by_code.items()
            if meta["list_date"] <= target.isoformat() <= meta["delist_date"]
        }
        observed = [row for row in records if str(row.get("ts_code")).startswith(product)]
        counts_by_code = Counter(row["ts_code"] for row in observed)
        invalid = {}
        facts = Counter()
        for row in observed:
            code = row["ts_code"]
            if code not in expected:
                continue
            meta = meta_by_code[code]
            first_day = meta["list_date"] == target.isoformat()
            expiry_day = meta["expiry"] == target.isoformat()
            if first_day:
                facts["listing_rows"] += 1
            if expiry_day:
                facts["expiry_rows"] += 1
            if row["vol"] == 0 and row["amount"] == 0:
                facts["zero_trade_rows"] += 1
            for field in DAILY_FIELDS.split(","):
                if field not in row or absent(row[field]):
                    facts[f"{field}_missing"] += 1
                    if first_day:
                        facts[f"{field}_missing_on_listing"] += 1
            try:
                daily(row, meta, target)
            except ExecutionFailure as error:
                invalid[code] = {
                    "reason": error.reason,
                    "list_date": meta["list_date"],
                    "delist_date": meta["delist_date"],
                    "facts": {
                        field: None if absent(row.get(field)) else str(row[field])
                        for field in ("pre_close", "open", "high", "low", "close", "vol", "amount")
                    },
                }
        result[product] = dict(
            expected=len(expected),
            observed=len(observed),
            missing=sorted(expected - counts_by_code.keys()),
            unexpected=sorted(counts_by_code.keys() - expected),
            duplicates=sorted(code for code, count in counts_by_code.items() if count > 1),
            invalid_daily=invalid,
            **facts,
        )
    return result


def run(latest, destination, extra_days):
    result = {}

    def save():
        with destination.open("w") as output:
            json.dump(result, output, indent=2)

    try:
        probe = Probe(TushareExecutor().prepare())
    except OperationError as error:
        result["operation_error"] = type(error).__name__
        result["reason"] = str(error)
        save()
        return
    result["requests"] = probe.requests

    def check(label, fn, *args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except ExecutionFailure as error:
            result.setdefault("errors", {})[label] = error.reason
            return None
        finally:
            save()

    fields = BASIC_FIELDS + ",min_price_chg,list_price"
    result["metadata_overlap"] = check("metadata_overlap", probe.overlap, BASIC, fields=fields)
    raw = check("metadata", probe.exhaust, BASIC, fields=fields)
    catalog = []
    if raw is not None:
        reconciled = check("metadata_validation", reconcile_catalog, raw)
        if reconciled is not None:
            catalog, errors = reconciled
            result["metadata_validation"] = {key: error.reason for key, error in errors.items()}
        result["metadata_stats"] = catalog_stats(raw, catalog, latest)
        result["metadata_duplicates"] = [
            code for (_, code), count in counts(raw).items() if count > 1
        ]
        result["metadata_partitions"] = {}
        for product, underlying in UNDERLYING.items():
            alternate = check(
                product, probe.exhaust, BASIC, limit=1500, fields=fields, opt_code=f"OP{underlying}"
            )
            if alternate is not None:
                expected = [row for row in raw if row.get("opt_code") == f"OP{underlying}"]
                result["metadata_partitions"][product] = difference(expected, alternate)
    dates = tuple(sorted(set(SAMPLES + (latest.strftime("%Y%m%d"),) + extra_days)))
    result["daily_overlap"] = check(
        "daily_overlap", probe.overlap, DAILY, fields=DAILY_FIELDS, trade_date=dates[-1]
    )
    result["dates"] = {}
    single_days = {}
    for day in dates:
        single = check(day, probe.exhaust, DAILY, fields=DAILY_FIELDS, trade_date=day)
        if single is not None:
            single_days[day] = single
            result["dates"][day] = audit_day(day, single, catalog)
    result["batches"] = {}
    for selected in (
        ("20220818", "20220819", "20220822"),
        ("20240927", "20240930", "20241008"),
        ("20261125", "20261201", "20261204"),
    ):
        if not all(day in single_days for day in selected):
            continue
        start, _, end = selected
        if not all(day in single_days for day in selected):
            continue
        label = f"{start}-{end}"
        combined = check(
            label, probe.exhaust, DAILY, fields=DAILY_FIELDS, start_date=start, end_date=end
        )
        if combined is not None:
            selected_rows = [row for row in combined if row["trade_date"] in selected]
            baseline = [row for day in selected for row in single_days[day]]
            result["batches"][label] = dict(
                dates=Counter(row["trade_date"] for row in combined),
                records=len(combined),
                extra_transport_rows=len(combined) - len(selected_rows),
                **difference(baseline, selected_rows),
            )
    save()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--last-day", type=date.fromisoformat, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--extra-day", action="append", default=[], help="YYYYMMDD")
    args = parser.parse_args()
    run(args.last_day, args.output, tuple(args.extra_day))
