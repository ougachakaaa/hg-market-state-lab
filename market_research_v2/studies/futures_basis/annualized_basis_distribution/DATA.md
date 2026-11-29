# Annualized Basis Distribution 数据契约

本契约拥有 [Case](ARCHITECTURE.md) 的日期覆盖、DataLake 消费权限、对齐与数据质量。市场事实由 [DataLake Dataset](../../../../data_lake/DATASETS.md) 拥有。

## 历史窗口

品种上市日用作本 Case 的研究下界。它不是合约最后交易日或缓存覆盖证明。

| Product | 上市日 | 来源 |
| --- | --- | --- |
| IF | 2010-04-16 | [证监会](https://www.csrc.gov.cn/csrc/c100028/c1002362/content.shtml) |
| IH、IC | 2015-04-16 | [证监会](https://www.csrc.gov.cn/csrc/c100028/c1001971/content.shtml) |
| IM | 2022-07-22 | [证监会](https://www.csrc.gov.cn/csrc/c100028/c4576490/content.shtml) |

每次 Metadata 查询或 Execute 各自采集一次 `Asia/Shanghai` 自然日。缺省开始日为品种上市日。缺省结束日为严格早于该自然日的最近 CFFEX 开市日。显式日期允许至当日，非交易日可作边界。上市前、未来、或解析后开始日晚于结束日均为参数错误。执行返回提交界与解析后的 inclusive 窗口。合并重叠或相邻的实际窗口，窗口之间未选中的日期不补齐。

## 默认结束日与 Calendar 权限

- 使用 [Trade Calendar 公共服务](../../../../data_lake/datasets/tushare_trade_calendar/SERVICE.md) 对 `CFFEX` 导出从执行日往前数 31 个自然日至昨日的闭区间。验证 Calendar export 的 dataset、view、版本、exchange、窗口、记录身份与覆盖一致性。取最近一条 `is_open = 1` 的记录。只有从该记录至昨日的每个自然日都有已验证事实，才认定它为默认结束日。更早的缺口不影响已证明的结果。星期、节假日表、期货日线以及单独的 `pretrade_date` 均不能作为覆盖证明。
- `get_metadata()` 只调用只读 `export`。缺失缓存时不创建或写入缓存，不访问 Source。返回品种、上市日期、价格类型、参数默认值和静态约束，以及 `beijing_current_date`、`previous_cffex_trading_day` 和 `calendar_status`。状态为 `available`、`coverage_insufficient` 或 `upstream_unavailable`。后两种状态下上一交易日为 null，静态元数据仍可用。31 日内无开市记录时无法证明默认日，报覆盖不足。
- Execute 先完成可独立验证的请求校验。仅当至少一组需缺省结束日且读取显示覆盖不足时，允许对上述范围执行一次 Calendar `ensure` 后重新 `export`。补齐后仍无法证明则返回覆盖不足。Calendar 公共操作失败，包括损坏或不兼容缓存，按上游不可用处理。全部显式结束日时跳过此默认日期解析，行情数据的既有日历前置条件仍适用。
- 解析动态日期后验证实际窗口，再准备 Futures 和 Index 行情。跨上海午夜时 Metadata 与 Execute 可采集不同日期，Execute 本身始终使用其起始日期基准。

## Public Service 使用

1. 每个合并窗口对单一品种调用 [Futures Daily](../../../../data_lake/datasets/tushare_equity_index_futures/SERVICE.md) 的 `ensure`，再以同一 `FuturesDailyRange` 调用 `export`。DataLake 维护 CFFEX 日历与普通合约横截面的完整性，复用已成功的目标，并只对缺失或未成功目标补齐。
2. 用成功导出的 `underlying_index_code` 确认标的，验证同一品种在本次执行中的标的身份一致。对每个有待配对合约的合并窗口，用其首末待配对交易日及该指数代码构造 `IndexDailyRange`，通过 [Index Daily](../../../../data_lake/datasets/tushare_index_daily/SERVICE.md) 的 `ensure` 后 `export` 取得同日事实。无待配对行时省略 Index 请求。Index Daily 拥有 SSE 日历前置条件；Case 不另推交易日。
3. 校验每个 view 的 dataset、view、版本、范围、身份和覆盖完整性，再消费其中的记录。期货按合约和交易日唯一，指数按代码和交易日唯一。重复或身份冲突归入 `upstream_unavailable`。待配对合约属于 `list_date <= trade_date <= delist_date`，DTE 为正，选定期货价格为有限正数。对应指数日线按精确标的身份和交易日查找，选定价格也须为有限正数。未发布或缺失必要日线按覆盖不足处理。禁止插值、零填充和价格回退。

只访问 Dataset 公共类型、factory 和 service，不通过 SQLite、内部 Repository、Provider、CLI 或反解析导出 JSON 获取事实。生产者管理自己的快照和缓存，Case 不承诺跨 Dataset 同时快照或行情 freshness。缺少凭证、日历前置操作失败、损坏或不兼容缓存等公共 `OperationError` 归为 `upstream_unavailable`。合法公开结果的未覆盖目标归为 `coverage_insufficient`。任何补齐失败均保留已合法提交的上游事实，由用户发起新请求时复用。

## 覆盖与质量诊断

- `coverage.futures` 和 `coverage.index` 按起始日期列出各自已请求的窗口与 public coverage 计数。每项包含 `start_date`、`end_date`、`requested_units`、`successful_units`、`missing_units`、`pending_units`、`failed_units`、`complete`，指数项加 `index_code`。合法导出以自身 committed snapshot 的 coverage 为准。覆盖不足失败提供可取得的窗口和计数。
- `coverage.observation_window` 返回已通过 Case 准入、可参与筛选的观察日期首末值（无观察时为 null）。`coverage.exclusions` 按首个适用原因计数，优先级为 `outside_lifecycle`、`nonpositive_dte`、`invalid_futures_price`、`invalid_index_price`、`nonfinite_rate`。同一合约日不重复计数，DTE 小于零且位于生命周期外归入生命周期外。已排除行不会送入 Statistics。
- 休市、已证实无活跃合约、已闭合窗口内没有满足 DTE 条件的观察，均可能产生合法空样本。日期首末值不证明中间行情完整，完整性以 public coverage 与必要的同日配对为依据。
