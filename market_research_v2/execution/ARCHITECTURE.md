# Market Research V2 Execution authority

Execution 是可选的、业务无关的参数化执行边界。ResearchPlan 表达针对某个 Case 的参数化研究需求。Case 可以独立执行。

Execution 按明确规则展开候选参数组合，调用 Case 的参数校验与组合筛选能力，调用 Case 执行入口，管理执行顺序及状态，并汇总执行结果与失败信息。

Case 保有参数金融语义、公式、数据获取、统计样本、方法选择及业务结果结构的所有权。Execution 将 Case 的业务结果作为整体汇总，禁止解释或重组其中的内容。Execution 不直接依赖 Statistics。

## ResearchPlan 与参数组合

首个驱动本契约的 Case 是 [Basis Conditional Forward Return & Attribution](../studies/futures_basis/conditional_forward_return/ARCHITECTURE.md)。该 Case 声明可遍历维度（`basis_range`、`forward_horizon`）并拥有这些参数的业务含义；Execution 只消费 Case 声明的维度，不解释 Basis、Index、DTE、收益或归因。

ResearchPlan 表达：

- Case 身份。
- `fixed_parameters`：本次研究固定不变的 Case 参数，例如品种、介入日期范围与 DTE 区间。
- `axes`：一个或多个可遍历维度，每个维度按 Case 声明的维度名称给出有序、非空的候选值列表。维度值是该 Case 参数模型中的完整取值；`basis_range` 这类组合值成对出现，Execution 不拆分、不重排、不做数值插值。

固定参数与每个维度的一个候选值组合后，必须构成该 Case 的完整请求。

## 展开、顺序与结果

1. 组合是各维度候选值的笛卡尔积，顺序为维度声明顺序 × 候选值给定顺序。固定参数在所有组合中相同。
2. 每个组合交给 Case 的参数校验与执行入口，构成一个独立研究单元。Execution 不为组合生成金融解释，不做业务语义去重；即使两个组合在 Case 参数归一化后等价，也分别执行，并必须得到一致结果。
3. 单个组合的结果必须与「相同参数下独立执行该 Case」完全一致；Execution 不得改变 Case 的样本集合、参数语义或统计结果。
4. Execution 不计算或重组任何业务统计，不跨组合求均值、求差、求交、排序或评分。参数结果表、热图与敏感性曲线由展示层从 Case 结果中选择与排列；归因、稳定性与共同样本比较的语义属于 Case，见其 [Analysis](../studies/futures_basis/conditional_forward_return/ANALYSIS.md)。
5. 结果按展开顺序保存每个组合的完整参数与状态（成功、空样本、失败）。成功组合携带 Case 返回的完整业务结果。参数与结果的对应关系是公开结果的一部分，不依赖展示层再生成。

## 失败与资源

- 结构非法的 plan（空维度、未知维度名、重复维度名、空候选值列表、同一维度内重复候选值）返回 `invalid_request`，不执行任何组合。
- 单个组合的参数非法、覆盖不足、上游不可用、计算失败或空样本，记录为该组合的状态与失败类别，保留其完整参数；其他组合继续执行。Execution 不把组合失败升级为整个 plan 失败，不以零值或截断结果替代失败组合。
- 当前组合数量上限为 256。超过上限的 plan 在任何组合执行前返回 `resource_limit_exceeded`，不返回截断矩阵。
- 通过 plan 结构与组合上限校验后，Case 可在单次请求内准备只读市场事实与确定性索引，并供有效组合共享。需要同一份事实的组合复用准备结果，避免按组合重复获取或构建同一数据范围。准备失败受影响的组合仍各自保留完整参数与失败类别，其他组合继续执行。
- 组合计算与业务结果隔离。同一参数使用相同事实独立执行或通过 plan 执行时，结果语义一致。准备上下文由 Case 拥有，生命周期止于本次请求；Execution 不缓存、持久化或跨 plan 复用 Research Run。

具体 Python 类型、Case Protocol 与执行入口签名由实现阶段在本文语义内固定。本文不建立通用 DSL、调度器、并行框架、插件系统或独立金融 Case。

迁移期间，Option Trade Return 的现行 Slot × Rank 运行时使用
`market_research_v2.execution` 的 `Axis` 和 `expand_axes`。该接入随 WP3
公共接口硬切关闭，目标研究及后续分工见 [Case authority](../studies/equity_index_options/trade_return/ARCHITECTURE.md)。
Execution 的通用组合契约继续按本文定义。
