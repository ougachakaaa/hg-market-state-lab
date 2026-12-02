# Basis Conditional Forward Return & Attribution 计算契约

本契约拥有 [Case](ARCHITECTURE.md) 的 Execution 请求参数、合法性、样本构造、收益与 Attribution 公式、Benchmark、统计编排与资源上限。日期、日历、DataLake 权限与样本排除由 [Data](DATA.md) 拥有；数值方法、结果与失败由 [Statistics](../../../../market_statistics/CONTRACT.md) 拥有；返回结构由 [Result](RESULT.md) 拥有。

## Execute 请求

一次 Execute 只接受一组完整研究参数，返回该组的完整业务结果。

| 字段 | 语义 |
| --- | --- |
| `product` | 品种单选，`IF`、`IH`、`IC`、`IM` 之一，默认 `IM`。一次执行只研究一个品种。 |
| `start_date`、`end_date` | 可空介入日期范围，含两端。缺省、上界与合法性见 [Data](DATA.md)。 |
| `min_dte`、`max_dte` | 可空非负整数，含两端，作用于**介入日**的初始 DTE。缺省表示该方向不限；双界齐全时最小值不得大于最大值；底层观察始终要求 `DTE > 0`。 |
| `basis_lower_pp`、`basis_upper_pp` | 必填，signed 年化基差百分数，含两端。负值表示贴水；例如 `-20` 与 `-15` 表示年化贴水 15% 至 20%。 |
| `forward_horizon` | 必填正整数，以 CFFEX 交易日为单位，范围 `1..250`。 |

第一版固定 Close-to-Close，因此没有 `price_type` 或 OHLS 价格维度；也没有 `combinations` 字段，参数组合由 [Execution](../../../execution/ARCHITECTURE.md) 展开后逐组调用本 Case。`forward_horizon` 上限 250 约为一年的 CFFEX 交易日，是研究跨度与资源约束；实际可满足的持有周期通常更早受合约生命周期限制，不因上限存在而放宽生命周期规则。

## 请求合法性

- 类型、枚举、布尔值、有限性、日期顺序、DTE 上下界关系与百分数可转换性在首次 DataLake 调用前校验；布尔值不作数值处理，`NaN` 与正负无穷拒绝。
- `basis_lower_pp` 与 `basis_upper_pp` 必须是有限数字且 `lower ≤ upper`；相等合法但只会命中恰好相等的年化基差。按 binary64 计算 `lower_ratio = basis_lower_pp / 100`、`upper_ratio = basis_upper_pp / 100`，并以这两个精确 binary64 边界比较，不按展示精度取整。
- 需要 Calendar 才能判定的日期条件（观测上界、介入日可观测性）在日期解析后校验；不通过时仍返回 `invalid_request` 并标明字段，不访问行情。
- 参数非法只返回 `invalid_request`，不产生部分结果。

## 介入观察构造

对每条介入候选（真实普通合约日行）按下列顺序使用介入日唯一可用的信息；这些量同时用于准入、DTE 作用域与介入条件：

```text
dte0   = (delist_date − entry_trade_date).days
basis0 = F0 − S0
basis_rate0 = basis0 / S0
annualized_basis_rate0 = basis_rate0 × 365 / dte0
```

`F0` 是介入日期货 close，`S0` 是同日指数 close，`dte0` 使用自然日并沿用 sibling Case 的正 DTE 与 365 年化口径。运算顺序固定为「先乘 365，再除以 DTE」，不引入复利、保证金、杠杆、年化天数参数或补偿求和。

介入条件为闭区间判定：

```text
lower_ratio ≤ annualized_basis_rate0 ≤ upper_ratio
```

相邻或重叠的 Basis 区间共享端点样本，Case 不去重、不把边界样本分配给唯一区间，也不把相邻区间当作互斥分箱。区间端点属于参数语义，不属于统计或展示口径。Case 不提供自动分箱：候选区间由 ResearchPlan 或用户显式给出，不提供等宽、等频或分位数自动切分；区间顺序由请求声明，Case 不重排。

## 样本筛选与远期样本

1. **候选准入**：按 [Data](DATA.md) 的五项原因排除，得到有效观察。合法价格产生非有限派生值时执行失败。
2. **DTE 作用域**：`min_dte ≤ dte0 ≤ max_dte`（缺省方向不限）。不入围的样本计数为 `dte_excluded_count`，不是数据排除；通过的样本构成基准组介入集合。
3. **Basis 条件**：在基准组介入集合上判定闭区间条件。不满足的样本计数为 `basis_rejected_count`，不是数据排除；满足者构成条件组介入集合，是基准组介入集合的子集。
4. **终点与收益**：对基准组介入集合中的每条样本按 [Data](DATA.md) 确定 `terminal_trade_date` 并执行终点准入；通过者为有效远期样本，身份为 `(contract_code, entry_trade_date, forward_horizon)`。收益只对有效远期样本计算：

```text
terminal futures close = F1，terminal index close = S1
basis1 = F1 − S1
futures_return     = (F1 − F0) / F0
basis_contribution = (basis1 − basis0) / F0
index_contribution = (S1 − S0) / F0
index_return       = (S1 − S0) / S0
```

5. **组归属**：条件组是有效远期样本中同时属于条件组介入集合的样本；基准组是全部有效远期样本。两组使用同一批终点观察与收益值，不重复计算、不改变样本集合。

`futures_return` 必须由 `F0`、`F1` 独立计算，不得用两个归因分量相加替代；两个归因分量同样由价格独立计算。四个量按展示的运算顺序在 binary64 下求值，不做 fused 运算、不四舍五入到展示精度。

## 恒等与数值验证

- 每条有效远期样本必须满足 `futures_return = basis_contribution + index_contribution`，由 Case 在样本层验证，容差为绝对 `1e-12`（decimal ratio）。超出容差属于结果验证失败，返回 `calculation_failed`，不调整样本、不裁剪、不改用其他口径。
- `basis0`、`basis1`、两个归因分量与 `index_return` 必须可由同次执行的 `F0`、`S0`、`F1`、`S1` 重算。
- 参与计算的输入价格必须是有限正数。合法价格产生非有限的基差、收益或归因值时返回 `calculation_failed`。
- `index_return` 只作指数自身涨跌幅描述，分母是 `S0`；它不进入归因恒等式，不与 `index_contribution` 求和，也不得代替 `index_contribution` 参与 Attribution 统计。
- 年化 Basis 只在介入条件中使用。`annualized_basis_rate0` 的变化量不是基差收益，Case 不计算也不展示「年化基差变化」作为任何收益分量。

## Benchmark

Benchmark 是同一品种、同一历史介入日期范围、同一 DTE 筛选范围、同一持有周期、同一行情准入、同一收益口径与同一统计权重下的无条件介入收益基准，唯一差异是不施加目标年化 Basis 区间。

- 基准样本集合是全部通过候选准入与 DTE 筛选的有效观察，再经同一终点准入。条件组是其子集：介入条件不改变终点可用性，因此每个条件组有效样本必然出现在基准组的同一 `(contract_code, entry_trade_date)` 上。
- 基准分别提供综合收益、Basis Contribution 与 Index Contribution，以及 `index_return` 这一非归因描述量。
- 条件收益优势定义为 `excess_mean = conditional_mean − benchmark_mean`，对四个序列分别给出；只有前三个序列参与均值增量归因对账。
- Benchmark 是描述性研究对照，不是可执行策略净值，不是因果效应，也不自动消除 DTE、历史时期或合约构成差异。相关构成诊断按 [Result](RESULT.md) 披露，Case 不宣称已经排除混杂因素。

## 统计编排

对条件组与基准组的同一批序列分别编排统计。统计总体是有效远期样本，每个样本等权，不裁剪头尾、不删除合法极端值、不按介入日期二次加权。

| 序列 | Statistics unit |
| --- | --- |
| `futures_return`、`basis_contribution`、`index_contribution` | `decimal_ratio_initial_futures_notional` |
| `index_return` | `decimal_ratio_initial_index_close` |

- Mean 使用 [Mean](../../../../market_statistics/MEAN.md)；Population Variance 与 Standard Deviation 使用 [Population Variance](../../../../market_statistics/POPULATION_VARIANCE.md)，`variance` 单位为对应 unit 的平方；Median 与 P5 / P25 / P75 / P95 使用一次 [Type 7 Quantile](../../../../market_statistics/QUANTILE.md)，点集为 `[0, 0.05, 0.25, 0.5, 0.75, 0.95, 1]`，其中 `p=0` 与 `p=1` 给出 min / max，`p=0.5` 即 Median。
- 同一序列的三个 Statistics 方法使用同一样本引用，提交顺序为 `(entry_trade_date, contract_code)` 升序，使 binary64 归约顺序确定；四个序列在同一组内使用完全相同的样本集合与顺序。
- **Positive Ratio** 是 Case 的业务语义计数：`count(value > 0) / n`，以 binary64 除法计算，单位为 `proportion`；等于零或为负都计入非正，空样本时为 null。它不属于 Statistics 公共契约，本 Case 也不新增 Statistics 方法；若后续多个 Case 需要阈值频率，应由 Statistics 定义独立方法，并由其 Authority 拥有样本与失败语义。
- 空样本不调用 Statistics，不返回零值统计。
- V1 只提供有效合约日样本等权，不提供按介入日期等权、合约选择策略或独立交易机会识别；这些不是本版本的强制能力，也不得由调用方在展示层重新加权。
- 统计失败按组隔离：条件组或基准组内任一必需方法失败时，该组的统计载荷整体为空并标记 `statistics_failed`，保留失败方法与安全说明，另一组与其他诊断继续交付；组统计失败不使整个执行失败。

## 增量归因对账

- 对每个序列给出 `excess_mean = conditional_mean − benchmark_mean`。
- 三序列必须满足

```text
excess_mean(futures_return) = excess_mean(basis_contribution) + excess_mean(index_contribution)
```

  容差为绝对 `1e-12`。该恒等式来自样本层恒等与等权均值，不来自对统计结果的再拼接。
- 只定义均值增量。Median、分位数与 Positive Ratio 的组间差异不是可加增量，不构成 Attribution 对账，也不得被展示为归因结论。
- 归因均值和增量以初始期货名义本金为分母，以 decimal ratio 计算。[展示契约](VISUALIZATION.md#attribution-展示) 定义各列的显示单位。

## 共享计算与确定性

一次执行可以也只应准备一次行情与有效观察，把候选、准入、DTE 作用域、Basis 判定、终点观察和收益计算共享给条件组与基准组，避免机械重复计算。物理执行优化不得改变样本集合、参数语义、样本顺序或最终统计结果；条件组统计必须与「同样参数下独立执行」的结果一致。Case 不在请求之间缓存结果，不持久化 Research Run，也不复用上一次执行的中间状态。

## 可选收益分布投影

Python Execute 可附带一份独立的图表配置，省略时交付完整研究结果，跳过图表计算。图表配置不参与研究参数校验后的样本筛选，也不属于可遍历维度。在线单组研究由 [HTTP](../../../../ui_http/products/conditional_forward_return/http-contract.md) 默认请求 Histogram。Metadata 发布支持的模式、默认值和图表预算。

- `chart_mode` 取 `histogram` 或 `kde`。仅接受当前模式对应的 `bin_width_pp` 或 `bandwidth_pp`，各自默认 1 个百分点。三维共用该设置，分别构造自己的统计范围。两项参数都要求严格数值类型、有限且除以 100 后仍有限且大于零。非法配置在访问 DataLake 前按 `invalid_request` 处理。
- 分别读取有效远期样本的 `futures_return`、`basis_contribution`、`index_contribution`。每维以基准组的有效样本极值定域，条件组是其子集。每组向公共 Statistics API 提交自己的完整等权样本，沿用描述统计的样本顺序。图表坐标单位为 `decimal_ratio`，三个维度的分母均为初始期货名义本金。综合收益分布直接用该维逐样本值计算。
- **Histogram** 复用 [Annualized Basis Distribution](../annualized_basis_distribution/COMPUTATION.md) 的零对齐规则。以精确比值将最小值向下、最大值向上取到箱宽整数倍，至少构造一箱。分配前检查每维最多 1,000 箱、三维最多 3,000 个共享箱。边界转换为 binary64 后必须有限、严格递增并覆盖全部样本。通过 [IntervalCount](../../../../market_statistics/INTERVAL_COUNT.md) 计算各组计数和以各组有效样本数为分母的频率，验证箱外计数为零。箱归属左闭右开，最后一箱包含右端点。
- **KDE** 使用 [Gaussian KDE](../../../../market_statistics/GAUSSIAN_KDE.md) 的固定绝对带宽。以各维有效极值向两端各扩展四倍带宽，生成含首末点的等距网格。设两组有效样本数为 `N_b` 与 `N_c`，同一个条件样本在两组计算中各计一次。只在 `N_b > 0` 时构造网格，三个维度采用相同点数 `min(513, floor(51_300_000 / (3 × (N_b + N_c))))`。由此沿用第一个 Study 的核贡献总预算，满额时每维 171 点。空组跳过估计。精确构造后校验 binary64 网格有限、严格递增且覆盖样本。名义步长超过半个带宽时仍交付密度，并标记分辨率受限。保持公共方法的原始密度单位及归一化。

在 Futures Basis Study 内复用边界、网格和精确箱归属的纯数值逻辑。各 Case 传入自己的容量约束与网格点数，负责映射失败并组装业务载荷。Annualized Basis Distribution 保持现有行为与 513 点网格。Statistics 的公开方法及职责保持现有契约。图表任一维度超过箱数预算、共享域不可表示或组计算失败，按 [Result](RESULT.md#收益分布投影) 交付局部状态，继续交付已完成的研究结果。

## 资源上限

- `forward_horizon` 必须在 1..250 内，越界为 `invalid_request`。
- 同次执行最多构造 50,000 条基准组介入样本（即需要终点判定的样本）。超过时在数值计算前返回 `resource_limit_exceeded`，提示缩小介入区间、调整 DTE 或减少合约范围；不返回截断结果。
- 本 Case 单组执行不设组合数量上限；Parameter Sweep 的组合数量上限由 [Execution](../../../execution/ARCHITECTURE.md) 拥有。

## Metadata 与可遍历维度

`get_metadata()` 只读，发布品种与上市日、默认参数、合法约束、可遍历维度、资源上限，以及 [Data](DATA.md) 拥有的 `beijing_current_date`、`observation_upper_bound` 与 `calendar_status`。它不读取 Futures / Index 行情，不写缓存，不执行研究。

V1 声明两个可遍历维度：

| 维度 | 取值 | 说明 |
| --- | --- | --- |
| `basis_range` | `(basis_lower_pp, basis_upper_pp)` 成对取值 | 一个区间是一个完整维度值，Execution 不拆分上下界。 |
| `forward_horizon` | 正整数 | 固定持有周期。 |

品种、介入日期范围、初始 DTE 区间在 V1 作为 ResearchPlan 的固定条件，不做同时遍历；DTE 切片与更多维度属于后续 Case 语义变更，不预先建立通用维度 DSL。
