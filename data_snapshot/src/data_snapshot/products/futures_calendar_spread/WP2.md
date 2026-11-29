# Task 2 WP2 — Daily Calendar Spread runtime cutover

WP1 establishes the ownership contracts. The baseline runtime still delivers
Daily through Research V1. This implementation scope is active until cutover.
Remove this file and the cutover notes and update readiness when WP2 closes.

## Implementation sequence

1. Move the single pure financial implementation and its carriers and failures
   from V1 `financial.py` to the `market_algorithms.futures` public boundary.
   Follow the [algorithm contract](../../../../../market_algorithms/futures/CALENDAR_SPREAD.md).
   Daily and Historical use that implementation. Keep the existing Slot resolver.
2. Move the Calendar/Futures portion of V1 `inputs`, `validation`,
   `preparation` and `construction` into the DataSnapshot Product. Publish the
   [shared preparation](INPUTS.md#python-preparation-boundary) and
   [pure construction](PAIR_DAYS.md#shared-python-construction) boundary,
   including range requests, export-only and execution service protocols,
   immutable evidence/attempts and typed failures. Move only the neutral
   day/pair/accounting fields currently embedded in Observation carriers.
   Preserve validation before I/O, including Historical validation of the whole
   request, using shared core request validation. Keep historical Observation
   projection, sampling, Statistics association and error adaptation in V1.
   Historical uses the range once and never calls a Daily query per day.
3. Move the Daily portions of `queries` and `query_models`, and the
   `daily_index` and `daily_spot` closures, through the
   [Daily application contract](APPLICATION.md). Preserve service injection,
   request/result shape and evidence access. The Product owns its whole-query
   error type. V1 owns its separate historical error type and projects the
   shared core failures. Remove superseded V1 Daily implementation and formula.
4. Switch the Daily endpoint to the public Product facade. Implement the
   [HTTP projection boundary](../../../../../ui_http/products/futures_calendar_spread/http-contract.md#application-dependency-and-error-projection).
   Keep the shared route guards, error projection, encoding and the single
   process-wide worker budget. Pass the concrete owning query-error type from
   each endpoint to the existing bounded executor. The executor handles that
   type through its existing category/reason allowlist and catches unexpected
   failures as `internal_error`. Preserve the 422 mapping and error DTO, including
   the existing transport fixture that injects `statistical_failure` on every
   path. Historical keeps its V1 binding. Keep both Research versions and all
   existing routes in the full app.

## Acceptance

- Equivalent market facts produce identical ordered calendar-spread and
  futures–spot results, units, identities and classifications. Reuse existing
  financial, preparation, Observation, Daily index, futures–spot, query and
  execution fixtures and tests without changing expected financial results.
  Cover closed dates, proven empty open days, missing or illegal quotes,
  incomplete coverage, isolated index/reference outcomes and arithmetic failures.
- Existing HTTP fixtures verify paths, operation IDs, DTO schemas, auth and
  same-origin policy, safe error bodies/statuses, no-store, transport bounds,
  shared capacity and cancellation. Use a composed OpenAPI comparison for
  both Calendar Spread HTTP products. Prove GET never Ensures and POST applies
  the existing bounded rules with final Export as proof. Retain current
  Historical results, including statistical failure behavior.
- Add scoped architecture assertions for the Product and Daily delivery import
  closures, public facade usage and a single `compute_calendar_spread`
  implementation. Extend the existing HTTP DataSnapshot allowlist for this
  facade and admit only required standard-library additions to the existing
  algorithm architecture check.
- Start a fresh process with a prefix import blocker for both Research
  namespaces. Execute the normal Daily Python entrypoints and the two formal
  HTTP routes in a minimal FastAPI app with the real Daily router and existing
  Auth, backed by deterministic fixture services. The full app still composes
  independent Research routes. The isolated test proves the Daily closure
  survives their eventual removal without performing the Task 3 retirement.
- Review the diff for changes to Backtesting, Research V2 and the Web wire
  contract. Scope verification to changed behavior. No deployment, live-data
  run, generated contract rewrite or runtime store cleanup is part of cutover.
