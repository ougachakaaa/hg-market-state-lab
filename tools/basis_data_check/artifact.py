"""Construct and atomically replace the latest complete Tool artifact."""

import json
import os
from dataclasses import asdict
from datetime import date
from decimal import Decimal
from math import isfinite
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
import pandas as pd

from .models import STATUSES, CheckError, MarketFact, Row, Selection, SourceRows

LATEST = Path(__file__).resolve().parent / "output" / "latest.json"


def build(
    selection: Selection,
    original: dict[MarketFact, SourceRows],
    external: dict[MarketFact, SourceRows],
    comparison: Row,
) -> Row:
    summary = comparison["summary"]
    results = comparison["samples"]
    expected = [asdict(sample.futures) for sample in selection.samples]
    identities = {sample.futures for sample in selection.samples}
    counts = dict.fromkeys(STATUSES, 0)
    for result in results:
        if result["status"] not in counts:
            raise CheckError("Artifact contains an invalid sample status.")
        counts[result["status"]] += 1
    if (
        len(expected) != len(identities)
        or expected != [result["sample"] for result in results]
        or len(expected) != summary["selected_sample_count"]
        or counts != summary["status_counts"]
    ):
        raise CheckError("Artifact sample or status counts do not reconcile.")

    return {
        "parameters": selection.parameters,
        "selected_samples": [asdict(sample) for sample in selection.samples],
        "original_data": _records(original),
        "external_data": _records(external),
        "comparison": comparison,
    }


def _records(source: dict[MarketFact, SourceRows]) -> list[Row]:
    return [
        {"market_fact": asdict(fact), **asdict(rows), "issue": rows.record_issue}
        for fact, rows in sorted(source.items())
    ]


def _json_value(value):
    if value is pd.NA:
        return "<NA>"
    if isinstance(value, np.datetime64 | np.timedelta64):
        return str(value)
    if isinstance(value, pd.Timedelta):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, float) and not isfinite(value):
        # Keep the pre-normalization spelling as evidence in strict JSON.
        return str(value)
    if isinstance(value, np.floating) and not isinstance(value, float):
        return str(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, dict):
        return {key: _json_value(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [_json_value(item) for item in value]
    return value


def replace_latest(payload: Row, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n", prefix=".latest-",
            suffix=".tmp", dir=path.parent, delete=False,
        ) as handle:
            temporary = Path(handle.name)
            json.dump(_json_value(payload), handle, ensure_ascii=False, allow_nan=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
