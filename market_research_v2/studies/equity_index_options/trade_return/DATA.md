# Option Trade Return data and readiness

继承 [Case architecture](ARCHITECTURE.md)。本文件拥有研究专属的市场事实准备和资格验证。原始事实的完整性及数据来源由 DataLake 定义。

## 公共事实与观察边界

| 公开 Dataset | 请求与用途 |
| --- | --- |
| [CFFEX Calendar](../../../../data_lake/datasets/tushare_trade_calendar/SERVICE.md) | `TradeCalendarRange`，确定介入候选日、到期滚动及持有开市日。 |
| [Equity Index Options](../../../../data_lake/datasets/tushare_equity_index_options/SERVICE.md) | `OptionsDailyRange`，单产品范围内的完整逐日链、Instrument metadata、选中合约 Close/volume 及到期日 settle。消费 `OptionsDailyExport` V3 与 `OptionsDailyRow`。 |
| [Index Daily](../../../../data_lake/datasets/tushare_index_daily/SERVICE.md) | `IndexDailyRange`，对齐介入日指数 Close。指数身份取 Options 公布的 [Instrument 关系](../../../../data_lake/datasets/tushare_equity_index_options/FACTS.md)。 |

每个 Dataset 通过公开 Python `create_service()` 使用 `coverage`、`ensure`、`export`。正式准备先 ensure 再 export，按导出范围、版本、覆盖和记录核对所需事实。Coverage 可只读诊断，并以 Export 的覆盖作为结果依据。Research 的依赖终点为公开 Application Service。IO、HO、MO 共用 Options 契约及选约路径，查验各产品的挂牌与单位实证。首轮真实研究与准入基线为 MO。

请求显式提供 `entry_start_date ≤ entry_end_date ≤ observation_end_date`，三个字段均为自然日期。介入窗口两端包含。观察上界无隐式默认，执行开始时固定并进入请求身份，退出事实可晚于介入窗口结束日且不可晚于观察上界。以上海日期拒绝未来观察上界，今日缺失的应需事实按上游未覆盖处理。保留用户指定的介入窗口。

请求内只准备一次覆盖相同需求的公共事实，并建立 Calendar、日链与真实合约索引。先准备介入窗口的完整链和介入所需 Index Close，再准备已选中且合格的原合约在观察上界内所需的到期产品日。已准备的产品日复用，缺失目标去重后批量请求。Calendar 覆盖介入窗口、确定 Slot 所需的日期和退出所需的持有区间。合约尚未到期时记录未完成状态。日期已达观察上界内的到期日而事实缺失时，记录退出覆盖失败。

## 合约全集与介入资格

依据 [Options 完整性契约](../../../../data_lake/datasets/tushare_equity_index_options/CONTRACT_UNIVERSE.md) 消费每个成功产品日冻结的完整 active contract set，包括上市和最后交易日，保留其实际 Instrument metadata。成功数据使用当次保存的事实依据。根据 [Computation](COMPUTATION.md) 核对该日完整月份集合、同月合约生命周期和合法 Call/Put 组合。缺月、不规则月份或日期异常需要可核实的交易所依据，否则归为数据缺口或语义冲突。DataLake 已证明的上市前空产品日单独计数。部分导出无行且无法区分已证明空集合与覆盖缺口时，对该产品日进行一次共享的公开单日导出，按其覆盖确认状态。

定档需要有限且为正的指数 Close。选约以后核对有限且为正的合约 Close、正成交量、正 DTE、介入日严格早于 `delist_date`。合法行情事实可以不具备样本资格，例如零成交或零收盘价。报价非正和非有效数值不得产生收益。零成交或零价格不改变档位，零到期支付可能是真实退出价值。期权价格均用指数点，volume 为手。最终结算只使用经核实的原合约和正式交易日。

## 到期结算口径

合约 `expiry`、`delist_date` 与 `last_exercise_date` 分别表达到期日、最后交易日、最后行权日。中金所股指期权为欧式现金交割，三者在适用规则下为同日，任何事实冲突均须对账。正式交割参考价为最后交易日标的指数最后两小时算术平均价，保留至百分之一点。最后交易日的 Call 合约结算点数为 `max(参考价 − strike, 0)`，Put 为 `max(strike − 参考价, 0)`。Case 的费用前退出价值采用该合约结算事实，账户是否实际行权另受手续费和行权条件约束。普通日结算价与指数日 Close 均不作为到期支付。参见[中金所交易细则第 21–22、27–31 条（全文）](https://www.cfc108.com/zxjtqh/articleFileDir/2024-01/02/33b90a32780e41e1931b82612df1bc38/2024010214451430671.pdf)。

Tushare 将 `settle` 发布为日结算价。对 MO，本节实证支持仅在原合约最后交易日、生命周期一致且覆盖完整时将其用作到期结算点数。真实零结算保留，缺值、负值及与正式结算的已知冲突均不得转为支付。按 [合约信息](https://tushare.pro/document/2?doc_id=158)，`per_unit` 为合约单位，`opt_multiplier` 为按除权除息调整后的合约单位，`quote_unit` 为报价单位。`opt_daily` 发布点数行情及手数成交量，见 [日行情字段](https://tushare.pro/document/2?doc_id=159)。人民币换算依据交易所规则公布的每点 100 元，通过元数据核验单位和一致性，无需在两个同值字段之间猜测。单位冲突使受影响样本无法准入。

## MO 数据准入实证

基线 `d2367484c23c9e170a65732924b8fa20aba4be8e`，2026-12-05。通过三个 Dataset 的公开 `ensure` 和 `export` 在独立检出中取得真实数据。主 worktree 的旧 Options 缓存在只读调用报 `CacheIncompatibleError`，原样保留。复核公共 facade、service 实现和现有 V3、完整集合、部分覆盖及已证明空全集测试契约。

复现时对 MO、CFFEX 和对应指数按下表区间调用公开接口。Calendar 和 Index 覆盖完整，Index 导出 10 个开市日收盘记录。Options V3 覆盖完整，导出 2,362 行。四个窗口的实际元数据都是 `per_unit=100`、`opt_multiplier=100`、`quote_unit=指数点`。存在 79 条零成交量记录，样本中无非正 Close。已证明的空全集与零 Close 的准入语义依据上游契约及本 Case 规则。

| 观察窗口（包含端点） | Options 行数 | 到期日的 M0–M2 / Q1–Q3 | 下一开市日的 M0–M2 / Q1–Q3 |
| --- | ---: | --- | --- |
| 2022-07-22 | 150 | 首日 2208/2209/2210 · 2212/2303/2306 | — |
| 2025-10-16 至 2025-10-20 | 756 | 2510/2511/2512 · 2603/2606/2609 | 2511/2512/2601 · 2603/2606/2609 |
| 2025-11-20 至 2025-11-24 | 736 | 2511/2512/2601 · 2603/2606/2609 | 2512/2601/2602 · 2603/2606/2609 |
| 2025-12-18 至 2025-12-22 | 720 | 2512/2601/2602 · 2603/2606/2609 | 2601/2602/2603 · 2606/2609/2612 |

三个到期月份分别以 [MO2510 通知](https://m.hicend.com.cn/h5/CommonArticleDetail/14209)、[MO2511 通知](https://www.jrqh.com.cn/detail/7476)、[MO2512 通知](https://www.publicnow.com/view/458FC5D00D4CC915BB3BF0319999760294E039FC)中的官方参考价对账。筛选 Options V3 中到期当日的对应月份及真实合约，按官方两位小数参考值进行十进制减法，对比到百分之一点。MO2510 56 行、MO2511 46 行、MO2512 62 行均相符，三类日期字段均等于对应的正式最后交易日。

下表保留参考价两侧最近档位，ITM/OTM 按参考价判定。表中日期在每条记录上同时为 `expiry`、`delist_date`、`last_exercise_date`。价格、支付和差值均为点，差值为 Settle 减预期值。

| Contract code | 方向与状态 | Strike | 日期 | Close | Settle | 参考价 | 预期值 | 差值 | 结论 |
| --- | --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | --- |
| MO2510-C-7200.CFX | CALL ITM | 7200 | 2025-10-17 | 30.00 | 30.33 | 7230.33 | 30.33 | 0.00 | 相符 |
| MO2510-C-7300.CFX | CALL OTM | 7300 | 2025-10-17 | 0.20 | 0.00 | 7230.33 | 0.00 | 0.00 | 相符 |
| MO2510-P-7200.CFX | PUT OTM | 7200 | 2025-10-17 | 0.20 | 0.00 | 7230.33 | 0.00 | 0.00 | 相符 |
| MO2510-P-7300.CFX | PUT ITM | 7300 | 2025-10-17 | 69.60 | 69.67 | 7230.33 | 69.67 | 0.00 | 相符 |
| MO2511-C-7100.CFX | CALL ITM | 7100 | 2025-11-21 | 30.40 | 30.59 | 7130.59 | 30.59 | 0.00 | 相符 |
| MO2511-C-7200.CFX | CALL OTM | 7200 | 2025-11-21 | 0.20 | 0.00 | 7130.59 | 0.00 | 0.00 | 相符 |
| MO2511-P-7100.CFX | PUT OTM | 7100 | 2025-11-21 | 0.20 | 0.00 | 7130.59 | 0.00 | 0.00 | 相符 |
| MO2511-P-7200.CFX | PUT ITM | 7200 | 2025-11-21 | 66.60 | 69.41 | 7130.59 | 69.41 | 0.00 | 相符 |
| MO2512-C-7300.CFX | CALL ITM | 7300 | 2025-12-19 | 35.40 | 35.62 | 7335.62 | 35.62 | 0.00 | 相符 |
| MO2512-C-7400.CFX | CALL OTM | 7400 | 2025-12-19 | 0.20 | 0.00 | 7335.62 | 0.00 | 0.00 | 相符 |
| MO2512-P-7300.CFX | PUT OTM | 7300 | 2025-12-19 | 0.20 | 0.00 | 7335.62 | 0.00 | 0.00 | 相符 |
| MO2512-P-7400.CFX | PUT ITM | 7400 | 2025-12-19 | 64.20 | 64.38 | 7335.62 | 64.38 | 0.00 | 相符 |

结论为 `READY_FOR_WP2`，适用于 MO 首轮。IO 和 HO 的可复用接口、产品映射及适用的交易所结算规则已核对，真实结算行尚待各自验证。后续对账无可用事实时报告 `DATA_READINESS_NOT_VERIFIED` 并指出缺失事实。若出现已证实的结算冲突，保留两方证据，另行决定是否需要上游公开补强。
