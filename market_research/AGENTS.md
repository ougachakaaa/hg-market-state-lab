# Market Research V1 Agent Rules

`market_research/` 暂停主动演进。仅在用户明确指定 V1 维护、修复、迁移或审查时进入本模块。
新增金融研究从 [Market Research V2 Agent 入口](../market_research_v2/AGENTS.md) 开始。

继承根 [AGENTS.md](../AGENTS.md)。先读 [repository architecture](../ARCHITECTURE.md)
与 [module architecture](ARCHITECTURE.md)，再按任务进入最窄 authority：

| Task | Next authority |
| --- | --- |
| Module ownership, concepts, dependency direction | [ARCHITECTURE.md](ARCHITECTURE.md) |
| Human/agent usage and executable discovery → preview → execute flow | [USAGE.md](USAGE.md) (usage-only) |
| Facts, public upstream selection, completeness, provenance or failure | [UPSTREAM.md](UPSTREAM.md) → actual Dataset / Product public contract |
| PIP algorithm mathematics and versioning | [PIP algorithm](algorithm/pip/ALGORITHM.md) |
| Price segmentation scope, result and input policy | [Price Segmentation](descriptive/cases/price_segmentation/ARCHITECTURE.md) |
| R01-A Futures Basis definition, Slots, observations, statistics, offline delivery or online run lifecycle | [Futures Basis](descriptive/cases/futures_basis/ARCHITECTURE.md) → task-specific authority; [online application](descriptive/cases/futures_basis/ONLINE_APPLICATION.md); [work packages/readiness](descriptive/cases/futures_basis/ROADMAP.md) |
| Futures Calendar Spread L1, shared Daily/Research metrics, historical relative value or WP1–WP7 | [Calendar Spread case](descriptive/cases/futures_calendar_spread/ARCHITECTURE.md) → narrow contract; [readiness/reconciliation](descriptive/cases/futures_calendar_spread/ROADMAP.md) (WP1/WP2/WP4 Python APIs, WP3 Statistics, WP5 HTTP, WP6 Web and WP7 local Demo delivery) |
| Descriptive flow and evidence interpretation | [descriptive/ARCHITECTURE.md](descriptive/ARCHITECTURE.md) |
| Fixed observation request, population, market derivation or provenance | [descriptive/OBSERVATION.md](descriptive/OBSERVATION.md) |
| Research-owned sample conversion | [descriptive/SAMPLE_CONVERSION.md](descriptive/SAMPLE_CONVERSION.md) |
| Statistics consumption or Research result association | [descriptive/STATISTICS_INTEGRATION.md](descriptive/STATISTICS_INTEGRATION.md) → [association contract](descriptive/RESULT_ASSOCIATION.md) |
| Published results, provenance, persistence, reader or producer-owned Layer projection | [Publication](PUBLICATION.md) → [Visualization contract](../ui_web/VISUALIZATION.md) |
| Capability description, pure preview or HTTP entry | [Capability publication](descriptive/RESEARCH_CAPABILITY.md) → [HTTP contract](../ui_http/products/research/http-contract.md) |
| ResearchPlan, Job / Batch control, statuses or result accounting | [descriptive/EXECUTION.md](descriptive/EXECUTION.md) |
| Numerical inputs, methods, results or statistical failures | [Statistics entry](../market_statistics/ARCHITECTURE.md) → [public contract](../market_statistics/CONTRACT.md) |

语义变更先更新 narrowest canonical authority，再修改实现；下层只能 specialize 上层 invariant。
缺失的研究方法决定必须显式记录并解决，不从旧实现、统计惯例或用户沉默推断。
Authority readiness 不等于 runtime readiness；当前有独立 Observation、Sample Conversion、Result Association
与 [Single Job Executor](descriptive/JOB_EXECUTION.md) Python API。
ResearchPlan / [Batch execution](descriptive/BATCH_EXECUTION.md) 已实现；bounded HTTP delivery
由 ui_http 发布，入口见 [USAGE.md](USAGE.md)。R01-A 另有 case-specific
[online application](descriptive/cases/futures_basis/ONLINE_APPLICATION.md)（WP7 Python
application/store、WP8-A HTTP 与 WP8-B Web Consumer 已实现；当前交付与未验证平台边界见 [Case scope](descriptive/cases/futures_basis/ROADMAP.md)）；它不属于 generic capability/Plan/Batch，也不创建通用持久执行身份。No Research CLI is implemented.
不恢复旧 framework、compatibility、mandatory persistence 或 generic engine。
Descriptive / Conditional 不相互 import，不通过共享基类或执行引擎耦合；不创建 Conditional 空框架。
Research 仅消费 Statistics public contract；不在 Research 重定义其类型或通用统计公式。
Converter 与业务结果关联属于 Research，Statistics 不获取市场数据或依赖 Research / DataLake / Snapshot。
未来实现按真实 case colocate，仅在实际复用需求成立时提取共享能力。
所有 Python tooling 从 repository root 使用唯一根环境。

## Scoped verification

Follow the [root verification policy](../AGENTS.md#verification-policy-user-decision-2026-11-14).
Select only directly affected business test files/cases. No default full-module or
cross-module regression, topology, browser, live-data or deployment acceptance.
Retain business invariants and fixtures; record unavailable checks as NOT VERIFIED.
Do not modify real market data or caches to satisfy tests.
