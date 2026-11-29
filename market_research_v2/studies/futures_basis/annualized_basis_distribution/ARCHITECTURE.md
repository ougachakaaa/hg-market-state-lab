# Annualized Basis Distribution

本 Case 属于 [Futures Basis Study](../README.md)，继承 [Market Research V2](../../../ARCHITECTURE.md)。已实现同步 Python 执行、HTTP 与 Online Workspace 交付。

## 研究问题与金融口径

对一个股指期货品种，比较不同历史采样窗口和剩余到期天数（DTE）下的年化基差分布。统计总体为所选品种的真实普通月合约日线。每个有效 `(contract_code, trade_date)` 样本等权。不同观测即使数值相同也分别计入。合约身份用于对齐、去重校验和追溯。连续或主力序列、Slot 和交割合约分组均不参与研究。

| Price Type | 期货日线价格 | 同日标的指数日线价格 |
| --- | --- | --- |
| `open` | open | open |
| `high` | high | high |
| `low` | low | low |
| `close` | close | close |
| `settle` | settle | close |

High/low 是两条日线同类价格的基差代理值，不代表日内真实基差极值。Settle 使用期货日结算价。交割结算价和其他价格字段均不可作为替代。

```text
Basis = Futures Price − Index Reference Price
Basis Rate = Basis / Index Reference Price
DTE = (delist_date − trade_date).days
Annualized Basis Rate = Basis Rate × 365 / DTE
```

负值为贴水，正值为升水。DTE 使用剩余自然日，只接纳正值。365 为固定自然日基准，使用简单线性年化，无复利、保证金或杠杆。结果描述基差，不能当作已实现的投资收益率。

## 公共应用请求与执行

通过 `market_research_v2.studies.futures_basis.annualized_basis_distribution` 暴露同步、transport-neutral 的 `execute(request: AnnualizedBasisDistributionRequest) -> AnnualizedBasisDistributionResult`。Case 从 [Data contract](DATA.md) 获取公共市场事实并准备本地观察值。一次执行内共享数据准备和衍生计算，Case 可独立调用。筛选组合是同一次执行的输入。

| 请求字段 | 语义 |
| --- | --- |
| `product` | `IF`、`IH`、`IC`、`IM`，默认 `IM` |
| `price_type` | 上表之一，默认 `close`，所有组合共用 |
| `bin_width_pp` | 有限正数，单位为百分点，默认 1 |
| `combinations` | 至少一项，保留顺序，无固定业务数量上限 |
| `id`、`name` | 每组必填非空字符串，ID 在请求内唯一，名称可重复。编辑与重排保留 ID |
| `start_date`、`end_date` | 可空日期，两端包含。缺省从品种上市日至上海时间昨日，见 [Data contract](DATA.md) |
| `min_dte`、`max_dte` | 可空非负整数，两端包含。页面新建组合填 Min DTE 4，空界表示该方向不限。正 DTE 的准入始终适用 |

Case 在 DataLake 调用前验证类型、ID、必填字段、上下界顺序、未来日期及宽度。布尔值不作数值处理。两个显式日期界倒置为非法；合法区间与可研究日期无交集时产生空组。筛选取日期与 DTE 交集。组合可重叠，分别保留完整样本并独立计算。Case 只需在观察值中保留交易日、DTE 和年化率，以及数据验证或追溯所需信息。

## 数值与分箱

将各非空组合的有限 binary64 年化率传给 [Statistics](../../../../market_statistics/CONTRACT.md) 的一维 `NumericSample`，单位 `decimal_ratio`。描述统计来自原始样本，包含 Count、Mean、Population Variance、Standard Deviation、Min、Max 和 P5/P10/P25/P50/P75/P90/P95。复用 Mean、PopulationVariance 和 Type 7 Quantile。一次 Quantile 请求包含 0 与 1 端点作为 Min/Max，P50 即 Median。方差为比率平方，标准差与年化率同单位。合法极端值保留原样。

Case 把 `bin_width_pp` 除以 100 得到比率宽度。以零为原点，对所有组合有效样本的全局最小值和最大值计算下取整及上取整的边界索引。用输入 binary64 精确比值计算索引，再把各整数倍边界舍入到 binary64，避免累计步进漂移。上下索引相等时，右边界增加一个箱宽。全空时边界为空。分配边界数组前限制最多 1,000 箱；校验转换后的宽度与边界有限、宽度为正、边界严格递增且首尾确实覆盖样本。宽度不可表示或需超限时报告 `invalid_bin_width`，请求可以显式调整宽度。

用 [IntervalCount](../../../../market_statistics/INTERVAL_COUNT.md) 对每个非空组合在统一边界上计数。左闭右开，末箱右闭。验证箱计数总和等于样本数且两个尾部计数均为零。各箱相对频率为箱计数除以该组总样本数。输送到 HTTP 的统计量和边界保留比率值。图表的轴含义和显示规则见 [Visualization Authority](VISUALIZATION.md)。

## 结果与失败

- 全局结果返回 `product`、`price_type`、`annualization_days=365`、`rate_unit=decimal_ratio`、`variance_unit=decimal_ratio_squared`、`bin_width_pp`、`bin_width_ratio`、`histogram_edges`、`coverage` 和 `combinations`。覆盖与质量字段见 [Data contract](DATA.md)。
- 每组返回 `id`、`name`、提交的四个筛选界、`effective_window`（实际日期窗口，可空）、`sample_count`、`status`、`descriptive`、`histogram`、`failure`。成功时 `status=ok`，`descriptive` 包含 `mean`、`variance`、`standard_deviation`、`min`、`max` 及 `p5`、`p10`、`p25`、`p50`、`p75`、`p90`、`p95`。直方图按公共边界顺序逐箱携带 `count`、`frequency`。
- `empty` 组的样本数为 0，`descriptive` 和 `histogram` 为 null，无失败。空序列不送入 Statistics。数值失败组为 `statistics_failed`，保留有效样本数，统计和直方图均为 null，`failure` 包含失败的 `method` 和安全的 `detail`。其余组合继续交付，已选中的有效样本仍参与全局边界计算。成功或空组的 `failure` 为 null。
- Case 级失败分类为 `invalid_request`、`invalid_bin_width`、`coverage_insufficient` 和 `upstream_unavailable`。覆盖或操作失败不交付部分统计。诊断不暴露凭证、文件路径、原始上游异常或内部存储身份。

[HTTP 契约](../../../../ui_http/products/annualized_basis_distribution/http-contract.md)拥有传输投影，[Web feature](../../../../ui_web/src/features/annualized_basis_distribution/ARCHITECTURE.md) 拥有渲染和交互。当前运行时交付同品种、同价格口径的直方图与描述统计，KDE 纳入本 Case 的 Enhancement。历史分位查询、收敛、预测、交易策略、回测与持久化留给独立需求。

## Implementation 验收

1. 数值验收覆盖分位端点、总体方差与标准差、重复值、单值、常量、负值与零、区间端点、合法极值、数值失败、尾部守恒及宽度保护。
2. Case 验收覆盖五种价格、唯一身份、生命周期、DTE 与日期端点、默认值、组合重叠和数据复用。验证宽度改变不改变描述统计，覆盖不足与合法空组有不同结果，单组数值失败不会丢失其他组。
3. HTTP 验收覆盖 AccessGate、请求校验、成功与错误投影和 OpenAPI/TypeScript 一致性。核对 V2 的依赖仅走已发布的公开边界。
4. 在本地浏览器用真实 DataLake 行情从正式导航执行。增删改组合、切换口径与宽度，核对实际结果变化和公共分箱。切换可见性只改变显示并且不发请求。验收同时覆盖补齐、合法空组和失败反馈。
5. Enhancement WP2 同时验收两种分布图的共轴、真实零点、默认范围和刻度布局，并核对展示操作前后的统计结果完全一致。具体场景见 [Web Feature WP2 验收](../../../../ui_web/src/features/annualized_basis_distribution/ARCHITECTURE.md#enhancement-wp2-axis-acceptance)。
