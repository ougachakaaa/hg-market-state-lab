# Daily Data — Futures Calendar Spread

This [DataSnapshot Product](../../../../ARCHITECTURE.md) owns deterministic
calendar-spread and futures–spot results for an explicit equity-index futures
product and trade date. It owns the request, application permissions, input
preparation, days and pair outcomes, evidence and classified failures. Results
are request-scoped and require no persisted Raw, Run, Job or Publication.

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
| Pure calendar-spread computation and Slot mapping | [Calendar Spread](../../../../../market_algorithms/futures/CALENDAR_SPREAD.md) and [Slot Resolution](../../../../../market_algorithms/futures/SLOT_RESOLUTION.md) |

The Product is implemented through its public Python boundary and Daily HTTP
router. The Daily router can execute with the existing Auth independently of the
full application's Research routes.
