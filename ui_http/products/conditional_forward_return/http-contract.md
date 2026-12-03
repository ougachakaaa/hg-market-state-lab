# Basis Conditional Forward Return & Attribution HTTP contract

The [Case](../../../market_research_v2/studies/futures_basis/conditional_forward_return/ARCHITECTURE.md)
owns parameters, date resolution, coverage, financial computation and result semantics.

Both operations use the application [AccessGate](../../AUTHENTICATION.md), including
same-origin and authentication requirements. Both return JSON with no-store caching.

| Operation | Path | Successful response |
| --- | --- | --- |
| GET metadata | `/research/v2/futures-basis/conditional-forward-return/metadata` | Product listings, research and chart defaults and constraints, read-only Calendar status and upper bound |
| POST execute | `/research/v2/futures-basis/conditional-forward-return` | One synchronous Case result with both groups, excess, diagnostics, complete same-response trace and a distribution projection |

Execute accepts a strict JSON object with required finite `basis_lower_pp`,
`basis_upper_pp` and integer `forward_horizon` (1 through 250). `product` defaults to
IM. Optional nullable fields are `start_date`, `end_date` (ISO YYYY-MM-DD), `min_dte`
and `max_dte` (nonnegative integers). Unknown fields and coercions are rejected.
The generated OpenAPI specifies the response fields, including qualified and retained
composition, nested sample returns, coverage, null statistics and group failure details.

Optional chart fields are `chart_mode` (`histogram` or `kde`), `bin_width_pp` for
Histogram and `bandwidth_pp` for KDE. The mode defaults to `histogram`. The active
parameter defaults to 1 percentage point. Explicit nulls, inactive-mode parameters
and values outside the [Case rules](../../../market_research_v2/studies/futures_basis/conditional_forward_return/COMPUTATION.md#可选收益分布投影)
return `invalid_request` with the field name. Metadata publishes the Case's chart
defaults and limits.

Project the Case's [distribution result](../../../market_research_v2/studies/futures_basis/conditional_forward_return/RESULT.md#收益分布投影)
as `distribution`. Include applied settings, all three dimensions with their shared
mode-specific coordinates, both groups' status and nullable chart payloads, safe
failure details, and the applicable resolution or trace-bin fields. Empty groups and
chart-local failures retain HTTP 200 and the complete research result. Transport
forwards chart values and states directly from the Case.

WP2-B delivers these chart additions in the HTTP DTO and regenerates the consumed
OpenAPI and TypeScript contracts alongside the implementation.

| HTTP status | Case or delivery error |
| --- | --- |
| 400 | `invalid_request` |
| 409 | `coverage_insufficient`, or `execution_busy` while another execution of this Case is active |
| 422 | `resource_limit_exceeded` or `calculation_failed` |
| 503 | `upstream_unavailable` |
| 500 | `internal_error` |

The error object contains `kind`, `detail`, `param`, `stage` and `coverage`.
The last three fields are nullable. AccessGate responses keep their existing schema.
Empty and statistics-failed groups are HTTP 200 with status, null statistics and
their complete trace and diagnostics. Metadata only reads Calendar.
