# Strategy Research

每项候选投资策略拥有一棵研究树。树以固定策略和基准组织研究维度，独立 Study 可被多项策略复用。研究人员和 Agent 通过仓库中的结构化文档维护地图。

- [地图契约与维护指南](MAP_CONTRACT.md)定义节点、关系、证据与新增 Study 的操作。
- [地图定义](map.json)和 [JSON Schema](schema.json)共同供 Online `/roadmap/:strategyId` 与 Static Demo `#/roadmap/:strategyId` 使用。
- [研究方法论](METHODOLOGY.md)提供可选的研究职责和证据审阅背景。

[Research](../../market_research/ARCHITECTURE.md)、[Statistics](../../market_statistics/ARCHITECTURE.md) 和 [Backtesting](../../market_backtesting/ARCHITECTURE.md) 保有各自结果与业务契约的所有权。

## Market Research V1 硬退役目标

WP2 保留策略、节点关系、独立 Study 的研究目标和问题，并从有效地图定义清除 V1 source、workspace、result/report 和 Demo Bundle 引用。`study-basis-historical` 的证据和结论改为 `pending`，原有 V1 分析项改为 `planned`。`implementation` 保持 `partial`，通过 repository `source` 指向 [Annualized Basis Distribution](../../market_research_v2/studies/futures_basis/annualized_basis_distribution/ARCHITECTURE.md)，说明当前 Case 的范围仅覆盖该 Study 的年化基差率分布子问题。证据状态须有现行契约要求的具体 result 或 report 支撑。V2 Case 为 Online-only，因此本次以 repository source 提供上下文，继续使用现行 [Reference Contract](MAP_CONTRACT.md#状态与证据) 和共享静态路由校验。当前地图在 WP2 切换前仍消费现行 V1 证据。
