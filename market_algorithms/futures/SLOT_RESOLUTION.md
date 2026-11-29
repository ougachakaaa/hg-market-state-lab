# CFFEX equity-index futures Slot Resolution

This contract owns public single-day resolution for IF, IH, IC and IM. DataLake
owns its published [metadata](../../data_lake/datasets/tushare_equity_index_futures/FACTS.md)
and [active-universe proof](../../data_lake/datasets/tushare_equity_index_futures/CONTRACT_UNIVERSE.md).
Callers establish completeness and prepare inputs before invoking the algorithm.

## Identity and evidence

Immutable `contract_code` identifies a real ordinary CFFEX contract; its day fact
has natural identity `(contract_code, trade_date)`. Product, continuous/main
series and relative Slot are not real contracts. Validate the public product,
underlying, delivery_month and lifecycle association; do not infer expiry from a
code, delivery month or a third-Friday formula.

For product p and CFFEX open date d, use only the proven complete active set:

```text
active(p, d) = contracts in the complete producer basis with
              product_code == p and list_date <= d <= delist_date
```

DataLake consumers prepare this set from metadata attached to a complete
successful product-day export. A complete Export proves its successful
rows exactly represent that day's expected set; arbitrary available quote rows
do not. The pure resolver receives metadata, product/date and completeness
evidence, not prices. Missing prices in a resolver fixture cannot alter mapping.
Never union metadata across days to reconstruct an unknown day's catalog; each
day retains the producer's successful historical basis.

## Relative roles

| Public Slot | Optional internal spelling | Meaning |
| --- | --- | --- |
| M0 | FRONT | First active delivery month |
| M1 | NEXT | Next active delivery month, consecutive to M0 |
| Q1 | QUARTER_1 | First subsequent quarter month not occupied by M0/M1 |
| Q2 | QUARTER_2 | Second subsequent quarter month not occupied by M0/M1 |

Public order is M0, M1, Q1, Q2. Internal spellings are exact aliases, not another
business vocabulary. M0 means the front valid month: after its expiry it need
not equal the natural month containing d. This resolves the informal “当月” term.

For a nonempty set, require exactly four ordinary contracts in four unique
delivery months. Sort validated YYYYMM maturity facts; the first two months must
be consecutive, including December→January. The last two must be the first two
March/June/September/December months strictly after M1. A quarter month already
occupied by either near month is consumed once and cannot also hold Q1/Q2.
Do not truncate additional contracts, deduplicate a month, skip an absent expected
month or promote a later quote to repair the structure. An irregular/ambiguous
nonempty set fails Slot resolution with product, date, metadata and reason.

A proven empty active set yields all four Slots Not Applicable (`no_active_contract`),
not four missing-price observations. A missing completeness proof fails daily resolution.

The expiry day includes the expiring contract. On the next open date its role follows
the actual active set. Active months `[202611, 202612, 202703, 202706]` resolve in that
order. A subsequent proven set `[202612, 202701, 202703, 202706]` moves December into
M0. In `[202603, 202604, 202606, 202609]`, March occupies M0 and June occupies Q1.

## Python boundary and evidence handoff

`market_algorithms.futures` publishes `Slot`, `SLOTS`, `ContractMetadata`,
`DailyUniverseEvidence`, `DailySlotResolution`, `SlotMapping` and
`SlotResolutionError`. `resolve_daily_slots(product_code, trade_date, contracts, *, evidence)`
returns a `DailySlotResolution`. Carriers are frozen dataclasses with ordered tuples.

`ContractMetadata` contains exactly `contract_code`, `product_code`,
`underlying_index_code`, `delivery_month`, `list_date` and `delist_date`. The caller
supplies the complete active metadata for the trading date. The resolver rejects
inactive entries, malformed ordinary identities (including the canonical `.CFX`
suffix), product or underlying conflicts, invalid delivery months and duplicate
codes or months.

`DailyUniverseEvidence` binds product, date, `complete=True`, the exact unique active
contract codes and a nonempty `source_export_ref`. This is the caller's handoff
of already validated producer evidence. The reference and flag alone do not
authenticate completeness. DataLake consumers validate and retain the complete
final Export under their own input contract, then use its product-day membership.
The resolver checks the handoff and the exact membership of the supplied metadata.

The result holds product/date, four `SlotMapping` entries in public order and the
evidence. Each mapping carries the Slot, real metadata or `None`, the evidence,
and either `resolved` with no reason or `not_applicable` with `no_active_contract`.
`SlotResolutionError` retains category, product/date, reason, supplied metadata and
evidence. Invalid inputs fail the entire call.

## Shared expiry-month sequence

`expected_slot_months(front_year, front_month)` accepts integer year and month in
the ranges 1–9999 and 1–12 and returns four `(year, month)` pairs in public Slot order.
It uses calendar months, including year rollover. Invalid arguments raise `ValueError`.
Single-day resolution and callers with their own preparation contracts use this sequence.
Those callers validate and sort actual maturities, check agreement with the sequence, and
own contract identities, completeness, empty-set handling and product failure classification.
