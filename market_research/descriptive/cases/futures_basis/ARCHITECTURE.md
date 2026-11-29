# Futures Basis Research V1 — R01-A

This independent Descriptive case specializes [Research](../../../ARCHITECTURE.md)
and [Descriptive](../../ARCHITECTURE.md). Its identity is `futures_basis_v1`:
Historical Basis Distribution and Term Structure of Chinese Equity Index Futures.
The minimum real-market delivery is IM / CSI1000; IF, IH and IC may use the same
published product/underlying bindings without an instrument registry.

## Purpose and boundaries

The case observes same-day futures/underlying Close differences, relative tenor
structure, historical variation and Slot-level persistence. These are descriptive
findings, not fair-value models, forecasts, trading signals, recommendations,
holding-period returns or backtests. There is no Horizon or warm-up period.

Research owns these market derivations, daily role resolution, population,
validity, business association and interpretation. DataLake owns source facts,
metadata, lifecycle and complete product-day acquisition. Statistics owns generic
numerical methods. Visualization owns domain-neutral rendering; Research projects
business results into its contract without importing frontend code.

```text
explicit product + window
  → public input preparation → pure Slot resolution / Contract-day construction
  → Slot-day references / transitions
  → case-owned numerical adaptation → Statistics → business-associated findings
  → Research ChartView projection → ui_web offline rendering (WP5)
```

These are responsibility boundaries, not a generic engine, inheritance hierarchy
or mandatory sequence of separately persisted artifacts. The independent Python
boundary is `market_research.descriptive.cases.futures_basis`. The case uses
[Futures Slot Resolution](../../../../market_algorithms/futures/SLOT_RESOLUTION.md) and owns [contract transitions](TRANSITIONS.md).
Preparation alone performs upstream I/O; WP3 implements public preparation and pure
Contract-day/Slot-day observations under [Inputs](INPUTS.md) and [Observation](OBSERVATION.md).

## Distribution V2 ownership

The four-metric Distribution V2 is implemented.
The case identity stays `futures_basis_v1`. Formula/definition version belongs to
[Definition](DEFINITION.md), analysis-profile version to
[Online application](ONLINE_APPLICATION.md), and scientific reader/evidence version
to [Evidence](EVIDENCE.md). Presentation filtering is separately owned by the
[feature distribution contract](../../../../ui_web/src/features/futures_basis_research/DISTRIBUTION.md),
never by Research eligibility or Statistics methods. Current delivery and
verification limits enter [Roadmap](ROADMAP.md#distribution-v2-handoff).

## Authority navigation

| Concern | Canonical owner |
| --- | --- |
| Formula, sign, state, price legality, DTE and units (SD01) | [Definition](DEFINITION.md) |
| Contract identity, relative tenor and daily resolution (SD02–SD04) | [Futures Slot Resolution](../../../../market_algorithms/futures/SLOT_RESOLUTION.md) |
| Adjacent-session transition detection | [Transitions](TRANSITIONS.md) |
| Exact public bindings, dual calendars, completeness and reproducibility (SD06) | [Inputs](INPUTS.md) |
| Observation grain, validity, accounting and continuity (SD05, SD07–SD08) | [Observation](OBSERVATION.md) |
| Populations, distributions, paired comparisons, runs and numerical ownership (SD09) | [Statistics scope](STATISTICS.md) |
| Python statistics usage | [Usage](USAGE.md) |
| Business projection and offline report evidence | [Delivery](DELIVERY.md) |
| Read-only online input assessment and Web admission | [Preflight](PREFLIGHT.md) |
| Online application, standard profile, Run lifecycle and reader boundary | [Online application](ONLINE_APPLICATION.md) |
| Run Contract Version, active store, recovery and sealing | [Online storage](ONLINE_STORAGE.md) |
| Offline evidence encoding and replay | [Evidence](EVIDENCE.md) |
| Current delivery, remaining verification and limitations | [Roadmap](ROADMAP.md) |

## Request and compatibility

An observation request fixes this case/version, one explicit canonical
`product_code`, and an inclusive date-only `start_date..end_date`. No subject,
date, Horizon or source defaults exist. Resolve the underlying from the selected
DataLake public facts and its [market mapping](../../../../data_lake/datasets/tushare_equity_index_futures/FACTS.md).
Validate the request before any service I/O; future market end dates are illegal
under the producer's Asia/Shanghai rule. Multiple products are separate explicit
case requests, not an implicitly pooled population.

Structural request identity is `(futures_basis_v1, product_code, start_date,
end_date)`; actual input fingerprint is separate. Statistical parameters belong
to explicit analysis requests and changing them does not require new observations.

The [scalar Observation](../../OBSERVATION.md) requires a positive integer Horizon;
its converter, execution, association and capability dispatch retain their current
scope. This case does not fabricate `horizon=1`, repurpose a scalar carrier, or
claim admission to those APIs. Case-owned adaptation consumes only the root
[Statistics public API](../../../../market_statistics/CONTRACT.md).
Existing Snapshot/Workbench semantics stay frozen; see [case limitations](ROADMAP.md#known-gaps-and-defer).

Status: financial/observation/statistics, offline evidence/report and online
Python/HTTP/Web paths are implemented. Current scope and unverified platforms
enter [Roadmap](ROADMAP.md). Reproducibility enters [Evidence](EVIDENCE.md).
The online Run Store is case-specific and follows the development retention and
sealing rules in [Online storage](ONLINE_STORAGE.md).
