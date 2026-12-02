# Basis Conditional Forward Return & Attribution 结果与追溯契约

本契约拥有 [Case](ARCHITECTURE.md) 的结果语义、样本信息、统计载荷、增量归因、样本追溯、输出验证与失败分类。参数与公式由 [Computation](COMPUTATION.md) 拥有，日期、覆盖与排除原因由 [Data](DATA.md) 拥有，数值方法由 [Statistics](../../../../market_statistics/CONTRACT.md) 拥有。字段名是语义标签，Python 容器与文件组织由实现决定。

## 执行结果

一次成功执行返回：

- 上下文：`product`、`execution_date`、`annualization_days = 365`、`rate_unit = decimal_ratio`、`horizon_unit = cffex_trading_day`，以及四个收益序列的 unit（见 [Computation](COMPUTATION.md)）与各自平方的方差单位。
- 解析后的 `entry_window`、`observation_upper_bound`（本次未证明观测上界时为 null）、`required_observation_window`（行情请求窗口，见 [Data](DATA.md)）与 `forward_horizon`。
- 实际适用的 `basis_condition`（`lower_pp`、`upper_pp`、`lower_ratio`、`upper_ratio`）与 `dte_bounds`（缺省方向为 null）。
- `coverage`：`calendar`、`futures`、`index` 三段窗口计数与完整标志，指数项带 `index_code`。
- 共享介入诊断，以及 `conditional`、`benchmark`、`excess`、`trace`。请求图表时另带 `distribution` 投影。

## 共享介入诊断

- `candidate_count`：介入区间内的真实普通合约日候选数。
- `entry_exclusions`：`outside_lifecycle`、`nonpositive_dte`、`invalid_futures_price`、`index_unavailable`、`invalid_index_price` 五个计数。
- `admissible_count = candidate_count − Σ entry_exclusions`。
- `dte_excluded_count`、`dte_included_count`：按请求 DTE 区间筛选的计数，后者是基准组介入样本数，等于 `benchmark.entry_qualified_count`。
- `cffex_open_date_count`：介入区间内由 Calendar 证明的 CFFEX 开市日数，作为机会覆盖率分母。

## 组结果

`conditional` 与 `benchmark` 使用同一结构。基准组不施加 Basis 条件，因此 `basis_rejected_count` 为 null。

| 字段 | 语义 |
| --- | --- |
| `entry_qualified_count` | 条件组为通过 DTE 与 Basis 条件的介入样本数；基准组等于 `dte_included_count`。 |
| `basis_rejected_count` | 仅条件组：通过 DTE 但未落入 Basis 区间的计数；不是数据排除。 |
| `forward_exclusions` | `horizon_not_observable`、`terminal_beyond_lifecycle`、`invalid_terminal_price`、`terminal_index_unavailable` 四个计数。 |
| `forward_excluded_count` | 四个远期排除之和。 |
| `sample_count` | 有效远期样本数，满足 `entry_qualified_count = forward_excluded_count + sample_count`。 |
| `distinct_entry_date_count` | 有效样本涉及的不同介入交易日数。 |
| `distinct_qualified_entry_date_count` | 条件合格介入样本涉及的不同介入交易日数，是机会覆盖率与样本覆盖率的中间计数。 |
| `entry_date_coverage` | `distinct_qualified_entry_date_count / cffex_open_date_count`；分母为零时为 null。 |
| `forward_sample_coverage` | `distinct_entry_date_count / distinct_qualified_entry_date_count`；分母为零时为 null。 |
| `entry_composition` | 介入合格样本的初始 DTE 最小值、中位数、最大值、介入日期首末值及按介入自然年升序的样本计数。 |
| `retained_composition` | 最终有效远期样本使用相同的构成字段。 |
| `status` | `ok`、`empty` 或 `statistics_failed`。 |
| `statistics` | 四个序列的统计载荷，`ok` 时非空，其余状态为 null。 |
| `statistics_failure` | `statistics_failed` 时给出失败方法与安全说明，其余状态为 null。 |

两组均提供两套构成。无样本时 DTE 和日期跨度为 null，年份计数为空。构成诊断用于披露差异，不能证明已排除混杂。

## 统计载荷

`statistics` 按 `futures_return`、`basis_contribution`、`index_contribution`、`index_return` 分别给出：

- `mean`、`median`、`variance`、`standard_deviation`、`min`、`max`、`p5`、`p25`、`p75`、`p95`、`positive_ratio`。
- 每个序列在同一组内来自完全相同的有效远期样本集合与提交顺序，因此与 `sample_count` 一致。
- `variance` 是 population variance，单位是序列 unit 的平方；`standard_deviation` 使用序列 unit。
- 收益量以 decimal ratio 返回。综合收益与两侧归因以初始期货名义本金为分母，`index_return` 以初始指数收盘价为分母，`positive_ratio` 是占本组有效样本数的比例。[展示契约](VISUALIZATION.md#描述性统计与样本信息) 定义统计对照的显示单位。

## 增量结果

两组均为 `ok` 时，`excess` 返回四个序列的均值差。否则 `excess` 为 null，`unavailable_reason` 为 `conditional_empty`、`conditional_statistics_failed`、`benchmark_empty` 或 `benchmark_statistics_failed`。两组同时不可用时优先报告条件组原因。

- `excess_mean(futures_return)` 必须等于 `excess_mean(basis_contribution) + excess_mean(index_contribution)`，容差绝对 `1e-12`；不满足时整个执行按 `calculation_failed` 失败。
- `index_return` 的增量只是描述性差异，不进入上述对账，也不得展示为归因来源。
- `excess` 只发布均值增量。中位数、分位数等标量可用于 [展示层描述性比较](VISUALIZATION.md#描述性统计与样本信息)，其差值不进入归因对账。

## 收益分布投影

- `distribution` 携带实际模式及对应箱宽或带宽（百分点与 decimal ratio），以及按 `futures_return`、`basis_contribution`、`index_contribution` 键控的三份图表。各图按 [Computation](COMPUTATION.md#可选收益分布投影) 返回两组共用的 `histogram_edges` 或 `kde_grid`。KDE 发布 `density_unit = inverse_decimal_ratio` 和各维 `kde_resolution_limited`。
- 各图按 `conditional`、`benchmark` 发布组状态。`ok` 的 Histogram 对每对相邻边界发布一个箱的 `count` 和 `frequency`，含实际零频箱。逐箱计数之和等于本组有效样本数。KDE 发布与网格逐点对应的有限非负密度。`empty` 表示本组有效样本数为零。`chart_failed` 表示非空组的域构造、方法调用或图表载荷验证失败，附失败类别与安全说明。两种不可用状态均返回 null 组载荷。全空或共享域构造失败时共享域为 null，KDE 分辨率提示为 false。
- 共享域失败时，本维各非空组标为 `chart_failed`，空组仍为 `empty`。域构造成功后，单组失败只影响该组。图表状态与描述统计状态独立，两者均从相同有效样本读取。图表失败保留其他图表、组统计、excess 和 trace。
- Histogram 每维至少一组成功时返回 `bin_index_by_trace`，按同响应 trace 的顺序一一对齐。有效行带从零开始的箱索引，被排除行对应 null。按组成员和索引复核各成功组的逐箱计数。没有成功组时该数组为 null。KDE 网格点无样本身份。

## 样本追溯

`trace` 是本次执行中基准组介入样本的去重集合，每行一个 `(contract_code, entry_trade_date)`，按 `(entry_trade_date, contract_code)` 升序。条件组是其中 `conditional_member = true` 的子集。

每行保留：

- 身份与上下文：`contract_code`、`underlying_index_code`、`entry_trade_date`、`terminal_trade_date`（终点未建立时为 null）、`delist_date`、`entry_dte`。
- 介入观察：`futures_close`、`index_close`、`basis`、`basis_rate`、`annualized_basis_rate`。
- 条件成员：`conditional_member`。
- 远期状态：`forward_status` 为 `retained` 或四个排除原因之一。
- 有效样本载荷（四个收益字段归入 `returns`，排除行的 `returns` 为 null）：`terminal_futures_close`、`terminal_index_close`、`terminal_basis`、`futures_return`、`basis_contribution`、`index_contribution`、`index_return`；被排除样本除已建立的 `terminal_trade_date` 外均为 null。

追溯由本次响应完整交付，前端在响应内分页。样本数与引用关系必须满足：基准组 `sample_count` 等于 `forward_status = retained` 的行数；条件组 `sample_count` 等于 `forward_status = retained` 且 `conditional_member = true` 的行数；条件组 retained 样本必须是基准组 retained 样本的子集。`trace` 最多 50,000 行；超过时按 [Computation](COMPUTATION.md) 的资源上限失败，不截断交付。

## 输出验证

实现必须在返回前验证：

- 共享身份唯一且有序；`candidate_count`、`entry_exclusions`、`admissible_count`、`dte_excluded_count`、`dte_included_count` 满足 [Data](DATA.md) 的计数关系，并满足 `admissible_count = dte_excluded_count + dte_included_count`、`dte_included_count − basis_rejected_count = conditional.entry_qualified_count`。
- `trace` 行数等于 `dte_included_count`，`conditional_member = true` 的行数等于条件组 `entry_qualified_count`；各组的 `forward_exclusions` 与对应成员行的远期状态计数一致。
- 每组满足 `entry_qualified_count = forward_excluded_count + sample_count`，且 `distinct_entry_date_count`、`entry_date_coverage`、`forward_sample_coverage` 与追溯一致。
- 四条序列的统计来自同一有效样本集合；按追溯重算的 mean、min、max、median、分位数与正收益比例在 binary64 舍入内与返回一致。
- 每组均值满足 `mean(futures_return) = mean(basis_contribution) + mean(index_contribution)`；`excess` 对账成立。所有返回数值有限，单位标识原样回传。
- 空样本、`statistics_failed` 与非有限值不得以零、空字符串或伪造统计替代。

## 空样本与统计失败

- **empty** 的有效样本数为零，统计载荷为 null。保留所有计数和已构造的 trace，包括被排除的介入样本。条件组为空时，Benchmark 仍独立提供结果。
- **statistics_failed**：`sample_count > 0`，该组统计载荷为 null，保留 `statistics_failure` 与完整追溯及排除诊断；另一组可以继续交付，`excess` 为 null。
- 空样本与统计失败都不使整个执行失败。

## 失败语义

| 类别 | 含义 |
| --- | --- |
| `invalid_request` | 参数类型、枚举、布尔值、有限性、区间方向、日期可观测性或持有周期越界；含字段名与已知候选信息，不访问行情。 |
| `resource_limit_exceeded` | 合格 Benchmark 介入样本超过 50,000 条，执行失败且不截断结果。 |
| `coverage_insufficient` | Calendar、Futures 或 Index 覆盖无法证明；带阶段 `calendar`、`futures` 或 `index`，返回可取得窗口与计数。 |
| `upstream_unavailable` | DataLake 公共操作失败、view 或身份冲突、缺失本应存在的普通日线、损坏或不兼容缓存等无法形成合法观察的情形。 |
| `calculation_failed` | 样本恒等式、统计载荷、增量对账或结果验证不成立；保留安全说明，不返回部分成功结果。 |

统计方法失败只影响对应组的 `statistics_failed`，不升级为执行级失败。上游异常细节、凭证、文件路径与内部存储身份留在公共响应之外；诊断字段保留既有行情覆盖、默认日期解析所用 Calendar 范围与覆盖，以及四个排除原因的计数。
