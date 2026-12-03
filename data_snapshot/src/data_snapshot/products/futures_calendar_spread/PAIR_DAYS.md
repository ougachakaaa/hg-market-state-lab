# Calendar Spread Pair-day construction

The [Product](ARCHITECTURE.md) owns construction and outcomes. [Inputs](INPUTS.md)
owns the market fact proof. Financial arithmetic follows the
[Market Algorithms calculation](../../../../../market_algorithms/futures/CALENDAR_SPREAD.md).

## Products and ordered pairs

Products are the canonical IF, IH, IC and IM. Resolve each day's real M0/M1/Q1/Q2
identities through the existing [Slot Resolution contract](../../../../../market_algorithms/futures/SLOT_RESOLUTION.md).
Public pair order is:

```text
M0/M1, M0/Q1, M0/Q2, M1/Q1, M1/Q2, Q1/Q2
```

Each pair has exactly one near and one far Slot in that order, never a reversed
duplicate. Real contract identity, delivery month and last trading date come from
validated public metadata. Do not infer expiry from contract codes, a month label,
a third-Friday formula or last delivery date.

The default Close construction uses two validated same-day Close values for each pair. Compute
`near_dte_days = (near.delist_date - trade_date).days` using exact date-only values
and the real last trading date. Zero DTE is legal and allows all three
calendar-spread metrics when the inter-contract gap is positive. No settlement,
previous Close, continuous contract, date fallback or multiplier conversion.

## Candidate identity and accounting

One Pair-day candidate is
`(futures_calendar_spread_v1, product_code, trade_date, near_slot, far_slot)`.
The construction domain is complete CFFEX open dates × the six ordered pairs, in
date then public pair order. Each pair/day appears exactly once. Request identity
is separate from retained actual inputs. A changed real mapping does not change
the Slot-pair identity or imply a return across the change.

Each candidate retains both real contract codes and metadata, same-date Close
values, delta_days, near_dte_days, expiry_stage, three metric values/units when
valid, outcome/reason and links to its prepared input and Slot evidence. A real
contract change is exposed through those identities; do not splice adjusted
continuous prices or interpret a level change as PnL.

## Outcomes and legality

| Outcome | Meaning |
| --- | --- |
| `valid` | Both contracts resolve, required prices are strictly positive, and all three finite financial values are computed |
| `not_applicable` / `no_active_contract` | Producer proves an empty active universe; both Slots have the resolver's explicit absence |
| `excluded` / `nonpositive_close` | Resolved pair has one or both finite Close values <=0; retain the offending facts and identities |

No metric value is fabricated for non-valid candidates; absent values are null,
never zero. All three metrics use the same valid candidate population. Input
integrity, missing required rows, invalid Slot structure, same-contract pair,
nonpositive delta_days or negative near_dte_days fail explicitly, not as a normal
business exclusion. Valid-input numerical failures fail construction with pair/date
context and obtained evidence; no partial collection is advertised as success.

For each successful collection:

```text
candidate_count = 6 * number_of_CFFEX_open_dates
candidate_count = valid_count + not_applicable_count + excluded_count
```

An entirely closed window has zero candidates and retains the closed calendar days.
Daily query on a closed date returns day status `closed` with reason
`non_trading_day` and no pair rows. It never rolls the request to an earlier date. On an open date with a proven
empty universe it returns all six not-applicable candidates. These are distinct
from incomplete or unavailable inputs.

## Expiry stage

Using the actual near contract's last trading date:

| near_dte_days | expiry_stage |
| --- | --- |
| 0–7 inclusive | `0_7` |
| 8–21 inclusive | `8_21` |
| 22 or more | `22_plus` |

Classify each candidate on its own date and actual near contract, including
after Slot transitions. Natural days include weekends and holidays. Do not use
remaining trading sessions, pair spacing, delivery date or evaluation-day stage
to relabel historical candidates. An absent contract has no stage.

## Shared Python construction

`construct_spread_days(prepared_inputs)` validates the retained association and
returns a frozen, slotted `CalendarSpreadDays` with `prepared_inputs`,
`days: tuple[CalendarSpreadDay, ...]`, `accounting: OutcomeAccounting` and the
existing case and definition identities. Flattened `observations` preserve date
and pair order. The `CalendarSpreadDay.observations` tuple contains the neutral
`PairDayResult` carriers. Open days retain their `DailySlotResolution`; closed days
have reason `non_trading_day`, no resolution and no pairs. Pairs retain both full
Futures rows or explicit absence, public Slot universe evidence and the named
Market Algorithms result or null. The local reference
`prepared_inputs.futures_export` identifies the retained exact Export. Validate
spacing and lifecycle before applying the nonpositive-price exclusion.

The operation is pure. `SpreadDayConstructionError` retains stage
`observation_construction`, category, dependency, safe reason, prepared inputs and
applicable date/Slots. Bad retained evidence, illegal pair identity or spacing and
algorithm input rejection are `input_contract_error`. Public resolver rejection is
`slot_resolution_error`. Arithmetic failure is `calculation_failure`. Retain
known causes and propagate unexpected defects. Construction returns no partial
success.

## Price-aware Daily construction

Use the selected Futures field on both legs under the [price mapping](APPLICATION.md#price-aware-reads). Preserve expiry spacing, DTE, order, accounting and failure classifications. The price-aware result uses `nonpositive_price` for the nonpositive exclusion.
