# Option Trade Return HTTP contract

All operations use the [AccessGate](../../AUTHENTICATION.md) and return
`Cache-Control: no-store`. The browser prefix is `/api`. Dates use YYYY-MM-DD
and rates are ratios. Operations reject query parameters.

| Method | Path under `/research/v2/equity-index-options/trade-return` | Operation ID |
| --- | --- | --- |
| GET | `/metadata` | `get_option_trade_return_metadata` |
| POST | base path | `execute_option_trade_return` |

Metadata publishes executable conditions, structured parameter definitions, price
functions, product readiness, assumptions and resource limits. POST accepts one
common product and date range and an ordered array of groups with unique IDs.
Condition selections include an ID and their parameters. A malformed envelope
or invalid common scope fails the request. Invalid group fields produce a failed
result for that group. Duplicate display names are allowed.

The common window follows the Case date ordering, Shanghai date and coverage
rules. Metadata publishes actual-scale resource budgets and describes the
underlying-return lookback as a positive trading-day count.

Successful requests return HTTP 200 with ordered group results, effective
definitions, coverage, accounting, statistics, shared-bin distributions, and
bounded trade and diagnostic detail. An optional `comparison` specifies
`left_group_id` and `right_group_id`. An optional `trace` selects one group,
`kind` (`trades` or `diagnostics`), `offset` and `limit`. Page boundaries apply to
details only. Every response reports a fresh execution context and provenance.
See the [Case authority](../../../market_research_v2/studies/equity_index_options/trade_return/ARCHITECTURE.md).

Groups accept `DTE_CROSS_BELOW` with a positive integer `parameters.target_dte`.
The required `moneyness_range` takes a numeric interval or explicit `"UNLIMITED"`.
An optional `grouping` with `dimension: "entry_moneyness"` and positive ratio
`bin_width` (default `0.01`) is echoed with effective parameters. Each group
delivers its populated conditional return bins from all completed trades before
detail pagination. Metadata exposes the limit on populated group and interval pairs.

POST accepts up to 64 KiB of request body and uses one local execution slot.
Request-level errors use `{"error":{"kind":…,"detail":…,"param":…,"stage":…,"coverage":…}}`.

| Status | Request-level error |
| --- | --- |
| 400 | `invalid_request` |
| 409 | `execution_busy` or common `coverage_insufficient` |
| 422 | `resource_limit_exceeded` or request-level `calculation_failed` |
| 503 | `upstream_unavailable` for unavailable common required data |
| 500 | `internal_error` |

AccessGate failures retain their Auth responses. The composed offline OpenAPI and
[generated TypeScript](../../../ui_web/contracts.md) publish the wire types.
