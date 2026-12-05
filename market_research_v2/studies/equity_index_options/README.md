# Equity Index Options

本 Study 研究真实挂牌股指期权的历史买方成本、退出价值与收益分布。以历史交易日为候选样本，比较不同合约期限和行权价档位，并保留每个统计结果对应的交易样本。

- [Option Trade Return](trade_return/ARCHITECTURE.md) 定义独立单笔交易的研究口径，首轮采用无条件收盘介入和持有至到期，主要入口为参数扫描。

Study 组织研究问题。Case 拥有其金融语义、计算及结果。参见 [Research V2 authority](../../ARCHITECTURE.md)。
