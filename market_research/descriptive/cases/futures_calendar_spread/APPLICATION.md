# Historical Calendar Spread application

The [V1 case facade](ARCHITECTURE.md) publishes these synchronous operations.

```text
query_historical_relative_value(product_code, history_start, evaluation_date,
    metric="annualized_spread_ratio", histogram_edges=None, *,
    calendar_service=None, futures_service=None) -> HistoricalRelativeValueResult
execute_historical_relative_value(product_code, history_start, evaluation_date,
    metric="annualized_spread_ratio", histogram_edges=None, *,
    calendar_service=None, futures_service=None) -> HistoricalRelativeValueResult
```

Validate product/date inputs, Asia/Shanghai future-date exclusion,
`history_start < evaluation_date`, the exact metric identity and optional
explicit IntervalCountSpec before I/O. Consume the [DataSnapshot preparation](../../../../data_snapshot/src/data_snapshot/products/futures_calendar_spread/INPUTS.md)
once for the inclusive window and the [pure construction boundary](../../../../data_snapshot/src/data_snapshot/products/futures_calendar_spread/PAIR_DAYS.md)
once for all days. Adapt the resulting Pair-day facts into the historical
[ObservationSet](OBSERVATION.md). Dates strictly before evaluation supply
historical groups. The evaluation day supplies current values only. The
historical path has no SSE/Index or futures–spot processing.

Read-only query uses export-only service injection and fails for incomplete
core caches. Explicit execution permits bounded preparation under the upstream
contract and accepts its execution service protocols. No per-date/per-pair
acquisition, automatic retry, timeout, implicit window adjustment or durable
execution identity is added. Given identical final Exports and method parameters,
both modes produce the same financial values, populations and statistics.
Python time/memory grows with the explicit window. Resource limits belong to
[HTTP delivery](../../../../ui_http/products/calendar_spread_relative_value/http-contract.md).

Research owns its `CalendarSpreadQueryError`. It adapts known upstream
preparation/construction failures, preserves their classification and evidence,
and owns historical request validation and `statistical_failure`.
[Query Results](QUERY_RESULTS.md) defines its evidence and analysis identity.
Unexpected programming errors propagate.

## Operational verification limits

Explicit preparation remains synchronous. Bounded local WSL/browser cold/hot execution
was accepted; other deployment proxy deadlines, maximum legal 3660-date requests,
prolonged load and cold-cache concurrent Source contention remain NOT_VERIFIED.
Threadpool delegation is not a latency SLA. Client cancellation stops waiting, not
necessarily Source work or SQLite writes; shared capacity remains held through worker
completion. Collector's per-request timeout is independently configurable under the
[build contract](../../../../ui_web/demo/build/ARCHITECTURE.md).
