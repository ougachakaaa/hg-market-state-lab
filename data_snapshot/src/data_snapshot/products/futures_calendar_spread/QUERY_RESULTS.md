# Daily Calendar Spread Python results

The [application](APPLICATION.md) returns a frozen, slotted `DailySpreadsResult`
with immutable echoed `DailySpreadsRequest`, single-day `observation_set`,
`source_context`, the index reference and evidence, and the futures–spot collection.
The echoed request retains the exact product/date and
`operation="query_daily_spreads"` under both permissions. Case and definition
identity stay `futures_calendar_spread_v1` and
`futures_calendar_spread_definition_v1`.

`day`, `accounting` and `prepared_inputs` project from the same collection.
`prepared_inputs.futures_export` resolves against both the collection and result.
Evidence remains immutable, complete and tied to the original facts.

`source_context` retains provider, exchange, price field and immutable limitations
including independent exports and limits on freshness and point-in-time metadata.
Read-only mode discloses separately prepared caches. Execution discloses its
permission to prepare incomplete caches through DataLake public services and use
validated complete final Exports, including on a hot cache. Keep the existing
descriptive Close-price disclosures and HTTP evidence boundaries.

## Daily underlying index result

DailySpreadsResult requires
`underlying_index: DailyUnderlyingIndexReference` and `underlying_index_evidence: DailyUnderlyingIndexEvidence`. Both are frozen,
slotted public carriers exported by the Product facade, with tuple-owned sequence
fields. Existing observation_set, prepared_inputs, day and accounting retain their
meaning. Both fields are required, with no fabricated default.

DailyUnderlyingIndexReference contains `index_code: str`, `trade_date: date`,
`close: float | None`, `availability`, `reason_code: str | None` and
`failure_category: str | None`. Exact state combinations and legality belong solely
to [Daily Index Reference](DAILY_INDEX_REFERENCE.md). Identity/date bind to the
request and authority-governed selection; this is separate from PairObservation.

DailyUnderlyingIndexEvidence retains immutable per-dependency attempts with exact
SSE/Index requests, validated preliminary/final typed Exports and normal EnsureResults,
plus safe dependency/operation/reason and original exception association on failure.
Reuse existing acquisition evidence conventions where their types fit; do not insert
Index evidence into shared Calendar/Futures prepared inputs. An unreached dependency
has no attempt; a reached failure keeps its request and preceding validated evidence.
Malformed objects are never retained as validated proof. Evidence is caller-retained
in memory, with no new store, HTTP representation or persistence identity.

Classified reference failure is a successful Daily result with an explicit reference
state. Unknown defects still propagate. Daily source_context retains its shape
and CFFEX core identity and discloses independent SSE/Index snapshots and
acquisition permissions. The reference supplies independent Daily futures–spot
comparisons. Old captured disclosures remain valid.

## Daily futures–spot results

DailySpreadsResult additionally requires `futures_spot_comparisons`, an immutable tuple
of frozen/slotted DailyFuturesSpotComparison carriers under the independent
[financial authority](DAILY_FUTURES_SPOT_COMPARISON.md). Each item contains product_code,
trade_date, slot, futures (the validated original row or None), underlying_index (the
same Daily reference), remaining_days, expiry_stage, signed_spread,
annualized_point_spread, annualized_spread_ratio (nullable floats), outcome, reason,
failure_category and its own definition_version. Source universe and reference evidence,
and safe calculation failure association, remain caller-retained internal evidence.
Open/closed item counts are four/zero, independent of existing six-pair accounting.
Daily source disclosure now distinguishes reference consumption by these independent
comparisons from its exclusion from calendar-spread and historical calculations.

## Price-aware Daily result

The new read-only result echoes product, date, operation and basis. It supplies the two price field identities, ordered day and accounting, selected Futures prices keyed by contract, index reference with `price` and the spot outcomes tied to that reference. Retain source evidence within the Product. Original Daily Results retain the Close carriers.
