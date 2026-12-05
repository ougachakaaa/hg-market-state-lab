# Option Trade Return HTTP contract

## Current runtime during WP1–WP3 transition

The published Python and HTTP runtime evaluates the Slot × Rank model. The
[Case authority](../../../market_research_v2/studies/equity_index_options/trade_return/ARCHITECTURE.md)
defines the target peer research group model. WP2 implements per-group entry
screening and return computation with shared market preparation. WP3 replaces
the public Python and HTTP interfaces in one cutover, publishes the supported
condition and price function descriptions, and regenerates OpenAPI and
TypeScript. Option Trade Return UI development against the current interface
is paused until WP3 completes.

All current operations use the [AccessGate](../../AUTHENTICATION.md) and return
`Cache-Control: no-store`. The browser prefix is `/api`.

| Method | Path under `/research/v2/equity-index-options/trade-return` | Operation ID |
| --- | --- | --- |
| GET | `/metadata` | `get_option_trade_return_metadata` |
| POST | base path | `execute_option_trade_return` |
| POST | `/sweep` | `sweep_option_trade_return` |

POST accepts a strict JSON object. Dates use YYYY-MM-DD. Single execution fixes
product, entry window, observation end, entry and exit rules, Call/Put, expiry
slot and strike rank. The runtime supports `UNCONDITIONAL` and `AT_EXPIRY`.
Slots are M0–M2 or Q1–Q3. Ranks are `ATM`, `OTM N` or `ITM N`, with N a
positive integer without leading zeros. Sweep accepts fixed product, dates and
rules plus optional ordered `axes` entries with `name` and `values`. Omitted axes
use the runtime defaults, which produce 36 combinations when all axes are
omitted. The Case validates each combination.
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
