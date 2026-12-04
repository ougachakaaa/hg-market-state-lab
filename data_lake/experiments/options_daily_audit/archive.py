"""Check the MO catalog lifecycle against official monthly contract-day archives."""

import argparse
import csv
import json
import re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import Path
from urllib.request import urlopen
from zipfile import BadZipFile, ZipFile

from source import BASIC, Probe

from data_lake.datasets.tushare_equity_index_options import OptionsDailyRange
from data_lake.datasets.tushare_equity_index_options import create_service as create_options_service
from data_lake.datasets.tushare_equity_index_options._domain import reconcile_catalog
from data_lake.datasets.tushare_equity_index_options._source import BASIC_FIELDS
from data_lake.datasets.tushare_trade_calendar import TradeCalendarRange, create_service
from data_lake.providers.tushare import TushareExecutor

MO_CODE = re.compile(r"MO\d{4}-[CP]-\d+(?:\.\d+)?")
MAX_SIZE = 8_000_000


def months(start, end):
    current = start.replace(day=1)
    while current <= end:
        yield current.strftime("%Y%m")
        current = date(current.year + (current.month == 12), current.month % 12 + 1, 1)


def read_month(content, month):
    results = {}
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
                if not MO_CODE.fullmatch(code):
                    continue
                code += ".CFX"
                if code in codes:
                    raise ValueError("Duplicate CFFEX contract")
                codes.add(code)
            results[day] = codes
    if not results:
        raise ValueError("No dated daily files in CFFEX archive")
    return results


def get_month(month, cache):
    url = f"http://www.cffex.com.cn/sj/historysj/{month}/zip/{month}.zip"
    path = cache / f"{month}.zip"
    if path.exists():
        content = path.read_bytes()
        return (
            month,
            read_month(content, month),
            {"url": url, "sha256": sha256(content).hexdigest()},
        )
    for _ in range(2):
        try:
            with urlopen(url, timeout=25) as response:
                content = response.read(MAX_SIZE + 1)
            if len(content) > MAX_SIZE:
                raise ValueError("Unexpected archive size")
            daily = read_month(content, month)
        except (OSError, ValueError, BadZipFile) as error:
            failure = type(error).__name__
        else:
            temporary = path.with_suffix(".zip.part")
            temporary.write_bytes(content)
            temporary.replace(path)
            return month, daily, {"url": url, "sha256": sha256(content).hexdigest()}
    return month, {}, {"url": url, "error": failure}


def compare_export(start, end, actual):
    view = create_options_service().export(OptionsDailyRange(("MO",), start, end))
    observed = defaultdict(set)
    for row in view.records:
        observed[row.trade_date.isoformat()].add(row.contract_code)
    mismatches = {}
    for day in sorted(observed.keys() & actual.keys()):
        if observed[day] != actual[day]:
            mismatches[day] = {
                "export_only": sorted(observed[day] - actual[day]),
                "exchange_only": sorted(actual[day] - observed[day]),
            }
    return {
        "compared_export_days": len(observed.keys() & actual.keys()),
        "export_record_count": len(view.records),
        "exchange_days_absent_in_export": sorted(actual.keys() - observed.keys()),
        "export_days_absent_in_exchange": sorted(observed.keys() - actual.keys()),
        "duplicate_export_keys": len(view.records) - sum(map(len, observed.values())),
        "export_mismatches": mismatches,
    }


def run(start, end, cache, output, *, validate_export=False):
    cache.mkdir(parents=True, exist_ok=True)
    calendar = create_service().export(TradeCalendarRange("CFFEX", start, end))
    if not calendar.coverage.complete:
        raise ValueError("Run the formal Options history audit to prepare Calendar first")
    open_days = {row.cal_date.isoformat() for row in calendar.records if row.is_open}
    actual = {}
    provenance = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for month, daily, origin in pool.map(lambda m: get_month(m, cache), months(start, end)):
            print(f"CFFEX {month}: {len(daily)} files, {origin.get('error', 'read')}", flush=True)
            actual.update(
                {
                    day: codes
                    for day, codes in daily.items()
                    if start.isoformat() <= day <= end.isoformat()
                }
            )
            provenance[month] = origin

    probe = Probe(TushareExecutor().prepare())
    raw = probe.exhaust(BASIC, fields=BASIC_FIELDS)
    catalog, errors = reconcile_catalog(raw)
    if "MO" in errors:
        raise errors["MO"]
    mo = {m["contract_code"]: m for m in catalog if m["product_code"] == "MO"}
    rates = {}
    mismatches = {}
    for day in sorted(open_days & actual.keys()):
        expected = {
            code for code, meta in mo.items() if meta["list_date"] <= day <= meta["delist_date"]
        }
        observed = actual[day]
        rates[day] = len(observed)
        if expected != observed:
            mismatches[day] = {
                "catalog_only": sorted(expected - observed),
                "exchange_only": sorted(observed - expected),
            }
    union = set().union(*(actual[day] for day in rates))
    eligible = {
        code
        for code, meta in mo.items()
        if meta["list_date"] <= end.isoformat() and meta["delist_date"] >= start.isoformat()
    }
    export_evidence = compare_export(start, end, actual) if validate_export else {}
    output.write_text(
        json.dumps(
            {
                "start": str(start),
                "end": str(end),
                "months": provenance,
                "calendar_open_days": len(open_days),
                "compared_days": len(rates),
                "exchange_record_count": sum(rates.values()),
                "exchange_distinct_contracts": len(union),
                "catalog_distinct_in_window": len(eligible),
                "missing_exchange_days": sorted(open_days - actual.keys()),
                "unexpected_exchange_days": sorted(actual.keys() - open_days),
                "catalog_only_contracts": sorted(eligible - union),
                "exchange_only_contracts": sorted(union - eligible),
                "mismatches": mismatches,
                "daily_counts": rates,
                **export_evidence,
            },
            indent=2,
        )
        + "\n"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=date.fromisoformat, required=True)
    parser.add_argument("--end", type=date.fromisoformat, required=True)
    parser.add_argument("--cache-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--compare-export", action="store_true")
    args = parser.parse_args()
    run(args.start, args.end, args.cache_dir, args.output, validate_export=args.compare_export)
