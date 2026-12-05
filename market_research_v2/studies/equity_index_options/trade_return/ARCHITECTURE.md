# Option Trade Return

Case identity 为 `equity_index_options.trade_return`。本 Case 供 [Equity Index Options Study](../README.md) 比较真实挂牌股指期权在不同条件下的收益分布。最小研究坐标为 `Instrument × Trading Date`。同一真实合约可从不同日期成样，各样本沿原合约匹配退出。账户、组合、订单及持仓状态不参与研究。

## 研究请求与研究组

一次 Research Request 定义一个公共研究范围和一个或多个平等的 Research Group。组是用户定义一项独立条件收益研究的最小操作单元。各组继承同一真实股指期权产品、入场窗口和观察上界，Case 固定日频、买方和有效完成交易逐笔等权。Call/Put 是每组用于准入的真实合约类型。公共日期及覆盖约束见 [DATA](DATA.md)。

每组具有请求内唯一身份和用户可指定的显示名称，独立定义标准准入、附加市场条件、退出条件、入场价格函数和主动退出价格函数。各组使用相同的计算路径，入场坐标允许重叠。组身份贯穿请求、结果、统计和样本追溯，生命周期随请求。

用户先设定公共范围，再添加、复制、编辑或删除研究组，提交至少一组，查看独立统计及并列比较。前端使用后台公开的条件及价格函数描述收集选择与参数。具体业务配置见 [COMPUTATION](COMPUTATION.md)，展示与比较见 [ANALYSIS](ANALYSIS.md)。

## 先准入，后计算

```text
Research Request → Shared Market Preparation → Market Panel / Required Features
    → 每组：检查准入候选 → 解析所需入场价、完成准入判定
    → 仅对合格坐标匹配退出 → 解析退出价值 → 计算收益 → 汇总组统计
    → Multi-group Comparison
```

Market Panel 是按真实合约和交易日索引的逻辑模型，包含行情、静态及生命周期属性与所需衍生特征。Case 在请求内共享 DataLake 公共事实、行情索引、等价特征及信号序列。收益样本集合来自各组本次执行，可按相同组定义重新计算。无需全量收益预计算、跨请求收益缓存、持久化数据集、研究会话或独立查询服务。物理表示由实现按需选择。

Case 通过 DataLake 公共服务读取市场事实，通过 Statistics 公共 API 计算数值统计。Case 拥有研究条件、价格解析和衍生收益。[MO Option Chain](../../../../data_snapshot/src/data_snapshot/products/mo_option_chain/ARCHITECTURE.md) 独立拥有期权链 Snapshot 产品语义。

| 阅读入口 | 责任 |
| --- | --- |
| [DATA](DATA.md) | 请求内共享市场准备、时序、完整性与到期结算准入 |
| [COMPUTATION](COMPUTATION.md) | 组准入、条件与价格函数、日期匹配和收益 |
| [RESULT](RESULT.md) | 请求及组结果身份、覆盖、失败和有界追溯 |
| [ANALYSIS](ANALYSIS.md) | 多组统计、比较、可选参照和解释 |
| [现行 HTTP 运行契约](../../../../ui_http/products/option_trade_return/http-contract.md) | 迁移期间已发布的交付行为 |

## 迁移与后续交付

Python Case facade 的 `execute_groups(ResearchRequest)` 按本文及专题 Authority 执行平等研究组，每个 `ResearchGroup` 对真实合约日独立生成结果。同次执行的市场事实、索引及特征由 Case 共享。

现行 HTTP 暂时消费 `execute`、`execute_sweep`、`get_metadata` 与 `TradeReturnRequest`、`TradeReturnPlan`、`TradeReturnMetadata`、`TradeReturnResult` 及其附属 DTO。这条短期路径维持 Expiry Slot、Strike Rank、Strike Ladder、Sweep Axis、旧单组统计投影和旧 trace 引用上限。DataLake 挂牌完整性、合约生命周期和其他 Case、期货及 Snapshot 的语义继续遵循各自 Authority。

- **WP2 · Multi-group Return Computation** 在 Python 提供标准准入、标的历史收益条件、DTE 阈值退出、正式到期结算和 OHLC 估值。组级结果保留覆盖、诊断及可追溯收益样本。
- **WP3 · Multi-group Statistics & HTTP** 统一组统计、比较、属性分布、覆盖、失败和有界追溯，公开条件及价格函数描述。硬切 Python 公共接口及 HTTP 契约，重新生成 OpenAPI 和 TypeScript，删除上述短期入口、专属 DTO、旧选约、Sweep、追溯上限和只服务旧结果的投影。
- **WP4 · Multi-group Research Workspace** 基于 WP3 契约配置公共范围及研究组，支持组的增删改和复制、由后台描述驱动的配置、多组提交、并列比较、分布观察及样本下钻，人工验收真实研究流程。WP3 完成前暂停基于旧契约的期权研究 UI 开发。
