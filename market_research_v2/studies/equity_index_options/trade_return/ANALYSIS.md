# Option Trade Return analysis

继承 [Case architecture](ARCHITECTURE.md) 和 [Result](RESULT.md)。每个有效完成样本按介入日等权。统计只纳入同一组合的有效完成样本，保留全部合法极端值。

## 统计口径

- 公开候选与完成样本数、实际介入日期覆盖、观察边界和所有缺失、未完成及排除计数。
- 对成本率、退出价值率、名义收益率和权利金收益率使用 [Statistics 公共数值 API](../../../../market_statistics/CONTRACT.md)。主要结论使用名义收益率，提供均值、中位数、总体标准差和 P5/P25/P50/P75/P95/P99。成本与退出价值同时提供平均点数，支持各收益口径的明确单位。均值使用 Mean，分位数使用 Quantile 的 Type 7，标准差取 PopulationVariance 的平方根。
- 胜率为 `pnl_points > 0` 的完成样本比例，全损率为经验证的 `exit_value == 0` 的完成样本比例。以完成样本数为分母。连续 Moneyness 和自然日 DTE 报告样本数、均值、中位数、总体标准差与同组分位数。
- 使用 IntervalCount 构造收益分布，记录区间边界与频数。边界覆盖全部有效收益且严格递增。常数样本用包含该值的单个非零宽区间。空样本提供计数与状态，统计值和分布缺席。Statistics 只处理数值，金融指标和样本状态由 Case 解释。

## Benchmark 与参数扫描

Matched Benchmark 保持产品、方向、期限、行权价档位、退出规则、介入窗口、观察边界、数据资格和统计权重一致，仅以无条件介入替换条件谓词。首轮两者样本相同，共用一个统计结果。保留 `UNCONDITIONAL + AT_EXPIRY` 作为未来退出规则的基础参考。比较不同退出规则时，可按相同有效介入样本做配对比较，并披露双方覆盖及共同样本数。不同样本集合之间的均值差只作描述。

默认按 CALL、PUT × M0、M1、M2 × ATM、OTM 1–5，展开 36 个组合。用户可配置方向、期限和档位候选，包括 Q1–Q3、ITM 和更远正整数档位。单一产品、三个日期、收盘价格口径和基础准入固定。首轮介入和退出规则仅有上述取值。Moneyness 是样本属性。维度乘积、顺序、完整组合身份、失败隔离和 256 组合上限遵循 [Execution](../../../execution/ARCHITECTURE.md)。

共享准备事实由 Case 在请求内拥有。单组结果和 Sweep 中该组使用同一计算语义。每个组合公开状态、覆盖、统计及下钻引用。共用输入失败只传播给依赖该输入的组合。

## 交付与解释

先选产品与历史介入窗口及观察边界，再选方向、期限和行权价档位候选、确认介入与退出规则并运行 Sweep。主要展示按方向及规则切片的 Strike Rank × Expiry Slot 热力图、完整组合结果表。选中组合后下钻成本、名义及权利金收益、分布、Moneyness、DTE、覆盖状态、排除原因和原始交易样本。

后续 HTTP 以 [HTTP 产品契约](../../../../ui_http/HTTP_PRODUCTS.md)承接 Case 业务结果，Web 消费[生成类型](../../../../ui_web/contracts.md)并遵循 [Visualization](../../../../ui_web/VISUALIZATION.md)。金融收益、档位、样本有效性与 Benchmark 均由 Case 提供。

结果描述未对冲期权买方的历史收益及净成本。相互重叠的样本可共同依赖市场事实，不能据此推断独立同分布、连续账户净值、真实成交表现或纯 Volatility Risk Premium。本研究用于个人学习与研究，不构成投资建议。
