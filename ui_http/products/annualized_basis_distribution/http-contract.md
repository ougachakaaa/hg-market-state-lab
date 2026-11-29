# Annualized Basis Distribution HTTP contract

The published baseline serves Histogram Execute. This document specifies the
Enhancement WP2 HTTP projection of the [Research V2 Case](../../../market_research_v2/studies/futures_basis/annualized_basis_distribution/ARCHITECTURE.md).

## Operations

Both operations use the existing [AccessGate, same-origin and OpenAPI security contract](../../AUTHENTICATION.md).
Their common path is `/research/v2/futures-basis/annualized-basis-distribution`.
The browser uses the workspace's `/api/research` proxy, which strips `/api`.
Reject query parameters and send `Cache-Control: no-store` on product responses.

- `GET <path>/metadata` uses operation ID `get_annualized_basis_distribution_metadata`.
  It takes no parameters or body and projects the read-only Case metadata. Return
  `200` with ordered `products` entries (`product`, `listing_date`),
  `price_types`, `defaults`, `constraints`, `beijing_current_date`,
  `previous_cffex_trading_day` and `calendar_status`. Defaults include product,
  price type, chart mode, both mode-specific values, tail percentages and new-row
  DTE defaults. Constraints expose supported modes, width and bandwidth positivity,
  tail bounds and exclusive sum, nonnegative integer DTE, combination count, bin
  count and traceability capacity. Date and mode rules come from the linked Case
  contracts. Preserve static metadata on either typed Calendar unavailability
  status. GET is independent of the Execute slot and delegates no writes.
- `POST <path>` retains operation ID `execute_annualized_basis_distribution`.
  Accept only a JSON object matching the [Case request](../../../market_research_v2/studies/futures_basis/annualized_basis_distribution/COMPUTATION.md).
  Dates are `YYYY-MM-DD`, null and omission both denote missing filter bounds, and
  omitted optional global fields use Case defaults. Reject unknown fields, wrong
  types, provided null global numbers, and inactive mode parameters. Numerical
  fields must be JSON numbers, and DTE bounds must be integers. Map typed input
  to the transport-neutral request. The Case owns final semantic validation.

Execute waits in the submitted request and retains one admitted execution per local
server process. Reject immediately when busy and release the slot upon completion or
failure. HTTP delegates all computation and DataLake access to the Case. Disconnect
does not signal rollback or guaranteed cancellation. Explicit retry is a fresh
request with normal DataLake cache reuse.

## Execute result and errors

`200` projects the [Case result](../../../market_research_v2/studies/futures_basis/annualized_basis_distribution/RESULT.md)
as a typed `chart_mode` discriminated response. Histogram carries public edges and
per-group counts/frequencies, KDE carries the shared grid and aligned group densities.
Each result includes the applied parameters, execution date, ordered combinations
with submitted and effective bounds, diagnostics, shared observations and group
references. Dates are ISO strings and numeric values are finite JSON numbers. Array
order and zero-based indices follow the Case result. Preserve nullable group payloads
and the `empty` and `statistics_failed` statuses on successful HTTP responses.

Use the product error envelope
`{"error":{"kind":…,"detail":…,"param":…,"combination_id":…,"stage":…,"coverage":…}}`.
`detail` is safe user-facing text. `param` and `combination_id` identify the
offending field or group when known. `stage` projects the applicable Case data stage.
`coverage` projects available Case diagnostics on coverage or upstream failures.
Unavailable or inapplicable fields are null. AccessGate failures use their Auth
schemas.

| Status | Error kind | Condition |
| --- | --- | --- |
| 400 | `invalid_request` | Malformed transport input or rejected Case request |
| 400 | `invalid_bin_width` | Invalid, unrepresentable or excessive Histogram width |
| 409 | `coverage_insufficient` | Required Calendar or market coverage could not be proved |
| 409 | `execution_busy` | An execution occupies the product's local slot |
| 422 | `resource_limit_exceeded` | Case traceability capacity exceeded |
| 422 | `calculation_failed` | Shared KDE grid cannot be represented or shared result validation failed |
| 503 | `upstream_unavailable` | Required DataLake operation or result is unavailable |
| 500 | `internal_error` | Unexpected service or transport failure |

In WP2 include both operations, their security declarations, typed success and error
statuses and strict request shapes in the product's offline OpenAPI exporter. Generate
the feature's committed OpenAPI JSON and TypeScript through the [feedback loop](../../../ui_web/contracts.md).
