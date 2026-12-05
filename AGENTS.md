# AGENTS.md

## Canonical module routing

The [repository mapping](ARCHITECTURE.md#canonical-module-identities) defines canonical filesystem and namespaces; all entry paths and local policies below use those identities.

## 适用范围与继承

本文件定义 `hg-market-state-lab` 的 repository-wide agent execution policy。进入子目录后，必须继续读取路径上最近的 `AGENTS.md`；local rule 在明确专门化本文件时优先。本继承规则只适用于执行政策，不允许下层 semantic authority 覆盖上层 invariant。

Repository-level Python runtime invariant 见 [ARCHITECTURE.md](ARCHITECTURE.md)，工作目录、启动方式与环境要求见 [README.md](README.md) 和 [DEVELOPMENT.md](DEVELOPMENT.md)。

## Progressive Disclosure

1. 先读根 [ARCHITECTURE.md](ARCHITECTURE.md)，只确定 owning module、顶层边界与 repository-level Python runtime/CLI ownership；CLI 使用与示例进入 [lab usage guide](ui_cli/README.md)（usage-only，不是 authority），CLI semantics 与 delegation 进入 [lab authority](ui_cli/ARCHITECTURE.md)，当前根开发环境与 runtime 状态再读 [DEVELOPMENT.md](DEVELOPMENT.md)。
2. 进入 owning module，读取其 local `AGENTS.md` 与 `ARCHITECTURE.md`：当前入口为 [data_lake/AGENTS.md](data_lake/AGENTS.md)、[data_snapshot/AGENTS.md](data_snapshot/AGENTS.md)、[Market Research V2](market_research_v2/AGENTS.md)、[market_backtesting/AGENTS.md](market_backtesting/AGENTS.md)、[market_algorithms/AGENTS.md](market_algorithms/AGENTS.md)、[market_statistics/AGENTS.md](market_statistics/AGENTS.md)、[ui_http/AGENTS.md](ui_http/AGENTS.md) 与 [ui_web/AGENTS.md](ui_web/AGENTS.md)。金融研究进入 V2。`market_statistics` 已有独立 Python numerical runtime；`market_backtesting` 拥有 Position-Driven Core V1 与 W2 Policy；当前支持范围与限制从其 module authority 进入；`market_modeling` 尚无 local policy 或 module authority，不得预先创建内部设计。
3. 按 local catalog 或 architecture 进入相关 bounded-context entry。
4. 只读取当前任务需要的 specialized authority；不默认加载 sibling product 或其他模块文档。

Repository-root operational Tasks / Runs / Gates and shared execution evidence enter
[workbench/AGENTS.md](workbench/AGENTS.md). Workbench is outside the business/interaction
module taxonomy; continue into business authority only when an approved Task needs it.

独立 Developer Tool 从 [Tools catalog](tools/README.md) 进入，再按任务读取对应 Tool 的契约。

`_temp_docs/` 不属于 repository authority，不参与上述导航链。除非任务明确指定其中某个文件，否则不得读取、引用或把其内容当作项目事实；需要固化的内容必须先与当前 authority reconciliation，再写入正式 authority。

## Current Workspace First / Environment Parity

- Windows Native 与 WSL/Linux 是平等的一等开发和运行环境。默认任务范围是当前实际工作仓库，包含其源码、运行环境、依赖、配置、DataLake、缓存和运行产物。
- 当前仓库遇到运行问题时，依据现行 Authority 在同一仓库准备数据、安装依赖、修复环境或重建兼容缓存。另一份仓库、worktree 或操作系统的可用性不能成为切换执行环境或替代当前环境验收的依据。未经用户明确要求，不修改其他环境的代码、配置、缓存或运行状态。
- 各环境遵循相同的业务语义、公开接口、数据契约、版本兼容规则和验收标准。允许平台专用命令或实现。禁止将其他环境的绝对路径、用户目录、解释器或缓存位置作为运行时默认依赖。
- 默认在当前环境按 scoped verification policy 验证。环境平等不要求普通改动执行双平台全量回归。当前环境若受不可解决的外部依赖、平台能力或权限限制，报告具体阻塞和未验证范围。

当前平台的启动及缓存恢复操作见 [DEVELOPMENT.md](DEVELOPMENT.md)。

## Static Demo release routing

用户要求发布静态 Demo、指定来源分支更新 Demo 或更新 Demo 作品集时，进入
[Demo Release Agent Workflow](ui_web/demo/release/RUNBOOK.md)，并遵循
[ui_web Agent Rules](ui_web/AGENTS.md)。该流程规定发布准入、分支集成、失败停止与线上验收。

## Progressive Disclosure：Authority authoring

Progressive disclosure 同时约束已有 authority 的读取和新 authority 的创建、落位与扩展。执行 Semantic Decision Encoding、authority design / reconciliation、新 module / product / capability / study / dataset authority 落位或已有 authority 的较大扩展时，必须判断新语义应进入现有 authority，还是已经形成独立 concern，需要下层专题文档或 catalog；不得默认追加到最近的 `ARCHITECTURE.md`。

拆分依据是 semantic ownership 与任务读取路径，不设机械的行数或 KB threshold。当文档同时拥有可独立变化的 concern、不同任务只需要其中一部分、上层开始承载大量 schema / operation contract / workflow / formula / protocol / implementation-oriented invariant、新内容形成稳定 bounded contract、局部任务必须加载大量无关语义，或 catalog / module entry / specialized contract 层级已自然出现时，应主动考虑拆分。

上层 authority 应尽量只保留 identity / purpose、ownership、stable boundaries、critical invariants、dependency direction、navigation 与选择下一份文档所需的最小上下文。专题 schema、contract、workflow 与具体 product semantics 应归属 narrowest canonical authority；下层只能在上层 invariant 内 specialize 或 constrain。

对于用户已确认的较大设计语义，Agent 必须主动组织合理 authority topology，不等待额外的拆分请求，也不为了避免创建文件而强行合并独立 concern。只有真实、稳定、可独立消费的 authority concern 才建立新层级；不得为形式过度拆分、把每个小概念拆为文件，或为尚不存在的需求预建 framework / abstraction。目标路径为：

```text
stable top-level entry
    ↓
module / bounded-context navigation
    ↓
specialized authority / contract
    ↓
implementation details
```

较大的 authority 落位结束前，必须自检：

- 能否从稳定入口逐层发现所需语义，局部任务是否仍须加载大量无关内容。
- 同一语义是否有唯一 canonical owner，specialized details 是否泄漏到上层。
- 新文档是否拥有独立 semantic responsibility，navigation / inheritance / ownership 是否明确。

已经明显需要的拆分必须在本次 authority 落位中完成，不将“未来再整理文档”作为默认 deferred work；真正需要新 semantic decision 的 gap 应明确记录，不以文档重组发明业务语义。

## Documentation Lifecycle

Git preserves history; the working tree preserves only currently effective knowledge.
Keep current authorities, contracts, operational guides, active plans and necessary verification instructions, with one canonical owner per concern.
Before deleting superseded designs, completed work packages, diaries or redundant acceptance records, extract indispensable current semantics into their existing owner and repair inbound references.
Do not create history/archive replacements or permanent task reports by default; update current authority and close resolved Issues with commit evidence.
Preserve binding correctness, security, recovery and reproducibility requirements regardless of age; report `HUMAN_DECISION_REQUIRED` for genuine unresolved conflicts.
This policy supersedes historical Markdown retention instructions for obsolete documentation; runtime evidence/data integrity contracts remain binding.

### Hard Retirement

当前工作树描述当前有效系统，历史实现与设计由 Git 保留。用户明确指定硬退役后，
先解除仍然有效的外部业务依赖，再删除退役范围内失效的源码、Authority、测试、契约和配置，
修正活跃导航与引用。历史追溯使用 Git，不引入 Legacy、Deprecated、Archived 目录、
旧版兼容机制或永久迁移记录。临时任务计划在任务完成后退出工作树。
硬退役授权限于用户指定的范围；本地运行数据继续适用下文的数据保留与清理规则。

## Product Exploration Principle

Prototype uncertain UI and product interactions before over-designing. Humans steer; Codex implements.
Explore, observe and converge, then encode accepted semantics in their canonical authority.
Preserve business correctness, data integrity and accepted invariants; choose the smallest useful implementation and avoid unnecessary complexity.
This is guidance, not an additional mandatory workflow.

## Pre-production Publication / Run retention

**用户已明确决定：本项目尚未正式投产；只有用户后续明确宣布投产，才进入 Production 数据保留阶段。** 公开 GitHub 仓库、GitHub Pages Demo、`production` 配置模式、CI 通过或阶段验收，均不构成投产宣告。Agent 不得自行推定已经投产。

- 正式投产前，仓库自身开发环境中，阻碍升级、更新或退役的旧运行数据和派生产物可定向删除、重置或重建。适用范围包括历史 Run、Publication 和其他仓库自有开发期执行产物。旧记录不要求迁移、保留、向后兼容或自动恢复。不得为保留这类阻塞数据引入兼容存储或迁移框架。
- 这是一项**开发期数据保留策略及针对性清理授权**，不是允许随意删除所有文件。执行破坏性操作前必须辨认具体 store root、所属环境与清理范围；不得波及源码、Authority、已提交的正式证据、原始/外部市场数据、DataLake 数据集缓存、凭证、其他用户/环境的数据或不明确归属的目录。不得在没有明确业务需求时增加启动即自动清库的行为；实施清理后在任务报告中说明实际删除范围。
- 此规则只放宽**历史开发数据的保留义务**，不放宽运行中的业务契约、发布身份/引用一致性、权限隔离、完整性验证、安全约束或 Public Demo 真实数据与授权门槛。
- 用户明确宣布投产后，本项破坏性清理授权立即失效；任何生产数据删除、清库或不兼容存储切换，均须重新制定数据保留/迁移方案并获得明确批准。

### Run Version Isolation & Sealing Policy

开发期 Run 的默认不兼容升级策略是显式递增 Run Contract Version，为当前版本分配独立存储。
当前运行时只创建、执行、恢复和查询当前版本。切换前确认旧存储写入者已退出，封版后原地
保留旧数据库及 sidecar 的原始字节。历史存储不参与当前启动验证或 Recovery，也不自动
删除、转换或迁移。当前运行时不保留旧算法、业务 DTO、Reader Profile 或迁移链。未来如
确有需要，由独立的可选只读 Reader 显式指定历史版本与 Run ID。

未知版本和存储损坏分别诊断。当前版本存储损坏必须失败关闭，禁止用版本递增绕过校验。
阻碍升级、更新或退役的开发期旧数据遵循上文的定向清理授权。正式投产后的保留与升级政策另行审查。

## Repository-wide Rules

- 清理操作被执行工具以 `blocked by policy` 等策略拒绝时，不得仅报告受阻并留下产物不作交接。对于已经核实归属、用途和可删除性的临时或无用产物，必须向用户提供可直接执行的删除命令，注明执行目录、准确目标与影响范围，并明确尚未删除；由用户执行清理。Windows 命令使用 PowerShell `Remove-Item -LiteralPath`，递归删除前核实绝对路径和清理边界；不使用宽泛通配符，不波及用户改动、凭证或正式证据。不确定可删除性的内容先澄清，不得把“无用”作为未经核实的删除依据，也不得更换工具或语言绕过策略拒绝。
- 不得提交真实 API Token、密码或其他敏感信息。
- 涉及数据含义、输出结构、职责边界或 workflow 语义的变更，先更新 narrowest canonical authority，再修改实现。
- 新建或调整 DataLake 消费流程时，遵循 [DataLake 消费端默认准备策略](ARCHITECTURE.md#datalake-消费端默认准备策略)。
- 实现必须遵循当前 authority；发现代码、同级文档或上下层 authority 不一致时，显式 reconciliation，不得静默选择或创建另一套语义。
- 下层 semantic authority 只能在上层边界内 specialize 或 constrain，不能静默推翻上层 invariant。
- Python dependency installation、resolution 与 Poetry tooling 必须从 repository root 使用唯一环境；进入 owning module 只切换 semantic authority，不切换 Python project 或虚拟环境。
- Repository runtime configuration（`TUSHARE_*`、`LAB_AUTH_*` 等）只从 process environment 或 repository root `.env` 经 `lab_config` 读取；process environment 优先。不得在模块内建立 `.env`、独立 dotenv 读取或直接 `os.environ` 配置读取；tracked template 是根 `.env.example`。细节与验证见 [config Agent Rules](config/AGENTS.md)。
- 根 `.venv` 是 repository 唯一 Python environment；不得保留 module-local `.venv`。共享 dependency graph 或根 `.venv` 不构成 cross-module import permission；跨模块依赖仍必须遵守 public boundary、稳定依赖方向与 architecture tests。
- 优先采用满足当前 authority 与任务要求的最小实现，不为假设需求引入框架、抽象或业务概念。
- Verification follows the scoped policy below; review the complete diff before committing.

## Verification policy (user decision, 2026-11-14)

Verify only the behavior directly changed by this task. This policy supersedes older
full-suite, cross-module, Browser Matrix, topology and release-readiness instructions
for ordinary development, including historical acceptance documents.

- Documentation-only changes require diff/semantic review, not business tests.
- Select individual test files or cases for changed behavior; never expand automatically
  to a whole module, consumers/producers, the repository or an entire website.
- Run Build, Contract Check or type checking only when the changed entry, wire contract
  or types require it. Do not run all checks as a fixed pre-commit checklist.
- Architecture/source-layout scans, document links/reachability, retired-path checks,
  repeated static isolation builds, Browser/E2E matrices, real-data, deployment and
  platform-specific checks are MANUAL ONLY. Do not run them unless the user explicitly
  requests them. Do not reinstall browsers, add system dependencies or start external
  services just to satisfy ordinary task verification.
- Full regression is manual only. Do not automatically restore any disabled check,
  broaden mandatory coverage or introduce a new system-level gate without user direction.
- An unsupported environment stops that check: report NOT VERIFIED and continue ordinary
  development. Unrelated failures and ignored build-output cleanup do not block commits
  or the next task. Real regressions in directly changed business behavior must be fixed.
- Never label an unrun check PASS. Do not label the whole task BLOCKED because an unrelated
  diagnostic or unavailable environment did not pass. Actual publication still requires
  its own working build/artifact; this policy does not authorize a broken deployment.
- After a directly related fix, rerun the failed case only. Do not rerun a complete suite
  to chase green. Keep verification reporting short and review the diff before committing.

Commands and manual-only inventory: [verification guide](DEVELOPMENT.md#verification-policy).

## Personal study and research (user decision, 2026-11-15)

This project is for personal study and research. Unless the user explicitly requests it,
agents must not investigate data distribution authorization or make it an execution
or publication gate. Preserve truthful source disclosure, investment disclaimers,
credential/private-data safety and artifact integrity. This supersedes conflicting
Demo publication-policy requirements; it does not assert third-party permission.
