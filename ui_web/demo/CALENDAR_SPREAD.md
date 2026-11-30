# Daily Calendar Spread Demo integration

Specializes [Demo](ARCHITECTURE.md), [Bundle](BUNDLES.md) and [Build](build/ARCHITECTURE.md).
`calendar_spread_daily` contains the complete formal GET 200 response for IM /
2026-09-30. The shared `futures_calendar_spread` Presentation displays it at
`#/data/futures-calendar-spread`. Collection uses the owning [HTTP contract](../../ui_http/products/futures_calendar_spread/http-contract.md).
Daily GET is read-only. Release checks require six valid market pairs.

## Historical field omission

The formal Daily schema permits older captured bodies to omit `underlying_index` and
`futures_spot_comparisons`. Build and Static validate complete present values and
reject explicit null. Online requires both fields. Static explains unavailable
historical fields and uses the captured bytes without injecting data. Raw and Context
JSON preserve omission. CSV exports only actual rows using the
[feature export contract](../src/features/futures_calendar_spread/EXPORT.md).
Copy, download and disclosure are local interactions.
