# Daily Calendar Spread application

The Product facade publishes these synchronous operations and the immutable
request, result and failure carriers used by its callers.

```text
query_daily_spreads(product_code, trade_date, *, calendar_service=None,
                    futures_service=None, index_service=None) -> DailySpreadsResult
execute_daily_spreads(product_code, trade_date, *, calendar_service=None,
                      futures_service=None, index_service=None) -> DailySpreadsResult
query_basis_history(product_code, *, price_basis="close", start_date=None, end_date=None,
                    calendar_service=None, futures_service=None, index_service=None) -> BasisHistoryResult
execute_basis_history(product_code, *, price_basis, start_date, end_date,
                      calendar_service=None, futures_service=None, index_service=None) -> BasisHistoryResult
get_basis_history_metadata() -> BasisHistoryMetadata
```

The [history contract](HISTORY.md) owns date bounds, acquisition and coverage.
The query accepts Export-only services. Execution accepts Ensure and Export.
Both return the same immutable result and classify upstream operations and
malformed public results. Metadata reads the family facts and Shanghai clock.

For the two Daily operations, validate the exact canonical product and date before I/O, including
the Asia/Shanghai future-date rule. Use one `[trade_date, trade_date]` CFFEX
preparation and one [construction](PAIR_DAYS.md). After core success, independently
prepare the [index reference](DAILY_INDEX_REFERENCE.md) and construct the
[futures–spot comparisons](DAILY_FUTURES_SPOT_COMPARISON.md) from retained facts.
Return the complete [Daily result](QUERY_RESULTS.md).

The Daily query and its injectable services use Export only. Explicit execution and
its injectable services support conditional Ensure under the [input contract](INPUTS.md)
and the [index contract](DAILY_INDEX_REFERENCE.md). Calendar injection handles
the explicit CFFEX and SSE requests. Defaults remain lazy. No automatic
retry, write outside DataLake public execution services, background execution,
Run identity or cross-request result persistence is introduced. Identical
validated final facts in either mode yield the same financial and availability
outcomes, with permission-appropriate evidence and source disclosure.

The facade owns `CalendarSpreadQueryError` for whole-query failure. Its categories
are `invalid_request`, `incomplete_inputs`, `upstream_unavailable`,
`input_contract_error`, `slot_resolution_error` and `calculation_failure`.
Preserve stage, dependency, safe reason, applicable method/date/Slots,
validated evidence, prepared inputs, any obtained collection, and the optional
reason code, operation and immutable attempts under
[Inputs](INPUTS.md#execution-preparation-and-diagnostics-boundary).
Keep known causes internally. Invalid requests fail before I/O. Unexpected
programming errors propagate. Closed days, proven empty open days and
nonpositive-price exclusions are normal outcomes. Classified reference failure
and isolated futures–spot arithmetic failure retain otherwise valid pair results.
Core failures return no successful partial result. HTTP projects safe errors
under its [own contract](../../../../../ui_http/products/futures_calendar_spread/http-contract.md).

The facade also publishes the [shared CFFEX preparation](INPUTS.md#python-preparation-boundary)
and [pure construction](PAIR_DAYS.md#shared-python-construction) operations and
their typed inputs, outputs, service protocols and failures. V1 Historical uses
only this shared boundary. It owns its window and statistical request policy and
never enters Daily reference or futures–spot processing.

## Price-aware reads

`query_daily_spreads_by_price(product_code, trade_date, *, price_basis, ...)` requires
an explicit basis and uses the read-only permissions and strict Slot boundary of
the Close query. History accepts the same enum with a Close default. Validate the
basis before I/O. The Product shares the selected field binding across both reads.

| Basis | Futures field | Index field |
| --- | --- | --- |
| open | open | open |
| close | close | close |
| high | high | high |
| low | low | low |
| settle | settle | close |

Futures settle is the daily settlement. Index Close is its specified counterpart.
High and Low take each side's own daily extrema, which can occur at different times.
These comparisons describe daily prices and cannot establish intraday basis extrema
or executable returns. Use only the bound fields. Finite nonpositive prices follow
the existing exclusion rules. Missing required fields and nonfinite Export values
follow existing contract failures. Original Daily Query, Execution and the shared
public Pair-day construction continue to default to Close.
