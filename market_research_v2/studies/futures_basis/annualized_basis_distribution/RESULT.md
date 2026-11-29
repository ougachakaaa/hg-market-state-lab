# Annualized Basis Distribution 结果与追溯契约

本专题拥有 [Case](ARCHITECTURE.md) 的结果、样本追溯和失败语义。筛选和计算由 [Computation](COMPUTATION.md) 拥有，[Data](DATA.md) 定义来源与覆盖。

## 执行结果

- 全局返回品种、价格类型、执行日 `execution_date`、`annualization_days=365`、`rate_unit=decimal_ratio`、`variance_unit=decimal_ratio_squared`、图表模式、实际适用参数、裁剪百分数、覆盖、共享 `observations` 和有序组合结果。Histogram 返回 `bin_width_pp`、`bin_width_ratio`、`histogram_edges`。KDE 返回 `bandwidth_pp`、`bandwidth_ratio`、`kde_grid`、`density_unit=inverse_decimal_ratio` 和 `kde_resolution_limited`。只返回所选模式的全局字段，全空 KDE 的分辨率提示为 false。
- 每组返回 ID、名称、提交的四个筛选界、非空的 `effective_window` 日期边界和 `observed_dte_range`，后者无观测时为 null。返回 `original_sample_count`、`lower_excluded_count`、`upper_excluded_count`、`sample_count`（有效样本数）、`lower_excluded_pct`、`upper_excluded_pct`（各自以裁剪前数量为分母的实际百分数），以及有效率最小/最大值组成的 `effective_rate_range`。无有效样本时值域为 null。裁剪前无样本时两个实际比例为 null。
- `status=ok` 时返回 `descriptive` 和所选图表的组载荷。描述统计含 `mean`、`variance`、`standard_deviation`、`min`、`max` 和 `p5`、`p10`、`p25`、`p50`、`p75`、`p90`、`p95`。Histogram 的 `histogram` 按边界顺序给出逐箱 `count` 和 `frequency`。KDE 的 `kde_density` 与公共网格一一对应。另一模式的组载荷为 null。
- `empty` 组有效数为零，`statistics_failed` 组保留非零有效数。两者的描述统计和图表载荷均为 null。统计失败附 `failure.method` 和安全 `failure.detail`，其余状态的 `failure` 为 null。统计失败组保留裁剪诊断及追溯，其余组合继续交付。

## 同次执行追溯

共享 `observations` 是本次 Date/DTE 筛选后被任意组合引用的去重并集，按 `(contract_code, trade_date)` 升序排列。每条保留合约代码、标的指数代码、交易日、最后交易日（同计算用的 `delist_date`）、DTE、期货价格、指数参考价格、基差、基差率与年化基差率。品种、价格类型由本次结果上下文携带。价格及计算值来自同一次观察构造。

每组 `sample_references` 按共享索引升序，使用从零开始的 `observation_index`，以及 `selection` 值 `retained`、`lower_excluded` 或 `upper_excluded`。成功 Histogram 中的 retained 项返回从零开始的 `bin_index`，其他项该字段为 null。箱归属依据原始边界和统计闭合规则。KDE 网格点没有样本身份。追溯由本次响应完整交付，前端在该响应内分页。

最多返回 50,000 条共享观测与 100,000 条组合引用，后者计入保留和排除样本。同一观测被多组引用时分别计入引用上限。选择阶段超过任一上限即拒绝该次请求，返回 `resource_limit_exceeded`，提示缩小窗口或减少重叠组合。

## 输出验证与失败

- 检查共享身份唯一、每组引用有效且唯一、保留和排除集合互斥且覆盖 Date/DTE 筛选集合。验证 `original_sample_count = lower_excluded_count + upper_excluded_count + sample_count`，描述统计来自同一有效集合。
- 成功 Histogram 的 IntervalCount 箱外 underflow 与 overflow 计数均为零，逐箱归属重算计数与返回计数一致，合计等于 `sample_count`，频率使用同一分母。成功 KDE 的网格和密度长度一致，值有限、密度非负，保持 Statistics 返回的归一化。
- 请求、宽度、资源上限、共享数值或结果验证、覆盖和上游操作失败分别使用 `invalid_request`、`invalid_bin_width`、`resource_limit_exceeded`、`calculation_failed`、`coverage_insufficient` 和 `upstream_unavailable`。Case 级失败只返回安全错误。统计或组载荷验证失败沿用 `statistics_failed`，共享追溯不变量失效使整个结果失败。
- 字段错误提供参数名及已知组合 ID。覆盖和上游失败标明适用阶段 `calendar`、`futures` 或 `index`，返回可取得的窗口和计数。诊断字段保留既有行情覆盖和排除原因，补充默认日期解析所用 Calendar 范围与覆盖（有合法导出时）。上游异常细节、凭证、文件路径和内部存储身份留在公共响应之外。
