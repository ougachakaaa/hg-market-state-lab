"""Run from the repository root with python -m tools.basis_data_check.main."""

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from market_research_v2.studies.futures_basis.annualized_basis_distribution import (
    AnnualizedBasisDistributionError,
)

from . import artifact, compare, query
from .models import CheckError, Parameters, Row
from .result_adapters import annualized_basis_distribution
from .source_adapters import akshare, data_lake


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise CheckError(message)


def _parameters(argv: list[str] | None) -> Parameters:
    parser = _Parser(description="Check the daily market prices behind selected basis samples.")
    parser.add_argument("--product", help="Case product. Default: IM.")
    parser.add_argument("--price-type", help="Case price type. Default: close.")
    parser.add_argument("--start-date", type=date.fromisoformat, metavar="YYYY-MM-DD")
    parser.add_argument("--end-date", type=date.fromisoformat, metavar="YYYY-MM-DD")
    parser.add_argument("--min-dte", type=int)
    parser.add_argument("--max-dte", type=int)
    parser.add_argument("--below-pct", type=float, help="Strict lower-tail threshold in percent.")
    parser.add_argument("--above-pct", type=float, help="Strict upper-tail threshold in percent.")
    parameters = Parameters(**vars(parser.parse_args(argv)))
    parameters.threshold_ratios()
    return parameters


def main(argv: list[str] | None = None, *, path: Path = artifact.LATEST) -> int:
    stage = "parameters"
    try:
        parameters = _parameters(argv)
        stage = "case_selection"
        selection = annualized_basis_distribution.select(parameters)
        stage = "query"
        queries = query.plan(selection.samples)
        stage = "data_lake"
        original = data_lake.fetch(queries, selection.product)
        stage = "external_data"
        external = akshare.fetch(queries)
        stage = "comparison"
        comparison = compare.compare(selection.samples, original, external)
        stage = "artifact"
        payload = artifact.build(selection, original, external, comparison)
        window = selection.parameters["effective_window"]
        summary: Row = {
            "status": "completed",
            "effective_window": {key: value.isoformat() for key, value in window.items()},
            "original_sample_count": selection.parameters["original_sample_count"],
            **comparison["summary"],
            "artifact": str(path),
        }
        artifact.replace_latest(payload, path)
    except (Exception, KeyboardInterrupt) as exc:
        error: Row = {
            "status": "failed",
            "stage": stage,
            "error": type(exc).__name__,
            "artifact": str(path),
            "artifact_note": "Any existing latest artifact belongs to a prior complete execution.",
        }
        if isinstance(exc, AnnualizedBasisDistributionError):
            error["error"] = exc.kind
            error["detail"] = exc.detail
            if exc.stage is not None:
                error["case_stage"] = exc.stage
        elif isinstance(exc, CheckError):
            error["detail"] = str(exc)
        print(json.dumps(error, ensure_ascii=False), file=sys.stderr)
        return 130 if isinstance(exc, KeyboardInterrupt) else 1

    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
