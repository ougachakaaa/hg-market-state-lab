# Option Trade Return

Case identity 为 `equity_index_options.trade_return`。研究问题是在历史交易日，按指定期限与行权价档位买入一张真实股指期权，按指定规则退出时，其介入成本、收益及概率分布如何。

每个候选交易日与参数组合构成独立研究单位。样本允许重叠，各自跟踪同一张真实合约，资金、账户和持仓状态不在样本之间传递。样本定义独立并不蕴含统计独立同分布。连续策略、组合、账户与持仓过渡归 [Market Backtesting](../../../../market_backtesting/ARCHITECTURE.md)。

Case 拥有数据准备、每日选约、介入观测、退出估值、样本筛选与统计。单组合是独立计算单元，Sweep 复用其业务结果。依赖方向为 Case → DataLake 公共事实、Case → Statistics 公共数值 API。Slot 和 Strike Rank 是 Case 内选约语义。现有 [Futures Slot Resolution](../../../../market_algorithms/futures/SLOT_RESOLUTION.md) 按期货挂牌结构工作。

[MO Option Chain](../../../../data_snapshot/src/data_snapshot/products/mo_option_chain/ARCHITECTURE.md) 拥有按目标日读取和展示期权链的 Snapshot 数据产品。Option Trade Return 通过 DataLake 公共服务准备历史研究事实，独立拥有选约、样本资格及收益语义。

| 阅读入口 | 责任 |
| --- | --- |
| [DATA](DATA.md) | 公共事实、数据准备、观测边界与到期结算准入 |
| [COMPUTATION](COMPUTATION.md) | 期限与行权价、介入与退出、收益公式 |
| [RESULT](RESULT.md) | 参数、样本、失败及同次执行追溯 |
| [ANALYSIS](ANALYSIS.md) | 统计、Benchmark、Sweep 和交付口径 |
| [Execution](../../../execution/ARCHITECTURE.md) | 通用参数组合展开、隔离与聚合 |
| [HTTP](../../../../ui_http/products/option_trade_return/http-contract.md) | Metadata、同步单组及 Sweep 的正式交付 |
