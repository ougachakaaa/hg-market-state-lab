# Annualized Basis Distribution HTTP contract

Status: authority defined by WP1. The HTTP route and generated contract are pending.
This product projects the [Research V2 Case](../../../market_research_v2/studies/futures_basis/annualized_basis_distribution/ARCHITECTURE.md)
through the [HTTP composition root](../../ARCHITECTURE.md).

## Operation

Use `POST /research/v2/futures-basis/annualized-basis-distribution`, operation ID
`execute_annualized_basis_distribution`. The composed route uses the existing
[access, same-origin and OpenAPI security contract](../../AUTHENTICATION.md).
The browser reaches it through the workspace's `/api/research` proxy, which strips `/api`.

Accept a JSON object matching the Case request. Reject unknown fields, wrong types
and query parameters. Use `YYYY-MM-DD` dates and null for omitted filter bounds.
Omitted optional global fields use the Case defaults. The body contains the ordered
combinations with explicit `id` and `name`. A provided numerical field must be an
actual JSON number, and a provided DTE bound must be an integer. Map validated fields
to the transport-neutral request and delegate semantic validation and execution.

Wait for the result in the submitted request. Within the local server process one
Case execution is admitted at a time, with immediate rejection when busy and release
upon execution completion or failure. The HTTP adapter neither calls DataLake nor
retries, interprets coverage, or computes a market or statistical value. A client
disconnect does not signal a rollback or promise cancellation. A later explicit
retry is a fresh request with DataLake's normal cache reuse.

## Result and errors

`200` returns the Case result as JSON. Field names follow the Case result, dates are
ISO date strings, arrays preserve order, units are explicit and all numbers are
finite. Each combination exposes its submitted `start_date`, `end_date`, `min_dte`,
and `max_dte`, plus `effective_window` with `start_date` and `end_date` or null.
The `descriptive` object uses the Case's named fields. Each histogram entry
projects the Case's `count` and `frequency`. Its position indexes the adjacent pair of
`histogram_edges`. `empty` and `statistics_failed` are valid combination statuses
on this response, with nullable payloads as defined by the Case.

Use the product error envelope `{"error":{"kind":…,"detail":…,"param":…,"coverage":…}}`.
`detail` is safe user-facing text. `param` is the offending field when known or null.
`coverage` carries the available Case coverage diagnostic on coverage failure and is
null otherwise. Sanitize at the transport boundary and declare the response schemas
and statuses in OpenAPI. AccessGate failures retain their existing Auth schemas.

| Status | Error kind | Condition |
| --- | --- | --- |
| 400 | `invalid_request` | Malformed transport input or rejected Case request |
| 400 | `invalid_bin_width` | Invalid, unrepresentable or excessive binning width for the requested data |
| 409 | `coverage_insufficient` | The Case cannot prove the required historical coverage |
| 409 | `execution_busy` | An execution still occupies the product's local slot |
| 503 | `upstream_unavailable` | A required DataLake operation or result is unavailable |
| 500 | `internal_error` | Unexpected service or transport failure |

Return `Cache-Control: no-store` on product responses. Publish both the strict request
shape and the typed success/error projection through the normal offline OpenAPI
export when the endpoint ships. Web generation follows the existing
[feedback loop](../../../ui_web/contracts.md).
