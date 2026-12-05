# Market Research V2 Agent Rules

继承[根 Agent 规则](../AGENTS.md)及[仓库 architecture](../ARCHITECTURE.md)，从 [V2 模块 authority](ARCHITECTURE.md) 确定 owning boundary。

研究设计从当前研究问题和现行公共契约出发。复用历史金融语义或算法须经用户明确授权后专项审查。

| 当前任务 | 进入 |
| --- | --- |
| 股指期货基差研究问题与优先级 | [Futures Basis Study](studies/futures_basis/README.md) |
| 股指期权研究与交易收益语义 | [Equity Index Options Study](studies/equity_index_options/README.md) |
| 基差条件远期收益、收益归因与参数敏感性语义 | [Basis Conditional Forward Return & Attribution](studies/futures_basis/conditional_forward_return/ARCHITECTURE.md) |
| 参数化研究执行的职责边界 | [Execution authority](execution/ARCHITECTURE.md) |
| 上游市场事实与调用要求 | [DataLake authority](../data_lake/ARCHITECTURE.md) → [Dataset catalog](../data_lake/DATASETS.md) → owning Dataset 公共契约 |
| 数值输入、方法、结果与失败语义 | [Statistics authority](../market_statistics/ARCHITECTURE.md) → [公共数值契约](../market_statistics/CONTRACT.md) |

## 默认开发路径

1. 从用户的自然语言研究问题出发。
2. 明确 Study 归属及 Case 边界。
3. 定义金融语义、计算口径和参数。
4. 确定所需的 DataLake 公共事实并核实 Dataset 与操作权限。
5. 设计 Computation 和 Result。
6. 按实际需要调用 Statistics。
7. 根据真实研究需求决定是否接入 Execution 和 Visualization。
8. 验证直接受影响的研究语义。

步骤用于引导设计，具体 Case 决定所需的文件和类型。语义变更先更新最窄的 canonical authority。涉及既有运行契约、跨模块依赖或需要用户决定的冲突，记录 `HUMAN_DECISION_REQUIRED`。

Python tooling 从仓库根目录使用唯一根环境。遵循根规则中关于 `_temp_docs/`、历史文档和 [scoped verification](../AGENTS.md#verification-policy-user-decision-2026-11-14) 的约束。
