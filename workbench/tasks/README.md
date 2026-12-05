# Approved Workbench Tasks

This catalog navigates user-approved definitions under the [Task contract](../contracts/TASK.md).
It is not a runtime registry, approval service or capability discovery implementation.
Outcomes live exclusively in Runs, never in these definitions.

| Task | Version | Implemented operations | Main inputs | Output types | Entry points |
| --- | --- | --- | --- | --- | --- |
| `equity_index_futures_basis_monitor` | `1` | Approved authority and Task-local runtime for input resolution/freezing, one public basis call per family, CFFEX Calendar coverage, three output files and three Gate outcomes. Deterministic verification uses fakes; live acceptance requires separate authorization. | Explicit CFFEX futures family set (IF/IH/IC/IM) and inclusive date range, or supported relative dates resolved to absolute dates; separate execution authorization for actual data access. | Run-scoped result.json, basis_daily.csv and REPORT.md with resolution/acquisition/delivery evidence; no market data committed to Git. | [Authority](equity_index_futures_basis_monitor/ARCHITECTURE.md); [usage and execution command](equity_index_futures_basis_monitor/README.md) |

The Task entry links its exact definition and approval evidence. Follow its usage
guide for Task-specific execution scripts in the repository-root Python environment.
Synthetic examples and test fixtures are not approved Tasks; historical Runs and
research results are not separate Task definitions.

[RunStore](../contracts/STORAGE.md) preserves original execution evidence. A Task's
results package organizes research findings and references that evidence; it does not
replace the frozen Run artifacts or authorize another execution.
