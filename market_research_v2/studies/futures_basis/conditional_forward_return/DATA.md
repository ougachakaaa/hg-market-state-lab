# Basis Conditional Forward Return & Attribution 数据契约

本契约拥有 [Case](ARCHITECTURE.md) 的日期解析、观测上界、CFFEX 交易日计数、DataLake 消费权限、同日配对、行情准入、覆盖与排除分类。市场事实与完整性由 [DataLake](../../../../data_lake/DATASETS.md) 及其 Dataset 公共契约拥有；基差、DTE 与年化公式见 [Computation](COMPUTATION.md)。

## 研究区间与观测上界

- 执行日 `execution_date` 是执行开始时的 `Asia/Shanghai` 自然日。一次执行只采集一次自然日；跨上海午夜时本次执行仍使用其起始日期。Metadata 查询与 Execute 各自采集。
- `start_date`、`end_date` 是介入日期范围，含两端。开始日缺省为品种上市日（沿用 [Annualized Basis Distribution 的上市日表](../annualized_basis_distribution/DATA.md#历史窗口)），结束日缺省为严格早于执行日的最近一个 CFFEX 开市日。显式开始日不得早于品种上市日，显式结束日不得晚于执行日；解析后开始日晚于结束日为参数非法。
- **观测上界 `U`**：最近一个严格早于执行日、且被 CFFEX Calendar export 证明为开市的自然日。只有当本次执行无法在 `execution_date − 1` 及之前取得第 N 个开市日时才需要证明 `U`。证明范围是从执行日往前 31 个自然日至昨日；验证 Calendar export 的 dataset、view、version、exchange、窗口、记录身份与覆盖一致性，取 `is_open = 1` 的最后一条，并要求从该记录至昨日的每个自然日都有已验证事实。星期、节假日表、期货日线、`pretrade_date` 或更早的缺口都不是覆盖证明。31 日内无开市记录时无法证明 `U`，按覆盖不足失败。
- 显式结束日晚于 `U` 时（只可能发生在需要证明 `U` 的情形），检查 `(U, end_date]` 的 CFFEX Calendar：区间内存在 `is_open = 1` 的自然日（只可能是尚未完成的执行日）时，`end_date` 晚于可观测上界，按参数非法处理；区间内没有开市日时接受该结束日，实际介入日仍不超过 `U`。本 Case 的介入日必须是已完成的、可证明可观测的 CFFEX 开市日，因此不复用 sibling Case 允许结束日等于当前自然日的宽松口径。

## 目标观测窗口与持有周期日历

- **持有周期**：`forward_horizon` 是以 CFFEX 交易日为单位的正整数。终点 `t1` 是 `t0` 之后第 N 个 CFFEX 开市日，从 Calendar 的 `is_open` 事实计数；不使用自然日、SSE 日历、期货返回行、`pretrade_date` 或星期推算。选择 CFFEX 日历是因为样本的价格过程与实际合约生命周期都以该市场为准；指数侧只要求 `t1` 同日存在合法普通日线。
- **终点查找**：从 `end_date` 起在 CFFEX Calendar 中寻找第 N 个开市日，搜索上界为 `execution_date − 1`，按 `31 + 2N` 自然日步长从小窗口扩展。若在该上界内取得该日，令 `required_end` 为该日：所有终点都早于执行日，本次不需要观测上界，`horizon_not_observable` 不会发生。否则按上节证明 `U`，令 `required_end = U`。
- **目标观测窗口**：本次 Calendar 与行情窗口为 `[start_date, max(end_date, required_end)]`。Calendar 覆盖介入开市日、前瞻计数与全部终点日，行情窗口同时覆盖介入日与终点日；为定位 `required_end` 允许按同一步长向前扩展，扩展部分不改变样本语义。`required_end < execution_date`，因此不请求未来结束日；介入区间之外的未来观察数据只用于终点，不参与介入条件。
- 若介入区间内没有 CFFEX 开市日，Calendar 足以确定空窗口与机会覆盖率分母，本次执行既不证明 `U` 也不请求 Futures / Index 行情，直接返回合法空结果。
- **Calendar 覆盖**：`[start_date, max(end_date, required_end)]`，以及需要证明时的 `U` 的 31 自然日证明范围，都必须被证明完整；不完整时允许对同一范围执行一次 Calendar `ensure` 后重新 `export`，仍不完整则返回 `coverage_insufficient`，阶段为 `calendar`，并返回可取得的窗口与计数。Calendar 公共操作失败按 `upstream_unavailable` 处理。Case 不以任何其他事实推断开市日，也不把未知当休市。
- 介入区间内没有 CFFEX 开市日、或没有任何满足条件的样本，都是合法空样本，不是失败。

## DataLake 公共消费

1. 对所选品种调用 [Futures Daily](../../../../data_lake/datasets/tushare_equity_index_futures/SERVICE.md) 的 `ensure` 与 `export`，请求 `FuturesDailyRange(product_codes, start_date, max(end_date, required_end))`。一次执行只请求一个品种。
2. 从成功导出的 `underlying_index_code` 确认标的，并要求本次执行中该品种的一致标的身份；冲突或多种身份归 `upstream_unavailable`。
3. 用该指数代码调用 [Index Daily](../../../../data_lake/datasets/tushare_index_daily/SERVICE.md) 的 `ensure` 与 `export`，请求 `IndexDailyRange((index_code,), start_date, max(end_date, required_end))`。不按合约、不按品种分别请求指数。
4. 校验每个 view 的 dataset、view、version、范围、身份与覆盖完整性，再消费其中记录。期货按 `(contract_code, trade_date)` 唯一，指数按 `(index_code, trade_date)` 唯一；重复或身份冲突归 `upstream_unavailable`。
5. Futures export 必须包含目标品种在窗口内全部真实普通月合约的合约日行，直接按 `contract_code` 使用；禁止构造主力连续序列、按持仓量选合约、Slot 切换或用其他实际合约替代。允许 `volume = 0` 的真实行，不把零成交当缺行。

指数覆盖完整且请求窗口内的自然日都有已验证事实时，某 CFFEX 开市日没有同日普通指数日线说明指数市场该自然日休市，属于市场日历边界，按样本排除处理；指数覆盖不完整才是执行级失败。该 specialization 见 [Architecture 的 Reconciliation](ARCHITECTURE.md#与既有-authority-的-reconciliation)。

只访问 Dataset 公共类型、factory 与 service，不通过 SQLite、内部 Repository、Provider、CLI 或反解析导出 JSON 获取事实。缺少凭证、Calendar 前置操作失败、损坏或不兼容缓存等公共 `OperationError` 归 `upstream_unavailable`。合法公开结果的未覆盖目标归 `coverage_insufficient`。任何补齐失败都保留已合法提交的上游事实，由用户发起新请求时复用。

Futures 与 Index 的覆盖必须先被证明完整，才进入样本构造；不完整时返回 `coverage_insufficient` 并标明阶段 `futures` 或 `index`，不消费部分记录，也不把未覆盖日期当作无样本。

## 介入候选与准入

介入候选是 Futures export 中交易日落在 `[start_date, end_date]` 的全部真实普通合约日行，身份为 `(contract_code, trade_date)`。候选准入按下列顺序判定，每条候选只在首个适用原因下计数一次：

| 顺序 | 排除原因 | 判定 |
| --- | --- | --- |
| 1 | `outside_lifecycle` | `trade_date` 不在 `[list_date, delist_date]` 闭区间内。完整性已隐含该条件，此处作防御性复核。 |
| 2 | `nonpositive_dte` | `DTE = (delist_date − trade_date).days ≤ 0`。最后交易日当天的行属于此原因。 |
| 3 | `invalid_futures_price` | 介入日期货 close 不是有限正数。 |
| 4 | `index_unavailable` | 指数覆盖已证明完整，但该 CFFEX 开市日没有同日普通指数日线。 |
| 5 | `invalid_index_price` | 同日指数 close 存在但不是有限正数。 |
| 6 | `nonfinite_rate` | 由准入价格与 DTE 计算的 Basis、Basis Rate 或年化 Basis Rate 不是有限值。 |

通过准入的候选是**有效观察**。随后按请求的初始 DTE 区间（含两端，可空）筛选，再按年化 Basis 区间判定介入条件。DTE 筛选与 Basis 条件属于参数作用域，不是数据排除：前者计数为 `dte_excluded_count`，后者计数为 `basis_rejected_count`，均不进入排除原因统计。

介入条件与 DTE 全部只使用 `t0` 当日及合约静态生命周期信息。`t1` 行情、未来窗口是否可观测、终点是否存在，都不得影响候选或有效观察的构成。

## 远期样本与终点准入

对基准组介入集合（通过准入与 DTE 筛选）中的每条样本建立一条远期样本，身份为 `(contract_code, entry_trade_date, forward_horizon)`，并保留实际 `terminal_trade_date`；Basis 条件只决定样本是否属于条件组。远期样本按下列顺序判定，每条样本只在首个适用原因下计数一次：

| 顺序 | 排除原因 | 判定 |
| --- | --- | --- |
| 1 | `horizon_not_observable` | 在 `U` 已证明时，`[entry_trade_date, U]` 内不足 N 个 CFFEX 开市日，`t1` 尚不可建立；可随数据推进变为可观测。未证明 `U` 时不会产生该原因。 |
| 2 | `terminal_beyond_lifecycle` | `t1` 已建立且晚于 `delist_date`，合约生命周期不足以覆盖持有周期。 |
| 3 | `invalid_terminal_price` | 终点期货 close 或同日指数 close 不是有限正数。 |
| 4 | `terminal_index_unavailable` | 指数覆盖已证明完整，但 `t1` 没有同日普通指数日线。 |

`t1` 不晚于 `delist_date` 时，Futures 产品日完整性与合约全集保证该合约在 `t1` 恰有一条普通日线；缺失或身份冲突属于完整性与一致性异常，按 `upstream_unavailable` 失败，不作为可计数排除，也不缩短窗口或替换合约。

禁止用交割结算价、结算价、前收盘价、指数替代价格或任何非普通日线替代 close；`t1` 恰好是最后交易日时使用该日普通 close，不进入交割或移仓语义。终点不可观测、生命周期不足或市场日历边界都只能排除整条样本，不能改为更短窗口。本 Case 只需要 `t0` 与 `t1` 两个日期的普通日线，不读取中间日期用于收益计算，也不生成或持久化完整逐日路径。

## 覆盖与质量诊断

- `calendar`：请求窗口、`requested_units`、`successful_units`、`missing_units`、`pending_units`、`failed_units`、`complete`，以及证明得到的 `observation_upper_bound`。
- `futures`、`index`：沿用 sibling Case 的窗口计数形状；指数项带 `index_code`。合法导出以自身 committed snapshot 的 coverage 为准。
- `candidate_count`：介入候选数。`entry_exclusions`：上表六个原因的计数。`admissible_count = candidate_count − Σ entry_exclusions`。`dte_excluded_count`、`dte_included_count` 由 DTE 参数筛选得到。
- 条件组的 `basis_rejected_count`、`entry_qualified_count` 与基准组的 `entry_qualified_count = dte_included_count` 由 [Result](RESULT.md) 的组结果携带；远期排除计数按组分别统计。
- `entry_date_coverage`：不同条件合格介入交易日数除以介入区间内 CFFEX 开市日数；分母为零时为 null。`forward_sample_coverage`：不同有效远期样本介入交易日数除以不同条件合格介入交易日数；分母为零时为 null。两个比例都按组给出，且不把比例当作策略价值。
- 介入合格集合的初始 DTE 最小值、中位数与最大值，介入日期首末值与按自然年的介入样本计数，用于披露条件组与基准组的 DTE 与历史时期构成差异。这些诊断不能证明已经排除混杂因素。

## 状态区分

| 状态 | 含义与返回 |
| --- | --- |
| 参数非法 | 类型、枚举、有限性、区间方向、日期不可观测或超出上界、`forward_horizon` 越界等。返回 `invalid_request`，不访问行情。 |
| 合法但无有效样本 | 合法窗口内没有开市日、没有候选、没有通过准入的观察、DTE 筛选后为空、Basis 条件下为空或全部远期样本被排除。返回带完整诊断的空结果，不返回伪造零收益统计。 |
| 数据缺失或质量异常 | 覆盖无法证明、公共 view 非法、重复或冲突身份、缺失本应存在的普通日线。按 `coverage_insufficient` 或 `upstream_unavailable` 失败，返回可取得窗口与计数。 |
| 生命周期不足 | `t1` 晚于 `delist_date`，按 `terminal_beyond_lifecycle` 排除并计数；不缩短窗口、不替换合约。 |

## Metadata 的只读日期信息

Metadata 查询与 Execute 使用同一日期语义，但各自采集执行日。Metadata 只调用只读 Calendar `export`：缺失缓存时不创建、不写入、不访问 Source。它返回品种与上市日、Case 默认参数与合法约束、可遍历维度与资源上限，以及 `beijing_current_date`、`observation_upper_bound` 与 `calendar_status`。`calendar_status` 为 `available`、`coverage_insufficient` 或 `upstream_unavailable`；后两种状态下观测上界为 null，静态元数据仍可用。
