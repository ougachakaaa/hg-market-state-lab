# Equity Index Options

本 Study 研究真实挂牌股指期权在不同金融属性、定价特征和市场状态下的未来收益分布与兑现能力。以实证资产定价和探索性统计为背景，优先观察完整分布及连续、可解释的特征区域，并考察关联的参数稳定性、时间稳定性和样本外有效性。

- [Option Trade Return](trade_return/ARCHITECTURE.md) 以一个或多个平等研究组比较真实合约日收益。各组指定准入、退出及价格口径，研究期限、虚实值程度、权利金成本、市场状态和退出条件对收益分布的影响。

Study 组织研究问题，Case 拥有金融语义、计算及结果。本研究关注收益分布及其条件，不包含组合构建、仓位优化、连续账户净值或订单驱动模拟。账户与持仓过渡的仓库边界见 [Market Backtesting](../../../market_backtesting/ARCHITECTURE.md)。参见 [Research V2 authority](../../ARCHITECTURE.md)。
