# Market Research V1 architecture authority

`market_research/` 暂停主动演进，继续拥有现有运行能力、发布契约与消费者边界。
新增金融研究由独立的 [Market Research V2](../market_research_v2/ARCHITECTURE.md) 拥有。

## Portable storage navigation

The independent [W1 storage target](descriptive/cases/futures_basis/ONLINE_STORAGE.md)
and [Publication storage](PUBLICATION_STORAGE.md) own their respective database contracts.
Each storage owner also records its platform and trust limitations. W1 online Runs and Publication use independent SQLite databases;
no generic mandatory Research persistence or shared execution identity is introduced.

## Mission and authority

`market_research` transforms historical market facts into reproducible empirical
observations and interpreted research evidence. It is the active business organizer,
consuming authorized data contracts and the independent numerical capability of
`market_statistics` under the [repository architecture](../ARCHITECTURE.md).

The retired Component, durable Observation and Study framework, Shared Component
lifecycle, publishing conventions, `shared.distribution` semantics and historical
Condition-first design and coexistence plan remain in Git history with their retired
interfaces. The currently published V1 contracts and independent Market Research V2
follow the [repository architecture](../ARCHITECTURE.md).

## Functional flow and responsibility boundaries

```text
ResearchPlan → fixed-parameter ObservationJobSpecs
    → Input Preparation → Observation Construction → ObservationSet
    → Research Sample Converter → SampleProjection (Statistics NumericSample + Research binding)
    → market_statistics compute → StatisticalResult
    → Research result association → JobResult / BatchResult → Evidence / Interpretation
```

The independent [Price Segmentation case](descriptive/cases/price_segmentation/ARCHITECTURE.md)
produces a structured observation without the scalar analysis path above. Research also owns
the market-independent [PIP algorithm](algorithm/pip/ALGORITHM.md); the case depends on its
public algorithm boundary, never the reverse. The independent PIP Python boundary is
implemented, as are the case's independent Input Preparation and segmentation observation
Python APIs; this does not introduce a generic engine.

The independent [Futures Basis case](descriptive/cases/futures_basis/ARCHITECTURE.md)
defines same-day contract/relative-tenor observations without Horizon and owns its
case-specific numerical adaptation. Its [roadmap](descriptive/cases/futures_basis/ROADMAP.md)
separates authority readiness from runtime and offline delivery acceptance; it does
not extend the existing scalar execution or capability dispatch.

The independent [Futures Calendar Spread L1 case](descriptive/cases/futures_calendar_spread/ARCHITECTURE.md)
owns two independent Python product queries sharing one financial/Observation capability. It consumes
public Calendar/Futures facts, the [Futures Slot resolver](../market_algorithms/futures/SLOT_RESOLUTION.md)
and Statistics. Futures Basis also consumes the public resolver and owns its own
adjacent-session transitions.
Its [roadmap](descriptive/cases/futures_calendar_spread/ROADMAP.md) distinguishes WP0
authority readiness, implemented WP1 financial / WP2 input-Observation APIs,
implemented WP3 Statistics method / WP4 business queries / WP5 HTTP delivery and
implemented WP6 Web consumers and delivered WP7 local Demo integration.
It is not admitted to scalar capability, Plan/Batch or Publication and creates no Run store.

Input Preparation acquires validated facts and availability evidence through authorized
upstream public contracts, under the selected case's completeness policy.
Observation Construction owns market indicator formulas and empirical variables derived
from those facts. Research owns sample conversion, single-job and batch execution control,
association of external numerical results, and interpretation with research context.
Executors orchestrate these responsibilities; they do not own financial or statistical
formulas. Generic numerical statistics belong exclusively to Statistics. These responsibilities
do not require a package hierarchy, shared base classes or a generic execution engine.

## Semantic ownership and navigation

These are conceptual responsibilities, not prescribed Python classes or callable names.

| Concept | Ownership |
| --- | --- |
| ObservationJobSpec / ObservationSet | Research observation request, empirical meaning, population, validity and derivation: [Observation authority](descriptive/OBSERVATION.md). |
| Sample Converter / SampleProjection / SampleBinding | Research-owned adaptation: [Sample conversion](descriptive/SAMPLE_CONVERSION.md). |
| Statistics consumption / result association | Research-owned business linkage: [Statistics integration](descriptive/STATISTICS_INTEGRATION.md). |
| Capability discovery / pure plan preview | [Capability publication](descriptive/RESEARCH_CAPABILITY.md); HTTP belongs to ui_http. |
| ResearchPlan / JobResult / BatchResult | Research definition, execution context, control and complete reporting: [Execution authority](descriptive/EXECUTION.md). |
| PublishedResearchResult | Research-owned explicit immutable publication, provenance and read boundary: [Publication](PUBLICATION.md). |
| NumericSample / StatisticalSpec / StatisticalResult / StatisticalFailure | Statistics-owned public numerical contracts: [Statistics contract](../market_statistics/CONTRACT.md). Research consumes them without defining competing types. |

The previous ResearchDefinition / ResearchRun / ResearchReport conceptual inventory is
replaced by these responsibilities, not retained as an additional required model layer.
Research owns research parameters, population selection, business linkage and evidence;
it does not transfer market semantics into the Statistics method parameters or result types.
An ObservationSet can support multiple analyses through explicit conversion. Changing only
statistical parameters does not semantically require new market inputs or observations.
ObservationSets and results are not automatically durable artifacts.
No mandatory SQLite, content addressing, `ensure()` lifecycle, artifact registry or long-term
persistence is required for execution. Explicit publication is a separate opt-in operation
with its own Research-owned storage and integrity boundary. Reproducibility requires traceable definitions, inputs, derivations,
methods and execution context; a concrete case must explain how it meets that requirement.
The case-specific [R01-A online application](descriptive/cases/futures_basis/ONLINE_APPLICATION.md)
defines an explicitly bounded disposable run result store for interactive browser replay;
it does not make ObservationSets or results generally durable, create a generic Research
execution identity or constitute Publication.

## Module and dependency boundaries

Research consumes DataLake / Snapshot public semantic contracts under [UPSTREAM.md](UPSTREAM.md)
and the Statistics [public numerical contract](../market_statistics/CONTRACT.md).
It owns no market-data acquisition infrastructure, provider clients, upstream persistence
or canonical Snapshot Product preparation. DataLake, Snapshot and Statistics never depend
on Research; Statistics also never depends on DataLake or Snapshot and performs no upstream I/O.
Modeling remains a sibling, not a required downstream runtime stage; current repository
rules grant it no Research import permission. Online UI consumption of
PublishedResearchResult is authorized only through the [publication reader](PUBLICATION.md)
and ui_http. The separately defined [Futures Basis offline delivery](descriptive/cases/futures_basis/DELIVERY.md)
supplies producer-projected generic Views and retained evidence to ui_web rendering;
it grants no frontend access to Research internals, upstream storage or execution.
The case-specific [R01-A online application](descriptive/cases/futures_basis/ONLINE_APPLICATION.md)
is likewise not a Publication: it defines its own bounded run store and reader
projection, delivered through ui_http and rendered by ui_web without importing Research.
Modeling gains no import permission.

Research does not depend on inbound adapters (`ui_cli`, `ui_http`, `ui_web`), HTTP DTOs or
frontend types. It owns empirical meanings and evidence, not UI presentation, production
market-state models, forecasts, trading signals, recommendations or strategies. Findings
can inform a human/agent semantic decision and authority update; they do not automatically
become authoritative models or signals.

## Paradigm, status and extensibility

[Descriptive Research](descriptive/ARCHITECTURE.md) and Conditional Research are independent
paradigms that may evolve in parallel. Neither may import the other or require it to run
first. Shared Research/Observation base classes or execution engines must not create hidden
coupling. A person may use descriptive findings to formulate a condition hypothesis; that
human research workflow grants no program dependency. Only Descriptive is detailed here;
no Conditional contract, directory scaffold or implementation is introduced.

Current state: the index Trailing Return Observation producer is implemented as an
independent Python capability under `src/market_research/descriptive/`, with public
preparation, pure construction and contract tests. Its public boundary is owned by
[Observation](descriptive/OBSERVATION.md); usage is in [README](README.md).
The reusable scalar [Sample Converter](descriptive/SAMPLE_CONVERSION.md) is implemented
under `market_research.descriptive.conversion`. Independent Result Association is implemented
under `market_research.descriptive.association`, retaining original request/result/projection
and source evidence under its [contract](descriptive/RESULT_ASSOCIATION.md).
Single Job execution is implemented under `market_research.descriptive.execution`,
composing these public components under [its contract](descriptive/JOB_EXECUTION.md).
ResearchPlan / Batch execution is implemented in the same facade, composing Single Job
under the [Batch contract](descriptive/BATCH_EXECUTION.md).
The independent `market_research.publication` facade implements explicit source retention,
publication and granular read under [its contract](PUBLICATION_STORAGE.md); it does not
provide an HTTP endpoint or automatically publish execution results.
The [capability publication](descriptive/RESEARCH_CAPABILITY.md) and pure preview facade
publish this one case; bounded HTTP delivery belongs to
[ui_http](../ui_http/products/research/http-contract.md). Human/agent usage is in
[USAGE.md](USAGE.md), not a competing semantic authority.
No Research CLI is published. R01-A has a separately bounded
[offline report workflow](descriptive/cases/futures_basis/DELIVERY.md); ui_web owns rendering. Its
[online application authority](descriptive/cases/futures_basis/ONLINE_APPLICATION.md) has
its case-owned Python application and run store implemented in WP7, HTTP delivery
in WP8-A and Web Consumer in WP8-B; bounded WSL/real-market acceptance and the
unverified Windows/deployment boundaries are recorded in
[case scope](descriptive/cases/futures_basis/ROADMAP.md). The independent Statistics
public API is implemented. Current cross-stage verification specifications enter
[Descriptive verification](descriptive/ACCEPTANCE.md); dated execution records remain in Git history.
The concrete first case and implementation acceptance gates are reached through the
Descriptive entry; semantic readiness alone does not establish runtime or live acceptance. Agent
execution policy is in [AGENTS.md](AGENTS.md); upstream semantics belong only to
[UPSTREAM.md](UPSTREAM.md).
