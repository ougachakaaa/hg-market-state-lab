"""Fetch CFFEX, Eastmoney and CSI target rows via the pinned AKShare release."""

import re
from collections import defaultdict
from datetime import UTC, datetime
from importlib import import_module

from ..models import MarketFact, Row, SourceRows
from ..normalize import trade_date
from ..query import MarketQueries, date_window

CFFEX_CODE = re.compile(r"(IF|IH|IC|IM)[0-9]{4}\.CFX")
EASTMONEY_SYMBOLS = {
    "000300.SH": "sh000300",
    "000016.SH": "sh000016",
    "000905.SH": "csi000905",
}
CSI_SYMBOL = "000852"
CSI_FIELDS = {"open": "开盘", "high": "最高", "low": "最低", "close": "收盘"}


def fetch(queries: MarketQueries) -> dict[MarketFact, SourceRows]:
    if not queries.futures_by_date and not queries.index_by_code:
        return {}
    try:
        api = import_module("akshare")
    except ImportError:
        api = None

    result = {}
    for day, facts in queries.futures_by_date.items():
        provenance = _provenance(
            "China Financial Futures Exchange (CFFEX)",
            "futures_hist_daily_cffex",
            {"date": day.strftime("%Y%m%d")},
        )
        mapped = {
            fact: fact.code.removesuffix(".CFX")
            for fact in facts if CFFEX_CODE.fullmatch(fact.code)
        }
        for fact in facts:
            if fact not in mapped:
                result[fact] = SourceRows(provenance, issue="unsupported_contract_code")
        if not mapped:
            continue

        rows, issue = _request(api, provenance)
        for fact, symbol in mapped.items():
            relevant = [
                row for row in rows
                if row.get("symbol") == symbol
                or (
                    (not isinstance(row.get("symbol"), str) or not row["symbol"])
                    and trade_date(row.get("date")) == fact.trade_date
                )
            ]
            exact = [
                row for row in relevant
                if row.get("symbol") == symbol and row.get("variety") == symbol[:-4]
                and trade_date(row.get("date")) == fact.trade_date
            ]
            identity_issue = "record_identity_unconfirmed" if len(exact) != len(relevant) else None
            result[fact] = SourceRows(provenance, tuple(relevant), issue or identity_issue)

    for code, facts in queries.index_by_code.items():
        result.update(_index(api, code, facts))
    return result


def _index(api, code: str, facts: tuple[MarketFact, ...]) -> dict[MarketFact, SourceRows]:
    if code == "000852.SH":
        source, interface = "China Securities Index (CSI)", "index_hist_csindex"
        symbol, date_field = CSI_SYMBOL, "日期"
    elif code in EASTMONEY_SYMBOLS:
        source, interface = "Eastmoney", "index_zh_daily_em"
        symbol, date_field = EASTMONEY_SYMBOLS[code], "date"
    else:
        return {
            fact: SourceRows({"access_library": "AKShare"}, issue="unsupported_index_code")
            for fact in facts
        }

    start, end = date_window(facts)
    provenance = _provenance(source, interface, {
        "symbol": symbol, "start_date": start.strftime("%Y%m%d"),
        "end_date": end.strftime("%Y%m%d"),
    })
    csi = interface == "index_hist_csindex"
    if csi:
        provenance["price_fields"] = CSI_FIELDS
    rows, issue = _request(api, provenance)

    target_dates = {fact.trade_date for fact in facts}
    candidates = defaultdict(list)
    invalid_dates = []
    for row in rows:
        day = trade_date(row.get(date_field))
        if day in target_dates:
            candidates[day].append(row)
        elif day is None:
            invalid_dates.append(row)

    result = {}
    for fact in facts:
        relevant = candidates[fact.trade_date] or invalid_dates
        invalid = (
            not candidates[fact.trade_date] and bool(invalid_dates)
        ) or (csi and any(row.get("指数代码") != symbol for row in relevant))
        result[fact] = SourceRows(
            provenance,
            tuple(relevant),
            issue or ("record_identity_unconfirmed" if invalid else None),
        )
    return result


def _provenance(source: str, interface: str, query: Row) -> Row:
    return {"source": source, "access_library": "AKShare", "interface": interface, "query": query}


def _request(api, provenance: Row) -> tuple[list[Row], str | None]:
    if api is None:
        return [], "akshare_unavailable:install_root_optional_group"
    provenance["access_library_version"] = api.__version__
    try:
        # Upstream exceptions may include request details. Store only the error type.
        frame = getattr(api, provenance["interface"])(**provenance["query"])
        return frame.to_dict(orient="records"), None
    except Exception as exc:
        return [], f"source_request_failed:{type(exc).__name__}"
    finally:
        provenance["retrieved_at"] = datetime.now(UTC).isoformat(timespec="seconds")
