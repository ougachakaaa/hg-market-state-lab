# Daily Data — Futures Calendar Spread

This [DataSnapshot Product](../../../../ARCHITECTURE.md) owns deterministic
single-day calendar-spread and futures–spot results for an explicit equity-index
futures product and trade date, and the historical futures–spot read contract
for a selected product. It owns application permissions, input preparation,
results, evidence and classified failures. Results are request-scoped and require
no persisted Raw, Run, Job or Publication.

The public Python boundary is `data_snapshot.products.futures_calendar_spread`.
It consumes DataLake public services and `market_algorithms.futures`. The
[Daily HTTP adapter](../../../../../ui_http/products/futures_calendar_spread/http-contract.md)
consumes the Product facade. V1 Historical may consume the published CFFEX
preparation and construction operations. Neither Research version is a Product
dependency.

| Concern | Authority |
| --- | --- |
| Python application, entry permissions and whole-query failures | [Application](APPLICATION.md) |
| Core Calendar/Futures preparation, completeness and evidence | [Inputs](INPUTS.md) |
| Active universe, ordered Slot pairs, outcomes and construction | [Pair days](PAIR_DAYS.md) |
| Daily-only SSE/Index preparation and reference availability | [Index reference](DAILY_INDEX_REFERENCE.md) |
| Daily futures–spot formulas and item outcomes | [Futures–spot comparisons](DAILY_FUTURES_SPOT_COMPARISON.md) |
| Daily result and immutable evidence carriers | [Query results](QUERY_RESULTS.md) |
| 真实合约历史基差的读取、观测与验收 | [History](HISTORY.md) |
| Pure calendar-spread computation and Slot mapping | [Calendar Spread](../../../../../market_algorithms/futures/CALENDAR_SPREAD.md) and [Slot Resolution](../../../../../market_algorithms/futures/SLOT_RESOLUTION.md) |

The single-day Product is implemented through its public Python boundary and Daily
HTTP router, independently of the full application's Research routes. WP1 defines
the historical read and its delivery. WP2 adds the public Product query and HTTP
projection with generated contracts. WP3 adds [Online chart and single-day selection](../../../../../ui_web/src/features/futures_calendar_spread/ARCHITECTURE.md)
using the shared Daily presentation and retaining the static daily snapshot.
