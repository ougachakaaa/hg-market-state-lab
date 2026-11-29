# Market Research V2 Execution authority

Execution 是可选的、业务无关的参数化执行边界。ResearchPlan 表达针对某个 Case 的参数化研究需求。Case 可以独立执行。

Execution 按明确规则展开候选参数组合，调用 Case 的参数校验与组合筛选能力，调用 Case 执行入口，管理执行顺序及状态，并汇总执行结果与失败信息。

Case 保有参数金融语义、公式、数据获取、统计样本、方法选择及业务结果结构的所有权。Execution 将 Case 的业务结果作为整体汇总，禁止解释或重组其中的内容。Execution 不直接依赖 Statistics。

ResearchPlan schema、Case Protocol、Executor API 和参数组合表达方式由首个真实 Case 的需求逐步确定。WP1 仅确立职责边界。
