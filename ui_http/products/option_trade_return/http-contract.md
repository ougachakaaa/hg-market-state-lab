# Option Trade Return HTTP contract

The [Case result authority](../../../market_research_v2/studies/equity_index_options/trade_return/RESULT.md)
owns research parameters, accounting, data eligibility and sample traceability.
All operations use the [AccessGate](../../AUTHENTICATION.md) and return
`Cache-Control: no-store`. The browser prefix is `/api`.

| Method | Path under `/research/v2/equity-index-options/trade-return` | Operation ID |
| --- | --- | --- |
| GET | `/metadata` | `get_option_trade_return_metadata` |
| POST | base path | `execute_option_trade_return` |
| POST | `/sweep` | `sweep_option_trade_return` |

POST accepts a strict JSON object. Dates use YYYY-MM-DD. Sweep accepts fixed
product, dates and rule fields plus optional ordered `axes` entries with `name` and
`values`. Omitted axes use the Case defaults. The Case validates each combination.
Operations reject query parameters. Both POST operations share one local execution slot.

A result projects the applied parameters, source scopes, coverage, ordered combinations,
candidate dates and statuses, shared trade outcomes and zero-based sample references.
Benchmark identifies the same statistics by reference. Empty and failed combinations
have nullable statistics. An admitted Sweep returns HTTP 200 with its individual
combination states. A single execution with available candidate evidence returns that
evidence and its combination state. Request-level errors use
`{"error":{"kind":…,"detail":…,"param":…,"stage":…,"coverage":…}}`.

| Status | Request-level error |
| --- | --- |
| 400 | `invalid_request` |
| 409 | `execution_busy` or single execution with unprovable Calendar coverage |
| 422 | `resource_limit_exceeded` or request-level `calculation_failed` |
| 503 | `upstream_unavailable` when a single execution cannot determine candidate days |
| 500 | `internal_error` |

AccessGate failures retain their Auth responses. The composed offline OpenAPI and
[generated TypeScript](../../../ui_web/contracts.md) publish the wire types.
