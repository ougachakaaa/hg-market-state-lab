# Historical Calendar Spread Observation population

The [V1 case](ARCHITECTURE.md) constructs its historical collection from
[DataSnapshot Pair-day facts](../../../../data_snapshot/src/data_snapshot/products/futures_calendar_spread/PAIR_DAYS.md). The historical window
retains each natural date and all outcomes, in upstream order, with complete
candidate accounting. The samples and current-day separation follow
[Relative Value](RELATIVE_VALUE.md).

The V1 facade retains `construct_observations(prepared_inputs)` and its
immutable `CalendarSpreadObservationSet` and accounting contract. Construction
delegates to the published DataSnapshot operation and adapts its collection and
failures. It reuses the Product's immutable `CalendarSpreadDay`, `OutcomeAccounting`
and `PairDayResult` values. The V1 facade exposes the latter as `PairDayObservation`. Every
observation retains its original contract rows, upstream pair outcomes, metrics,
expiry stage, universe evidence, identity and definition. The collection retains
the original prepared inputs. Its flattened `observations` preserve date and
pair order, and the local `prepared_inputs.futures_export` reference resolves to
the exact retained Export. No continuous-contract series, PnL, acquisition or
Statistics work is part of this projection.

The existing `ObservationConstructionError` retains category, stage, dependency,
reason, prepared inputs and applicable date/Slots from classified upstream
construction failures. No partial success is exposed.
