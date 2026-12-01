"""Plan deduplicated market facts and source request groups."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date

from .models import MarketFact, Sample


@dataclass(frozen=True, slots=True)
class MarketQueries:
    futures_by_date: dict[date, tuple[MarketFact, ...]]
    index_by_code: dict[str, tuple[MarketFact, ...]]

    @property
    def futures(self) -> tuple[MarketFact, ...]:
        return tuple(fact for group in self.futures_by_date.values() for fact in group)

    @property
    def indices(self) -> tuple[MarketFact, ...]:
        return tuple(fact for group in self.index_by_code.values() for fact in group)


def plan(samples: tuple[Sample, ...]) -> MarketQueries:
    by_date = defaultdict(list)
    by_index = defaultdict(list)
    for fact in sorted({sample.futures for sample in samples}):
        by_date[fact.trade_date].append(fact)
    for fact in sorted({sample.index for sample in samples}):
        by_index[fact.code].append(fact)
    return MarketQueries(
        {day: tuple(by_date[day]) for day in sorted(by_date)},
        {code: tuple(facts) for code, facts in by_index.items()},
    )


def date_window(facts: tuple[MarketFact, ...]) -> tuple[date, date]:
    dates = [fact.trade_date for fact in facts]
    return min(dates), max(dates)
