"""Reconcile Options data with the exchange's dated official daily XML."""

import argparse
import json
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen
from xml.etree import ElementTree

from source import DAILY, Probe

from data_lake.datasets.tushare_equity_index_options import OptionsDailyRange, create_service
from data_lake.datasets.tushare_equity_index_options._domain import UNDERLYING, absent
from data_lake.datasets.tushare_equity_index_options._source import DAILY_FIELDS
from data_lake.domain import ExecutionFailure
from data_lake.providers.tushare import TushareExecutor
from data_lake.results import OperationError

FIELDS = {
    "open": "openprice",
    "high": "highestprice",
    "low": "lowestprice",
    "close": "closeprice",
    "settle": "settlementprice",
    "volume": "volume",
    "amount": "turnover",
    "open_interest": "openinterest",
}
TUSHARE_FIELDS = {"volume": "vol", "open_interest": "oi"}
SAMPLES = {
    "20191223": ("IO",),
    "20220722": ("MO",),
    "20220818": ("MO",),
    "20220819": ("MO",),
    "20220822": ("MO",),
    "20221219": ("HO",),
    "20221220": ("HO",),
    "20230404": ("MO",),
    "20230406": ("IO", "HO", "MO"),
    "20240927": ("IO", "HO", "MO"),
    "20240930": ("IO", "HO", "MO"),
    "20241008": ("MO",),
    "20261204": ("IO", "HO", "MO"),
}


def number(value):
    return None if absent(value) else Decimal(str(value))


def official(day):
    url = f"http://www.cffex.com.cn/sj/hqsj/rtj/{day[:6]}/{day[6:]}/index.xml"
    with urlopen(url, timeout=15) as response:
        content = response.read(4_000_001)
    if len(content) > 4_000_000:
        raise ValueError("Unexpected exchange response size")
    root = ElementTree.fromstring(content)
    if root.tag != "dailydatas":
        raise ValueError("Unexpected CFFEX XML root")
    selected = defaultdict(dict)
    for row in root.findall("dailydata"):
        if row.findtext("tradingday") != day:
            raise ValueError("CFFEX trading date mismatch")
        product = row.findtext("productid")
        if product not in UNDERLYING:
            continue
        code = row.findtext("instrumentid", "").strip() + ".CFX"
        if code in selected[product] or not code.startswith(product):
            raise ValueError("CFFEX duplicate or invalid contract identity")
        values = {}
        for field, tag in FIELDS.items():
            if row.find(tag) is None:
                raise ValueError(f"CFFEX missing {tag}")
            values[field] = number(row.findtext(tag))
        if values["amount"] is not None:
            values["amount"] /= Decimal(10_000)
        values["expiry"] = row.findtext("expiredate")
        values["pre_settle"] = number(row.findtext("presettlementprice"))
        selected[product][code] = values
    return selected, {"url": url, "sha256": sha256(content).hexdigest()}


def compare(exchange, observed):
    diffs = defaultdict(list)
    for code in sorted(exchange.keys() & observed.keys()):
        for field in FIELDS:
            expected, actual = exchange[code][field], observed[code][field]
            if expected != actual:
                diffs[field].append((code, str(expected), str(actual)))
    return {
        "cffex_contracts": len(exchange),
        "observed_contracts": len(observed),
        "missing": sorted(exchange.keys() - observed.keys()),
        "unexpected": sorted(observed.keys() - exchange.keys()),
        "differences": {
            field: {"count": len(values), "examples": values[:3]} for field, values in diffs.items()
        },
    }


def featured(records, underlying_close):
    if not records:
        return {}
    day = records[0].trade_date
    evidence = {}
    for name, subset in {
        "zero_volume": [r for r in records if not r.volume and not r.amount],
        "listed_today": [r for r in records if r.list_date == day],
        "near_expiry": [r for r in records if 0 < (r.expiry - day).days <= 3],
        "expiry_day": [r for r in records if r.expiry == day],
    }.items():
        if subset:
            evidence[name] = subset[0].contract_code
    calls = [r for r in records if r.call_put == "CALL"]
    if underlying_close is not None and calls:
        expiry = min(r.expiry for r in calls)
        front = [r for r in records if r.expiry == expiry]

        def intrinsic_distance(row):
            distance = underlying_close - row.strike
            return distance if row.call_put == "CALL" else -distance

        evidence["underlying_close"] = underlying_close
        evidence["atm_nearest_strike"] = min(
            front, key=lambda r: abs(r.strike - underlying_close)
        ).contract_code
        evidence["deep_itm"] = max(front, key=intrinsic_distance).contract_code
        evidence["deep_otm"] = min(front, key=intrinsic_distance).contract_code
    return evidence


def run(destination, history_path):
    result = {"days": {}}
    service = create_service()
    samples = dict(SAMPLES)
    if history_path:
        windows = json.loads(history_path.read_text())["windows"]
        for window in windows.values():
            for failure in window.get("ensure", {}).get("failures", []):
                product, day = failure["identity"]
                day = day.replace("-", "")
                samples[day] = tuple(sorted(set(samples.get(day, ()) + (product,))))
    provider = None
    probe = None
    exchange_days = {}

    def get_probe():
        nonlocal provider, probe
        if provider is None:
            provider = TushareExecutor().prepare()
            probe = Probe(provider)
        return probe

    for day, products in sorted(samples.items()):
        target = date(int(day[:4]), int(day[4:6]), int(day[6:]))
        try:
            exchange, provenance = official(day)
        except (OSError, URLError, ElementTree.ParseError, ValueError) as error:
            result["days"][day] = {"cffex_error": type(error).__name__}
            continue
        exchange_days[day] = exchange
        entries = {}
        result["days"][day] = {**provenance, "products": entries}
        raw = None
        for product in products:
            entry = entries[product] = {}
            records = ()
            try:
                view = service.export(OptionsDailyRange((product,), target, target))
                entry["export_complete"] = view.coverage.complete
                records = view.records if view.coverage.complete else ()
            except OperationError as error:
                entry["export_error"] = type(error).__name__
            if records:
                entry["basis"] = "public_export"
                observed = {
                    row.contract_code: {field: number(getattr(row, field)) for field in FIELDS}
                    for row in records
                }
                exchange_expiries = {
                    code: values["expiry"]
                    for code, values in exchange[product].items()
                    if values["expiry"]
                }
                entry["export_expiries_compared"] = len(observed.keys() & exchange_expiries.keys())
                entry["export_expiry_differences"] = [
                    row.contract_code
                    for row in records
                    if row.contract_code in exchange_expiries
                    and exchange_expiries[row.contract_code] != row.expiry.strftime("%Y%m%d")
                ]
            else:
                entry["basis"] = "provider_rows"
                try:
                    if raw is None:
                        raw = get_probe().exhaust(DAILY, fields=DAILY_FIELDS, trade_date=day)
                except (ExecutionFailure, OperationError) as error:
                    entry["source_error"] = type(error).__name__
                    continue
                if any(row.get("trade_date") != day for row in raw):
                    entry["source_error"] = "Tushare trading date mismatch"
                    continue
                raw_product = [row for row in raw if row["ts_code"].startswith(product)]
                entry["source_duplicates"] = [
                    code
                    for code, n in Counter(row["ts_code"] for row in raw_product).items()
                    if n > 1
                ]
                observed = {
                    row["ts_code"]: {
                        field: number(row[TUSHARE_FIELDS.get(field, field)]) for field in FIELDS
                    }
                    for row in raw_product
                }
            if records:
                entry["nullable_prices"] = {
                    field: sum(getattr(row, field) is None for row in records)
                    for field in ("pre_close", "open", "high", "low")
                }
                if day == "20230406" and product == "MO":
                    code = "MO2304-C-6000.CFX"
                    previous = exchange_days.get("20230404", {}).get("MO", {}).get(code)
                    if previous and code in observed:
                        row = next(row for row in records if row.contract_code == code)
                        entry["pre_close_case"] = {
                            "contract": code,
                            "export_pre_close": row.pre_close,
                            "previous_cffex_close": str(previous["close"]),
                            "cffex_trade_date_close": str(exchange[product][code]["close"]),
                        }
                if day == "20221220" and product == "HO":
                    code = "HO2303-P-2800.CFX"
                    if code in observed:
                        row = next(row for row in records if row.contract_code == code)
                        entry["positive_volume_case"] = {
                            "contract": code,
                            **{
                                field: getattr(row, field)
                                for field in (
                                    "open",
                                    "high",
                                    "low",
                                    "close",
                                    "settle",
                                    "volume",
                                    "amount",
                                )
                            },
                        }
            entry.update(compare(exchange[product], observed))
            underlying = None
            if day == "20241008" and product == "MO" and records:
                try:
                    get_probe()
                    reference = provider.call(
                        "index_daily",
                        ts_code=UNDERLYING[product],
                        trade_date=day,
                        fields="ts_code,trade_date,close,pct_chg",
                    )
                    if len(reference) == 1:
                        underlying = float(reference.iloc[0]["close"])
                        entry["index_pct_change"] = float(reference.iloc[0]["pct_chg"])
                except (ExecutionFailure, OperationError) as error:
                    entry["index_reference_error"] = type(error).__name__
            entry["featured"] = featured(records, underlying)
    destination.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--history", type=Path)
    args = parser.parse_args()
    run(args.output, args.history)
