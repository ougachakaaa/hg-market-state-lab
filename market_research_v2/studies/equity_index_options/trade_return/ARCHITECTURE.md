# Option Trade Return

Case identity 为 `equity_index_options.trade_return`。本 Case 将完整历史市场事实组织为可复用的条件收益样本空间，供 [Equity Index Options Study](../README.md) 按金融特征与市场状态开展截面分析和统计比较。

最小坐标为 `Instrument × Trading Date`。Instrument 是真实挂牌合约，Trading Date 是该合约的日频市场观察日期。介入窗口内每个已知挂牌合约日均为候选坐标。同一合约可从不同日期成样，各样本追踪原合约，资金和持仓状态不在样本之间传递。

```text
DataLake Public Facts → Market Panel → Feature Computation
    → Market-dependent Conditions → Temporal Matching → Price Resolution
    → Return Computation → Return Dataset
    → Filter / Group By / Compare / Sweep → Statistics & Research Findings
```

Market Panel 是以真实合约和交易日索引的逻辑模型，包含市场行情、静态及生命周期属性和当时可知的衍生特征。Case 共享行情及条件序列。Entry Condition 筛选坐标，可以在计算前裁剪，也可以在生成收益后筛选。Exit Condition 决定退出日期，Price Function 解析价格，Return Computation 计算收益，Analysis 负责样本选择、统计和解释。逻辑职责可用轻量类型表达。物理存储、Python 类型及计算算法由后续实现按需要选择。

Case 依赖 DataLake 公共事实及 Statistics 公共数值 API。Case 衍生特征、信号与收益由 Case 拥有。[MO Option Chain](../../../../data_snapshot/src/data_snapshot/products/mo_option_chain/ARCHITECTURE.md) 独立拥有按目标日读取及展示期权链的 Snapshot 产品语义。

| 阅读入口 | 责任 |
| --- | --- |
| [DATA](DATA.md) | 市场事实、数据完整性、特征时序与到期结算准入 |
| [COMPUTATION](COMPUTATION.md) | 市场条件、日期匹配、价格函数与收益 |
| [RESULT](RESULT.md) | 结果身份、覆盖、状态与追溯 |
| [ANALYSIS](ANALYSIS.md) | 筛选、分组、Benchmark、Sweep、统计与解释 |
| [现行 HTTP 运行契约](../../../../ui_http/products/option_trade_return/http-contract.md) | 迁移期间已发布的交付行为 |

## 迁移与后续交付

本文及专题 Authority 定义目标研究语义。现行 Python 与 HTTP 运行时仍使用 Expiry Slot、Strike Rank 和 Strike Ladder 每日选约，并按 Slot × Rank × Call/Put 展开单组统计。上述选约坐标与 Sweep 已从目标语义退役。DataLake 挂牌完整性、合约生命周期验证及其他 Case、期货和 Snapshot 的语义继续遵循各自 Authority。

- **WP2 · Return Space Computation** 改造 Python 计算，退役旧选约模型。准备 Market Panel 与共享索引，实现市场条件、首次触发匹配、默认 Close 和正式到期结算。在当前环境使用真实 MO 数据验证完整样本空间及至少一个主动市场退出条件，例如 DTE 阈值。验证未知信号、无效价格、未完成与到期边界。评估计算和内存规模。
- **WP3 · Statistical Exploration & HTTP** 实现筛选、分组、统计、配对比较及 Matched Benchmark，确定大规模样本查询与追溯交付。硬切替换 Python 公共接口和 HTTP 契约、重新生成 OpenAPI 和 TypeScript，并关闭迁移差异。
- **WP4 · Interactive Research Workspace** 基于 WP3 发布契约构建工作台，支持研究范围、退出条件及价格口径配置、多维筛选、分布及二维热力图、对照组和原始样本下钻，并人工验收真实研究流程。WP3 完成前暂停基于旧接口的期权研究 UI 开发。
