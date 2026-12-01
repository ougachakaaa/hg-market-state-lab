"""Compare daily fields and separately reconcile research prices."""

from dataclasses import asdict
from decimal import localcontext

from .models import STATUSES, MarketFact, Row, Sample, SourceRows, Status
from .normalize import FUTURES_FIELDS, OHLC, Price, field, price

RULE = "exact_decimal_equality"


def _difference(left: Price, right: Price) -> tuple[Status, str | None]:
    if left.value is None or right.value is None:
        return "UNVERIFIED", None
    if left.value == right.value:
        return "MATCH", "0"
    with localcontext() as context:
        # Align the decimal inputs without rounding the reported difference.
        context.prec = max(left.value.adjusted(), right.value.adjusted()) - min(
            left.value.as_tuple().exponent, right.value.as_tuple().exponent
        ) + 2
        return "MISMATCH", str(right.value - left.value)


def compare_field(left: Price, right: Price) -> Row:
    status, difference = _difference(left, right)
    return {
        "status": status,
        "left_raw": left.raw,
        "right_raw": right.raw,
        "left_value": str(left.value) if left.value is not None else None,
        "right_value": str(right.value) if right.value is not None else None,
        "left_issue": left.issue,
        "right_issue": right.issue,
        "difference_right_minus_left": difference,
        "rule": RULE,
    }


def _rollup(statuses) -> Status:
    if "MISMATCH" in statuses:
        return "MISMATCH"
    if "UNVERIFIED" in statuses:
        return "UNVERIFIED"
    return "MATCH"


def compare(
    samples: tuple[Sample, ...],
    original: dict[MarketFact, SourceRows],
    external: dict[MarketFact, SourceRows],
) -> Row:
    fact_statuses = {}
    fact_results = []
    for fact, rows in sorted(original.items()):
        fields = FUTURES_FIELDS if fact.kind == "futures" else OHLC
        prices = {
            name: compare_field(field(rows, name), field(external[fact], name))
            for name in fields
        }
        status = _rollup([result["status"] for result in prices.values()])
        fact_statuses[fact] = status
        fact_results.append({"market_fact": asdict(fact), "status": status, "fields": prices})

    counts = dict.fromkeys(STATUSES, 0)
    sample_results = []
    for sample in samples:
        futures_field = sample.price_type
        index_field = "close" if futures_field == "settle" else futures_field
        associations = {}
        for fact, name, observation_key in (
            (sample.futures, futures_field, "futures_price"),
            (sample.index, index_field, "index_reference_price"),
        ):
            associations[fact.kind] = {
                "market_fact": asdict(fact),
                "field": name,
                **compare_field(
                    price(sample.observation[observation_key]), field(original[fact], name)
                ),
            }
        status = _rollup([
            fact_statuses[sample.futures], fact_statuses[sample.index],
            associations["futures"]["status"], associations["index"]["status"],
        ])
        counts[status] += 1
        sample_results.append({
            "sample": asdict(sample.futures),
            "status": status,
            "association_checks": associations,
        })
    return {
        "rule": RULE,
        "cross_source_operands": ["DataLake", "external"],
        "association_operands": ["research", "DataLake"],
        "market_facts": fact_results,
        "samples": sample_results,
        "summary": {"selected_sample_count": len(samples), "status_counts": counts},
    }
