# Futures Calendar Spread Historical Relative Value

This independent Descriptive case specializes [Research](../../../ARCHITECTURE.md)
and [Descriptive](../../ARCHITECTURE.md). Case identity is
`futures_calendar_spread_v1`. Financial definition identity is
`futures_calendar_spread_definition_v1`.

The case owns the historical Observation population, comparable distributions,
current assessment and association with public Statistics results. Its public
facade remains `market_research.descriptive.cases.futures_calendar_spread`.
The [DataSnapshot Product](../../../../data_snapshot/src/data_snapshot/products/futures_calendar_spread/ARCHITECTURE.md) owns Daily and the
shared core preparation and construction. [Market Algorithms](../../../../market_algorithms/futures/CALENDAR_SPREAD.md)
owns the financial calculation. See the [WP2 cutover](../../../../data_snapshot/src/data_snapshot/products/futures_calendar_spread/WP2.md)
for the transition from the existing V1-hosted implementation.

| Concern | Authority |
| --- | --- |
| Historical query, permissions and failure adaptation | [Application](APPLICATION.md) |
| Historical Observation population and retained evidence | [Observation](OBSERVATION.md) |
| Samples, relative assessment and financial interpretation | [Relative Value](RELATIVE_VALUE.md) |
| Immutable results and statistical association | [Query Results](QUERY_RESULTS.md) |
| Delivery scope and limitations | [Roadmap](ROADMAP.md) |

The case does not enter scalar Observation/Converter, ResearchPlan, Job/Batch,
capability dispatch, Publication or Research Explorer. It creates no Run,
mandatory persistence or CLI. L2 waiting value and L3 strategy validation remain
outside this case.
