"""Read target daily facts through published DataLake exports."""

from collections import defaultdict
from dataclasses import asdict

from data_lake import InvalidRequestError, OperationError
from data_lake.datasets import tushare_equity_index_futures as futures_daily
from data_lake.datasets import tushare_index_daily as index_daily

from ..models import MarketFact, Row, SourceRows
from ..query import MarketQueries, date_window


def fetch(queries: MarketQueries, product: str) -> dict[MarketFact, SourceRows]:
    result = {}
    futures = queries.futures
    if futures:
        result.update(_export(futures, product))
    for code, facts in queries.index_by_code.items():
        result.update(_export(facts, code))
    return result


def _export(facts: tuple[MarketFact, ...], code: str) -> dict[MarketFact, SourceRows]:
    kind = facts[0].kind
    start, end = date_window(facts)
    if kind == "futures":
        request = futures_daily.FuturesDailyRange((code,), start, end)
        get_service = futures_daily.create_service
        header = ("tushare_equity_index_futures", "futures_daily", 2)
        scope_field = "product_codes"
        identity_field = "contract_code"
        scope_row_field = "product_code"
    else:
        request = index_daily.IndexDailyRange((code,), start, end)
        get_service = index_daily.create_service
        header = ("tushare_index_daily", "index_daily", 1)
        scope_field = "index_codes"
        identity_field = scope_row_field = "index_code"

    provenance = {
        "source": "Tushare via DataLake",
        "dataset": header[0],
        "view": header[1],
        "export_schema_version": header[2],
        "query": asdict(request),
    }
    try:
        view = get_service().export(request)
    except (OperationError, InvalidRequestError) as exc:
        return {
            fact: SourceRows(provenance, issue=f"export_failed:{type(exc).__name__}")
            for fact in facts
        }

    coverage = view.coverage
    provenance["coverage"] = asdict(coverage)
    unit_counts = (
        coverage.successful_units, coverage.missing_units,
        coverage.pending_units, coverage.failed_units,
    )
    if (
        (view.dataset, view.view, view.export_schema_version) != header
        or tuple(getattr(view.scope, scope_field, ())) != (code,)
        or (view.window.start_date, view.window.end_date) != (start, end)
        or min(unit_counts) < 0
        or sum(unit_counts) != coverage.requested_units
        or coverage.complete != (coverage.successful_units == coverage.requested_units)
        or (kind == "index" and len(view.records) != coverage.successful_units)
    ):
        return {fact: SourceRows(provenance, issue="invalid_export_envelope") for fact in facts}

    target = set(facts)
    rows_by_fact: dict[MarketFact, list[Row]] = defaultdict(list)
    identity_issues = set()
    for row in view.records:
        fact = MarketFact(kind, getattr(row, identity_field), row.trade_date)
        if fact not in target:
            continue
        rows_by_fact[fact].append(asdict(row))
        if getattr(row, scope_row_field) != code or (kind == "futures" and row.exchange != "CFFEX"):
            identity_issues.add(fact)
    return {
        fact: SourceRows(
            provenance,
            tuple(rows_by_fact[fact]),
            "record_identity_unconfirmed" if fact in identity_issues else None,
        )
        for fact in facts
    }
