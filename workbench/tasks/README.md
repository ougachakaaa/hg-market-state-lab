# Approved Workbench Tasks

This catalog navigates user-approved definitions under the [Task contract](../contracts/TASK.md).
It is not a runtime registry, approval service or capability discovery implementation.
Outcomes live exclusively in Runs, never in these definitions.

| Task | Version | Implemented operations | Main inputs | Output types | Entry points |
| --- | --- | --- | --- | --- | --- |
| `historical_return_observation` | `1` | Historical trailing-return distribution observation: G1 backend readiness; G3 capability discovery; G4 workflow planning/persistence; G5 separately authorized execution. G2/G6 deferred. | Backend target/timeout (documented defaults permitted); for research, explicit supported index identities, trading-session horizon(s) H, inclusive date range(s), statistical requests/parameters and failure policy; separate execution authorization. | Readiness/discovery evidence; frozen workflow/preview; research statistics and readable report, with coverage and limitations. | [Authority](historical_return_observation/ARCHITECTURE.md); [usage and runtime entry points](historical_return_observation/README.md) |
| `equity_index_futures_basis_monitor` | `1` | G1 authority; G2 Task-local runtime for input resolution/freezing, one public basis call per family, CFFEX Calendar coverage, three output files and three Gate outcomes. Deterministic verification uses fakes; live acceptance requires separate authorization. | Explicit CFFEX futures family set (IF/IH/IC/IM) and inclusive date range, or supported relative dates resolved to absolute dates; separate execution authorization for actual data access. | Run-scoped result.json, basis_daily.csv and REPORT.md with resolution/acquisition/delivery evidence; no market data committed to Git. | [Authority](equity_index_futures_basis_monitor/ARCHITECTURE.md); [usage and execution command](equity_index_futures_basis_monitor/README.md) |

The Task entry links its exact definition and approval evidence. Follow its usage
guide for Task-specific execution scripts in the repository-root Python environment.
Synthetic examples and test fixtures are not approved Tasks; historical Runs and
research results are not separate Task definitions.

[RunStore](../contracts/STORAGE.md) preserves original execution evidence. A Task's
results package organizes research findings and references that evidence; it does not
replace the frozen Run artifacts or authorize another execution.

`historical_return_observation` V1 only: its anonymous G1/G3 path is blocked by
current repository HTTP authentication. Read its [current operational compatibility](historical_return_observation/ARCHITECTURE.md#current-operational-compatibility)
before a new Run. Existing Runs and historical results remain valid evidence. This
restriction does not apply to the Futures Basis Task, which uses public Python services.

## Market Research V1 retirement target

The catalog above describes the current Task definitions. WP2 retires
`historical_return_observation` and its Task-local scripts, authority, committed
results, fixtures, tests and registration references. Its runtime uses the V1 Research
HTTP and Python contracts. Keep the independent Workbench framework and
`equity_index_futures_basis_monitor`, whose runtime consumes DataSnapshot's public
basis product and DataLake's public Trade Calendar service. Existing local Run evidence
is outside the retirement cleanup.
