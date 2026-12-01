# Basis Conditional Forward Return & Attribution

本 Case 属于 [Futures Basis Study](../README.md)，继承 [Market Research V2](../../../ARCHITECTURE.md) 的 Case 边界，并沿用 [Annualized Basis Distribution](../annualized_basis_distribution/ARCHITECTURE.md) 已交付的基差、年化与 DTE 口径。它是 Futures Basis Study 的第二个 Case，承接已经完成的年化基差分布，研究以初始年化基差为介入条件、持有固定交易日数的期货多头远期收益及其来源。

展示名称：**Basis Conditional Forward Return & Attribution**（基差条件远期收益与归因）。

## 研究问题

> 当股指期货处于指定的年化基差区间时介入，持有指定数量的交易日，未来期货收益如何分布？其收益来自基差变化还是指数涨跌？这种介入条件是否相对于可比基准具有收益优势？

研究对象是单一股指期货品种的真实普通月合约。一条样本是一次完整的固定窗口持有，身份为 `contract_code × entry_trade_date × forward_horizon`。第一版只使用 Close-to-Close 口径、介入日正 DTE 和固定持有周期；不包含移仓、OHLS 全部价格类型、保证金收益、杠杆、融资成本、手续费或滑点。

## 研究语义与职责

| 概念 | 本 Case 的口径 | 语义所有者 |
| --- | --- | --- |
| Entry Condition | 介入日 `t0` 的 signed annualized basis rate 落在指定闭区间。年化基差只使用 `t0` 当日已知信息计算。 | 本 Case（[Computation](COMPUTATION.md)），基差与 DTE 公式沿用 sibling Case |
| Forward Horizon | `t0` 之后第 N 个 CFFEX 开市日，N 为以交易日为单位的固定持有周期。 | 本 Case（[Data](DATA.md)） |
| Forward Return | 期货多头在 `[t0, t1]` 的 Close-to-Close 名义收益 `(F1 − F0) / F0`，分母为初始期货名义本金。 | 本 Case（[Computation](COMPUTATION.md)） |
| Attribution | `basis_contribution + index_contribution`，两者与综合收益来自同一实际合约、同一 `t0`、同一 `t1`。 | 本 Case（[Computation](COMPUTATION.md)） |
| Statistics | 每个有效 `contract_code × entry_trade_date × forward_horizon` 样本等权的描述统计。 | 本 Case 编排；数值方法由 [Statistics](../../../../market_statistics/ARCHITECTURE.md) 拥有 |
| Parameter Sweep | 按参数空间展开多组合法研究组合并汇总结果。 | [Execution](../../../execution/ARCHITECTURE.md)，业务无关 |
| Sensitivity / Robustness | 参数变化、历史分段与收益离散程度之间的研究解释。 | 本 Case（[Analysis](ANALYSIS.md)） |

Attribution 是 Case 的固有业务语义，不是用户可自由选择的统计方法。用户只选择研究参数，不理解也不配置归因公式。后续新增指数相关因子时，可以沿用「介入条件 + 未来收益 + 收益归因」的认知模型扩展，但本专项不实现多因子研究，也不建立通用因子框架。

## 核心口径摘要

```text
Basis(t)        = Futures Close(t) − Index Close(t)
annualized entry basis rate = Basis(t0) / Index Close(t0) × 365 / DTE(t0)
futures_return  = (F1 − F0) / F0
basis_contribution = (B1 − B0) / F0
index_contribution = (S1 − S0) / F0
futures_return  = basis_contribution + index_contribution
```

负值为贴水，正值为升水。365 为固定自然日基准，DTE 为 `(delist_date − trade_date).days` 的自然日；两者与 sibling Case 完全一致，不重新定义。参数合法性、样本构造、公式运算顺序、基准与统计编排见 [Computation](COMPUTATION.md)；日期、行情准入与排除见 [Data](DATA.md)。

## 核心 Invariants

1. 介入条件只能使用介入时已知的信息。初始年化 Basis、初始 DTE 与样本资格均在 `t1` 行情参与之前确定，禁止用未来状态重选样本。
2. 样本保留实际合约与终点交易日。禁止使用主力连续序列、Slot 切换、其他实际合约替代或移仓。
3. 同一条样本的期货行情与指数行情必须在相同日期完成匹配；Basis 与 Index 归因必须来自同一 `t0`、同一 `t1`、同一实际合约上下文。
4. 每条原始样本满足 `futures_return = basis_contribution + index_contribution`；综合收益由 `F0`、`F1` 独立计算并可独立核验，禁止由两个归因分量反推，也禁止由两个独立收益分布、分位数或统计结果拼接综合收益分布。
5. 参与综合收益、两侧归因与 `index_return` 统计的样本集合完全一致。`index_return = (S1 − S0) / S0` 只作指数自身涨跌幅描述，不进入归因恒等式，不得与 `index_contribution` 混用。
6. 固定持有周期不得缩短。行情不得前向填充、零填充或替换合约；合同生命周期不足的样本排除，而不是制造有效样本。
7. 年化 Basis 只作介入条件，其变化量不是实际基差收益。基差收益使用 `B1 − B0` 的期货价格点差除以 `F0`。
8. 收益统计默认不裁剪头尾样本，不自动删除合法的极端收益；合法空样本不返回伪造的零收益统计。
9. Benchmark 与条件组共享品种、历史介入区间、DTE 筛选、持有周期、行情准入、收益口径与统计权重，唯一差异是不施加目标年化 Basis 区间。
10. 第一版采用有效样本等权。不同介入日期数量不等于统计独立样本数量：同日多个合约与重叠持有窗口使样本相关，Case 不主张独立同分布，也不提供统计显著性推断。
11. Close-to-Close 是理想价格条件下的研究口径，不代表观察到当日收盘信号后一定可以按同一收盘价成交，也不代表策略净值或因果效应。

## 用户操作模型

页面围绕以下认知路径展开，不要求用户理解数据处理或归因公式：

**设置介入条件 → 设置持有周期 → 执行研究 → 查看收益 → 理解收益来源 → 调整参数。**

- **单组研究**。用户配置研究品种、历史区间、年化 Basis 区间、初始 DTE 区间与持有周期；系统展示综合收益统计及分布、Basis / Index 收益归因、Benchmark 与增量收益、有效样本信息和原始样本追溯。
- **参数组合研究**。用户为 Basis 区间、持有周期等参数定义多个候选值；系统展示 Parameter Result Table、Parameter Heatmap、Sensitivity Curve、Attribution Heatmap、样本数量与覆盖率、跨历史区间稳定性以及收益—风险关系。矩阵单元格必须可追溯到明确的参数组合及对应研究结果。

本轮只定义业务展示语义与用户操作模型，不实现 UI，也不提前固化尚未验证的视觉布局。展示口径见 [Visualization](VISUALIZATION.md)。

## 公共应用边界与交付阶段

本 Case 的公共应用边界是同步、transport-neutral 的只读 Metadata 查询与一次执行入口：一次 Execute 接受一组完整参数并返回完整业务结果（条件组、Benchmark、增量、样本信息与同次执行追溯）。Case 独立执行，不依赖 Execution 即可完成单组研究；参数组合由 Execution 展开后逐个调用同一执行入口。

- WP2 交付单组研究的计算、统计、HTTP、Web 展示与样本追溯闭环，并建立本 Case 的 HTTP / Web authority。
- WP3 通过 [Execution](../../../execution/ARCHITECTURE.md) 交付参数组合执行、结果矩阵、参数敏感性与收益归因比较。
- WP4 交付跨历史区间稳定性、共同样本比较、机会覆盖分析与专项验收。

本 Authority 只锁定语义，不预建空壳模块、HTTP 契约、Web 组件或持久化结构。HTTP / Web 交付在对应阶段从其 [HTTP catalog](../../../../ui_http/HTTP_PRODUCTS.md) 与 Web feature 入口增加。

## 与既有 Authority 的 Reconciliation

- **基差口径**。沿用 [Annualized Basis Distribution](../annualized_basis_distribution/ARCHITECTURE.md) 的 `Basis = 期货价格 − 指数参考价格`、`Basis Rate = Basis / 指数参考价格`、自然日 DTE、正 DTE 与 `365 / DTE` 简单线性年化，负值表示贴水。本 Case 固定使用 close 口径，不增加价格类型参数。
- **样本单元不同**。sibling Case 的样本是单个合约日观测；本 Case 的样本是两点固定窗口路径，需要介入日与终点日两次同日配对。因此终点侧不能套用单点观测的取样语义，见下一条。
- **覆盖与排除的分工**。sibling Case 将「未发布或缺失必要日线」整体归为 `coverage_insufficient`。本 Case 仍把 Dataset 覆盖不完整作为执行前置失败；但在已证明完整的指数窗口内，某个 CFFEX 开市日不存在同日普通指数日线属于市场日历边界，按可计数的样本排除处理，从而不必缩短窗口或填充行情。该 specialization 只适用于本 Case 的两点样本语义，不修改 sibling Case。
- **介入区间上界**。sibling Case 允许显式结束日至当前自然日。本 Case 的每个介入日都需要完整的未来窗口，因此介入日期必须是已完成的、可证明可观测的 CFFEX 开市日；当本次执行需要证明观测上界、且显式结束日晚于该上界并仍包含开市日时，按参数非法处理。历史区间在终点已全部早于执行日时不需要证明观测上界，见 [Data](DATA.md)。
- **统计能力复用**。Mean、PopulationVariance、Type 7 Quantile 由 [Statistics](../../../../market_statistics/CONTRACT.md) 拥有。Positive Ratio 尚无对应公共方法，作为本 Case 的简单计数语义由 Case 拥有；若后续多个 Case 都需要阈值频率，应由 Statistics 定义独立方法，而不是在 Case 之间复制实现。
- **执行边界**。Execution 只做业务无关的参数组合展开与汇总，不理解 Basis、Index、DTE、收益或归因。Parameter Sweep 不是独立金融 Case，也不重复定义任何金融计算。
- **不恢复 Research V1**。本 Case 不引入通用 Observation / Conversion / Association 框架、通用 Factor Engine、多因子模型、自动参数优化、回测系统或 Research Run 持久化。

## 已知 Gap 与归属

- **Positive Ratio / 阈值频率**：[Statistics](../../../../market_statistics/ARCHITECTURE.md) 尚无对应公共方法。V1 由本 Case 以计数语义实现，owner 仍是 Case；若出现第二个消费者，应由 Statistics 定义独立方法与失败语义。
- **跨持有周期共同样本统计**：现有 Statistics 方法只接受一维样本，不提供多窗口联合口径。本 Case 在样本身份层构造共同样本，再对每个窗口分别提交普通描述统计，不新增 Statistics 方法；具体接口形态由后续稳健性工作包固定。
- **HTTP / Web 契约**：本 Case 尚无传输与渲染 Authority，由实现阶段从 [HTTP catalog](../../../../ui_http/HTTP_PRODUCTS.md) 与 Web feature 入口建立，owner 分别是 `ui_http` 与 `ui_web`。
- **逐日路径**：V1 不生成、也不持久化完整逐日路径。未来若需要路径形态研究，应由新的 Case 语义决策，而不是在现有 Result 上追加隐式字段。

## Authority 导航

```text
Futures Basis Study
    └─ Basis Conditional Forward Return & Attribution（本文件）
           ├─ DATA.md          日期、日历、DataLake 权限、行情准入、覆盖与排除
           ├─ COMPUTATION.md   参数合法性、样本构造、收益与归因、基准、统计编排
           ├─ RESULT.md        结果语义、增量归因、追溯与失败
           ├─ ANALYSIS.md      参数敏感性、稳健性与共同样本比较口径
           └─ VISUALIZATION.md 单组研究与参数组合研究的展示语义
```

上游语义：[Statistics 公共数值契约](../../../../market_statistics/CONTRACT.md)、[DataLake Dataset catalog](../../../../data_lake/DATASETS.md)、[Futures Daily](../../../../data_lake/datasets/tushare_equity_index_futures/SERVICE.md)、[Index Daily](../../../../data_lake/datasets/tushare_index_daily/SERVICE.md)、[Trade Calendar](../../../../data_lake/datasets/tushare_trade_calendar/SERVICE.md)。

## 后续实现的定向验收

- 验证介入条件只使用 `t0` 信息；参数非法与合法空样本可区分；固定持有周期、正 DTE、CFFEX 交易日计数与跨午夜执行一致。
- 验证真实合约身份、同日配对、生命周期边界、终点不可观测与指数日历边界各自产生既定的计数或失败，不缩短窗口、不填充、不替换合约。
- 验证每条样本的收益恒等式与 `index_return` 区分；综合收益可由期货价格独立核验；四条序列使用同一有效集合。
- 验证 Benchmark 与条件组的行情准入、DTE、持有周期和权重一致；均值增量在 Basis 与 Index 两侧可加并对账。
- 验证空样本、统计失败、覆盖不足、上游不可用与资源上限的语义；合法极端收益不被裁剪；同日多合约与重叠窗口依赖被披露。
- 参数组合执行逐组合与本 Case 独立执行结果一致，且 Execution 不解释业务结果。
