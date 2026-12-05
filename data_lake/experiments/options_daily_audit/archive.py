"""Reconcile Options product history against official monthly contract-day archives."""

import argparse
import csv
import json
import re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import date
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import Path
from urllib.request import urlopen
from zipfile import BadZipFile, ZipFile

from data_lake.datasets.tushare_equity_index_options import OptionsDailyRange
from data_lake.datasets.tushare_equity_index_options import create_service as create_options_service
from data_lake.datasets.tushare_equity_index_options._domain import LISTING_DATES, UNDERLYING
from data_lake.datasets.tushare_equity_index_options._source import DailySource
from data_lake.datasets.tushare_trade_calendar import TradeCalendarRange, create_service
from data_lake.domain import ExecutionFailure
from data_lake.providers.tushare import TushareExecutor
from data_lake.results import OperationError

MAX_SIZE = 8_000_000


def months(start, end):
    current = start.replace(day=1)
    while current <= end:
        yield current.strftime("%Y%m")
        current = date(current.year + (current.month == 12), current.month % 12 + 1, 1)


def read_month(content, month, product):
    results = {}
    contract_code = re.compile(rf"{product}[0-9]{{2}}(?:0[1-9]|1[0-2])-[CP]-[0-9]+(?:\.[0-9]+)?")
    with ZipFile(BytesIO(content)) as archive:
        for member in archive.infolist():
            match = re.fullmatch(r"([0-9]{8})_1\.csv", member.filename)
            if match is None or not match[1].startswith(month):
                continue
            day = date.fromisoformat(match[1]).isoformat()
            if day in results or member.file_size > MAX_SIZE:
                raise ValueError("Duplicate or oversized CFFEX daily file")
            table = csv.DictReader(StringIO(archive.read(member).decode("gb18030")))
            if "合约代码" not in (table.fieldnames or ()):
                raise ValueError("Missing CFFEX contract column")
            codes = set()
            for row in table:
                code = row["合约代码"].strip()
                prefix = re.match(r"^[A-Z]+", code)
                if not prefix or prefix[0] != product:
                    continue
                if not contract_code.fullmatch(code):
                    raise ValueError("Malformed CFFEX option contract")
                code += ".CFX"
                if code in codes:
                    raise ValueError("Duplicate CFFEX contract")
                codes.add(code)
            results[day] = codes
    if not results:
        raise ValueError("No dated daily files in CFFEX archive")
    return results


def get_month(month, cache, product, required_days):
    url = f"http://www.cffex.com.cn/sj/historysj/{month}/zip/{month}.zip"
    path = cache / f"{month}.zip"
    best = {}
    origin = {"url": url}
    try:
        content = path.read_bytes()
        best = read_month(content, month, product)
    except (OSError, ValueError, BadZipFile) as error:
        failure = type(error).__name__
    else:
        origin["sha256"] = sha256(content).hexdigest()
        if required_days <= best.keys():
            return month, best, origin
    for _ in range(2):
        try:
            with urlopen(url, timeout=25) as response:
                content = response.read(MAX_SIZE + 1)
            if len(content) > MAX_SIZE:
                raise ValueError("Unexpected archive size")
            daily = read_month(content, month, product)
        except (OSError, ValueError, BadZipFile) as error:
            failure = type(error).__name__
        else:
            if not required_days <= daily.keys():
                failure = "ArchiveMissingRequiredDays"
                if len(required_days & daily.keys()) > len(required_days & best.keys()):
                    best = daily
                    origin["sha256"] = sha256(content).hexdigest()
                continue
            temporary = path.with_suffix(".zip.part")
            temporary.write_bytes(content)
            temporary.replace(path)
            return month, daily, {"url": url, "sha256": sha256(content).hexdigest()}
    return month, best, {**origin, "error": failure}


def compare_export(product, start, end, actual, open_days):
    view = create_options_service().export(OptionsDailyRange((product,), start, end))
    return reconcile_export(view, product, actual, open_days)


def reconcile_export(view, product, actual, open_days):
    observed = defaultdict(set)
    for row in view.records:
        observed[row.trade_date.isoformat()].add(row.contract_code)
    mismatches = {}
    for day in sorted(observed.keys() | actual.keys()):
        exported, exchange = observed.get(day, set()), actual.get(day, set())
        if exported != exchange:
            mismatches[day] = {
                "export_only": sorted(exported - exchange),
                "exchange_only": sorted(exchange - exported),
            }
    empty_after_listing = sorted(
        day for day in open_days - observed.keys() if day >= LISTING_DATES[product]
    )
    return {
        "export_coverage": asdict(view.coverage),
        "missing_export_contract_days": sum(
            len(codes - observed.get(day, set())) for day, codes in actual.items()
        ),
        "unexpected_export_contract_days": sum(
            len(codes - actual.get(day, set())) for day, codes in observed.items()
        ),
        "compared_export_days": len(observed.keys() & actual.keys()),
        "export_record_count": len(view.records),
        "exchange_days_absent_in_export": sorted(actual.keys() - observed.keys()),
        "export_days_absent_in_exchange": sorted(observed.keys() - actual.keys()),
        "unique_export_keys": sum(map(len, observed.values())),
        "duplicate_export_keys": len(view.records) - sum(map(len, observed.values())),
        "export_mismatches": mismatches,
        "post_listing_days_without_export": empty_after_listing,
        "empty_success_days_after_listing": empty_after_listing if view.coverage.complete else [],
    }


def run(product, start, end, cache, output, *, validate_export=False):
    cache.mkdir(parents=True, exist_ok=True)
    calendar = create_service().export(TradeCalendarRange("CFFEX", start, end))
    if not calendar.coverage.complete:
        raise ValueError("Run the formal Options history audit to prepare Calendar first")
    open_days = {row.cal_date.isoformat() for row in calendar.records if row.is_open}
    required_by_month = defaultdict(set)
    for day in open_days:
        required_by_month[day[:7].replace("-", "")].add(day)
    actual = {}
    provenance = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for month, daily, origin in pool.map(
            lambda m: get_month(m, cache, product, required_by_month.get(m, set())),
            months(start, end),
        ):
            print(f"CFFEX {month}: {len(daily)} files, {origin.get('error', 'read')}", flush=True)
            actual.update(
                {
                    day: codes
                    for day, codes in daily.items()
                    if start.isoformat() <= day <= end.isoformat()
                }
            )
            provenance[month] = origin

    rates = {day: len(actual[day]) for day in sorted(open_days & actual.keys())}
    union = set().union(*(actual[day] for day in rates))
    try:
        catalog_evidence = compare_catalog(product, start, end, actual, open_days, union)
    except (ExecutionFailure, OperationError) as error:
        catalog_evidence = {"catalog_error": str(error)}
    export_evidence = {}
    if validate_export:
        try:
            export_evidence = compare_export(product, start, end, actual, open_days)
        except OperationError as error:
            export_evidence = {"export_error": str(error)}
    missing_days = sorted(open_days - actual.keys())
    unexpected_days = sorted(actual.keys() - open_days)
    if validate_export:
        export_evidence["reconciliation_passed"] = (
            not any(origin.get("error") for origin in provenance.values())
            and not missing_days
            and not unexpected_days
            and not any(
                catalog_evidence.get(key)
                for key in (
                    "catalog_error",
                    "mismatches",
                    "catalog_only_contracts",
                    "exchange_only_contracts",
                )
            )
            and export_evidence.get("export_coverage", {}).get("complete", False)
            and not any(
                export_evidence.get(key)
                for key in (
                    "export_mismatches",
                    "duplicate_export_keys",
                    "post_listing_days_without_export",
                )
            )
        )
    output.write_text(
        json.dumps(
            {
                "product": product,
                "start": str(start),
                "end": str(end),
                "months": provenance,
                "calendar_open_days": len(open_days),
                "compared_days": len(rates),
                "exchange_record_count": sum(rates.values()),
                "exchange_distinct_contracts": len(union),
                "missing_exchange_days": missing_days,
                "unexpected_exchange_days": unexpected_days,
                **catalog_evidence,
                "daily_counts": rates,
                **export_evidence,
            },
            indent=2,
        )
        + "\n"
    )


def compare_catalog(product, start, end, actual, open_days, union):
    source = DailySource(TushareExecutor().prepare())
    source._load_catalog({product})
    if product in source.product_errors:
        raise source.product_errors[product]
    assert source.catalog is not None
    catalog = source.catalog[product]
    mismatches = {}
    for day in sorted(open_days | actual.keys()):
        expected = {
            code
            for code, meta in catalog.items()
            if meta["list_date"] <= day <= meta["delist_date"]
        }
        observed = actual.get(day, set())
        if expected != observed:
            mismatches[day] = {
                "catalog_only": sorted(expected - observed),
                "exchange_only": sorted(observed - expected),
            }
    eligible = {
        code
        for code, meta in catalog.items()
        if meta["list_date"] <= end.isoformat() and meta["delist_date"] >= start.isoformat()
    }
    return {
        "catalog_distinct_in_window": len(eligible),
        "catalog_only_contracts": sorted(eligible - union),
        "exchange_only_contracts": sorted(union - eligible),
        "mismatches": mismatches,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--product", choices=sorted(UNDERLYING), default="MO")
    parser.add_argument("--start", type=date.fromisoformat, required=True)
    parser.add_argument("--end", type=date.fromisoformat, required=True)
    parser.add_argument("--cache-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--compare-export", action="store_true")
    args = parser.parse_args()
    run(
        args.product,
        args.start,
        args.end,
        args.cache_dir,
        args.output,
        validate_export=args.compare_export,
    )
