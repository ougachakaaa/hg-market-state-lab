"""Input and evidence shared by the Basis Data Check pipeline."""

from dataclasses import dataclass
from datetime import date
from math import isfinite
from typing import Literal

type Row = dict[str, object]
type Status = Literal["MATCH", "MISMATCH", "UNVERIFIED"]

STATUSES: tuple[Status, ...] = ("MATCH", "MISMATCH", "UNVERIFIED")


class CheckError(Exception):
    """A diagnostic safe to show in the tool's execution summary."""


@dataclass(frozen=True, slots=True)
class Parameters:
    product: str | None = None
    price_type: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    min_dte: int | None = None
    max_dte: int | None = None
    below_pct: float | None = None
    above_pct: float | None = None

    def threshold_ratios(self) -> tuple[float | None, float | None]:
        below, above = self.below_pct, self.above_pct
        if below is None and above is None:
            raise CheckError("Provide --below-pct, --above-pct, or both.")
        for value in (below, above):
            if value is not None and (type(value) not in (int, float) or not isfinite(value)):
                raise CheckError("Thresholds must be finite numbers.")
        if below is not None and above is not None and below >= above:
            raise CheckError("--below-pct must be strictly less than --above-pct.")
        return (
            below / 100 if below is not None else None,
            above / 100 if above is not None else None,
        )


@dataclass(frozen=True, order=True, slots=True)
class MarketFact:
    kind: Literal["futures", "index"]
    code: str
    trade_date: date


@dataclass(frozen=True, slots=True)
class Sample:
    observation: Row
    price_type: str
    futures: MarketFact
    index: MarketFact


@dataclass(frozen=True, slots=True)
class Selection:
    product: str
    parameters: Row
    samples: tuple[Sample, ...]


@dataclass(frozen=True, slots=True)
class SourceRows:
    """Relevant pre-normalization rows, with a reason when identity is unusable."""

    provenance: Row
    records: tuple[Row, ...] = ()
    issue: str | None = None

    @property
    def record_issue(self) -> str | None:
        if self.issue is not None:
            return self.issue
        if len(self.records) > 1:
            return "duplicate_records"
        if not self.records:
            return "missing_record"
        return None
