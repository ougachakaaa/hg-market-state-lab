# Futures Calendar Spread 历史期现基差

本契约定义 [Daily Data Product](ARCHITECTURE.md) 的历史读取。[Product 查询](history.py) 和
[HTTP 接口](../../../../../ui_http/products/futures_calendar_spread/http-contract.md#历史读接口)
已实现，供 WP3 在线图表与单日联动使用。

## 数据范围与读取

公开应用入口 `query_basis_history(product_code, *, price_basis="close")` 接受一个规范 IF/IH/IC/IM 品种。与 [Daily 指数参考](DAILY_INDEX_REFERENCE.md#selection-and-isolation) 使用同一品种与标的映射。查询范围为品种有效上市日（沿用 [CFFEX family 事实](../../cffex_equity_index_basis/ARCHITECTURE.md#family-与标的事实)）至查询开始时的 Asia/Shanghai 当前日期，含两端。请求校验先于服务创建和 I/O。

- 通过 DataLake 公开 [Calendar](../../../../../data_lake/datasets/tushare_trade_calendar/SERVICE.md)、[Futures](../../../../../data_lake/datasets/tushare_equity_index_futures/SERVICE.md) 和 [Index](../../../../../data_lake/datasets/tushare_index_daily/SERVICE.md) Export 读取已提交事实。先分别取得 CFFEX 与 SSE 日历，把两者均有合法日历事实的连续自然日形成最大区间，在每个区间批量读取一个期货品种及其标的指数。连续区间按日历覆盖划分，与图表视窗、合约和观测日期无关。DataLake 继续执行各自的日历前置和完整性规则。
- 仅消费成功 units 的事实。以同一交易日、正确标的和各自交易所的开市证据连接当日选定的 Futures 和 Index 价格。Futures 和 Index 的缓存快照独立。部分覆盖保留可用的合法观测，覆盖信息同时反映日历缺口和已知开市日内的行情缓存缺口。未覆盖日期或未成功的行情单位不能证明 Source 无数据。两侧日历明确闭市或成功空期货 unit 属于已知事实。
- 不调用单日查询逐日装配，不 Ensure，不读取内部存储，不复用要求完整四槽面板的 V1 Snapshot 查询。历史无观测可以是合法空结果。非法身份、重复、损坏缓存、服务失败或不合法 Export 仍按公开类型和证据报告失败，不能吞掉错误或返回部分成功结果来掩盖契约缺陷。

## 合约与观测

曲线身份为 DataLake 完整 `contract_code`，如 `IM2609.CFX`。曲线包含同一真实合约在冻结事实有效生命周期内的全部有效观测，键为 `(contract_code, trade_date)`。Slot、主力及流动性变化不影响曲线身份、排序或范围。合约按完整代码升序，观测按交易日升序。

历史采用 [Daily 期现比较](DAILY_FUTURES_SPOT_COMPARISON.md#inputs-and-financial-definition) 的价格、符号、DTE、计算顺序和数值有效性。图表的绝对基差是带符号的 `signed_spread`（F − S，点），年化基差是 `annualized_spread_ratio`（365 × ln(F/S) / DTE，decimal ratio）。同属一个合约和交易日且使用相同源事实时，这两项及两侧实际价格、DTE 与单日表相同。历史读取共享 Daily 期现计算以保持这一等价性，Daily 分槽、失败边界和单日结果继续由原契约定义。

历史响应仅包含 DTE > 0 且两项指标均有效的观测。DTE=0 当日两项均不进入图表，单日表仍保留其原有点差及空年化。缺报价、所选价格非正或经 Daily 规则判定的局部算术失败均不生成观测。合法的零为有效观测，临近交割的有限极端值保留原精度。禁止补值、前值替代、插值、截断和平滑。V1 Basis History 的简单比例、线性年化及到期日分母规则仍由其既有契约定义。

## 历史观测 Slot

用每个已成功 product-day 的完整 Futures Export 记录建立当日真实合约集合。
按交易日内存分组，复用 [正式 Slot Resolution](../../../../../market_algorithms/futures/SLOT_RESOLUTION.md)
的 ContractMetadata、DailyUniverseEvidence 与 resolve_daily_slots。解析先于指数对齐、
DTE、价格、计算和展示过滤。到期日合约仍参与解析。禁止跨日合并 metadata、根据合约代码或
DTE 猜测 Slot、逐日 Export 或读取 Instrument。仅当已验证集合产生
`invalid_month_structure` 时，保留有效基差并以 null 表示该日观测 Slot，内部记录日期及
合约数不符或月份序列不符。非法身份、证据或生命周期等维持原失败分类。
Slot 与可选日期、Series 身份和覆盖状态独立。单日解析继续严格要求正式结构。

## 对外结果与验收

历史结果携带品种、标的指数、闭区间读取范围、两侧日历共同验证的闭区间、其中已证实的 CFFEX 开市日期、覆盖状态、实际可选交易日及合约曲线。只有两侧日历完整覆盖读取范围、两套行情 Export 均证明其各自目标完整时，覆盖状态才是 complete，否则为 partial。覆盖状态与有效观测数量分开。可选日期是全部有效观测日期的有序并集。用于判断断点的开市日期独立保留。结果携带所请求的 `price_basis`、实际 `futures_price_field` 和 `index_price_field`，
以及取自过滤前 Futures 事实的升序唯一 `contract_codes`，供展示稳定分配合约颜色。
每项观测携带交易日、`futures_price`、`underlying_price`、可空 `slot`、DTE 及两项指标。HTTP 投影见 [历史读接口](../../../../../ui_http/products/futures_calendar_spread/http-contract.md#历史读接口)。

使用定向夹具验收批量查询、部分覆盖、合法空结果、跨 Slot 合约连贯性、同日标的对齐、DTE=0、正负及零、高年化极值和分类错误。用相同源事实运行历史与单日读取，逐一对比共同的合约和日期，验证原始价格、DTE、点差及年化比例。另验收单日到期日点差仍保留，现有跨期与期现行没有减少。测试不以真实缓存刷新为前置条件。
