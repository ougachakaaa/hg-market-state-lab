# Annualized Basis Distribution 计算契约

本专题拥有 [Case](ARCHITECTURE.md) 的参数校验、筛选与统计编排。日期、准入和覆盖由 [Data](DATA.md) 拥有，数值方法由 [Statistics](../../../../market_statistics/CONTRACT.md) 拥有。

## Execute 请求

| 字段 | 语义 |
| --- | --- |
| `product`、`price_type` | 品种和价格口径各单选，默认 `IM`、`close`，所有组合共用。 |
| `chart_mode` | `histogram` 或 `kde`，默认 `histogram`。 |
| `bin_width_pp`、`bandwidth_pp` | 只接受所选模式的参数，供该模式使用时缺省为 1 个百分点。提供值时必须为数字，除以 100 后仍为有限正数。直方图宽度另受箱数和可表示性约束。 |
| `lower_tail_exclusion_pct`、`upper_tail_exclusion_pct` | 默认各为 0，均为有限非负百分数，合计严格小于 100。 |
| `combinations` | 1 至 32 项并保留请求顺序。每组 `id`、`name` 为非空字符串。ID 在请求内唯一，允许重名。 |
| `start_date`、`end_date` | 可空，含两端。缺省、合法值和解析顺序见 [Data](DATA.md)。 |
| `min_dte`、`max_dte` | 可空非负整数，含两端。缺省表示该方向不限。双界齐全时最小值不得大于最大值。Web 新组填 Min DTE 4。底层观测始终要求 DTE 为正。 |

类型、枚举、ID、静态约束、可立即判定的日期与上下界关系在首次 DataLake 调用前校验。布尔值不作数值处理。动态默认日期解析后重新校验窗口。静态 Metadata 发布同一组 Case 默认值和合法性约束，包括箱数与追溯容量，后者见 [Result](RESULT.md)。

## 样本选择与裁剪

1. 准备本次执行的有效观察。每组独立取日期窗口与 DTE 界的交集。组合可重叠并共享原始观测。
2. 每组按年化率升序、再按 `(contract_code, trade_date)` 升序确定裁剪位置。令 `N` 为 Date/DTE 筛选后的数量。左右各排除 `floor(N × 百分数 / 100)` 条，计算使用所接受数值的十进制值，binary64 输入取其最短往返十进制表示。同一口径用于校验合计。左侧取排序前缀，右侧取后缀。相同年化率按身份区分，仍保留其余重复值。非空组合至少保留一个样本。
3. 使用保留样本计算描述统计和所选图表。沿用原始观察顺序把保留值提交给 Statistics，排序服务于裁剪和追溯。合法极端值保留其原始数值。裁剪属于用户选择，DataLake 数据质量排除在准入阶段单独处理。

每组可观测 DTE 范围使用已准入、位于实际日期窗口、尚未执行 DTE 筛选的观察。它依赖本次行情覆盖，仅作提示，超出范围的 DTE 输入仍按正常筛选执行。空范围为 null。

## 统计编排

向 Statistics 提交一维有限 binary64 年化率，单位 `decimal_ratio`。描述统计复用 Mean、PopulationVariance 和 Type 7 Quantile。一次 Quantile 包含 0 与 1 端点以及 P5/P10/P25/P50/P75/P90/P95。P50 即中位数。方差单位是比率平方，标准差与年化率同单位。切换模式、调整箱宽或带宽时，相同有效样本使用同一描述统计口径。

- **Histogram**。用比率宽度和全组有效样本的极值构造公共边界，以零为原点。用输入 binary64 精确比值下取整及上取整得到索引，再把整数倍边界舍入至 binary64。上下索引相等时右边界增加一箱。分配前检查最多 1,000 箱。校验宽度和边界有限、宽度为正、边界严格递增且覆盖样本，失败返回 `invalid_bin_width`。调用 [IntervalCount](../../../../market_statistics/INTERVAL_COUNT.md) 获得左闭右开、末箱右闭的计数。各箱频率为计数除以本组有效样本总数。
- **KDE**。调用 [Gaussian KDE](../../../../market_statistics/GAUSSIAN_KDE.md)。Case 从所有组合有效样本的最小值和最大值分别向外扩展四倍绝对带宽，包含首末端点生成 513 个等距采样点。将网格舍入至 binary64 后验证其有限、严格递增并覆盖样本。共享网格不可表示时返回 `calculation_failed`。名义步长大于半个带宽时返回 `kde_resolution_limited` 提示，仍交付计算值。每次最多计算 513 × 100,000 次核贡献，按 [追溯容量](RESULT.md) 在数值计算前限制样本引用总量。

仅计算所选图表。全空时所选公共域为空，空组不调用 Statistics。失败组的有效样本仍参与公共域的计算。坐标轴零线、刻度和展示范围见 [Visualization](VISUALIZATION.md)。
