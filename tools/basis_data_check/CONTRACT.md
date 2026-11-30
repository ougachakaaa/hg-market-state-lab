# Basis Data Check 契约

本文件定义 [Basis Data Check](README.md) 的输入、行情核验和交付语义。上游研究与市场事实分别由 [Annualized Basis Distribution Case](../../market_research_v2/studies/futures_basis/annualized_basis_distribution/ARCHITECTURE.md) 和下文链接的 DataLake 公共服务拥有。

## 执行边界

Basis Data Check 是本地独立 Developer Tool，按 [Tools catalog](../README.md) 使用仓库根 Python 环境。工具仅消费 Research V2 和 DataLake 的公开 Python 应用边界，正式模块不依赖工具。工具不拥有正式市场数据，也不加入正式研究、Statistics、DataLake、HTTP、Web、`lab` 或 Workbench 执行链路。

Agent 将自然语言转为明确参数，调用工具，读取并汇报结果。补充调查可在工具外进行。Pipeline 的数据访问、筛选、映射、判定和输出由确定性 Python 代码完成，无 LLM API、LangGraph、Agent Runtime、通用工具框架、Adapter Registry 或自动 Result Type Discovery。工具的范围止于本次原始日线核验及最新完整 Artifact。数据修复、全量质量治理、定期执行、Data Lineage 和历史存储均在范围之外。

## 输入、Case 执行与样本筛选

| 输入 | 语义 |
| --- | --- |
| `product`、`price_type` | 单一品种和研究价格口径，合法取值与缺省沿用 Case。 |
| `start_date`、`end_date` | Case 的 inclusive 研究窗口，省略时沿用其动态日期规则。 |
| `min_dte`、`max_dte` | Case 的 inclusive DTE 界，省略某一界表示该方向不限。 |
| `below_pct`、`above_pct` | 至少提交一个有限数值阈值。双侧下界必须严格小于上界。 |

参数每次可调整。阈值按百分数除以 100 转为 Case 的 `decimal_ratio` 单位，与 Observation 中的原始年化值比较。左侧严格小于，右侧严格大于，双侧取 OR，等于阈值不命中该侧。`below_pct=-50` 和 `above_pct=30` 分别表示低于 −50% 和高于 +30%。显示舍入只用于呈现。阈值应在调用 Case 前校验。

唯一支持 `AnnualizedBasisDistributionResult`。专用 `annualized_basis_distribution` Result Adapter 使用 Case package 发布的 `AnnualizedBasisDistributionRequest`、`Combination` 与 `execute()`。每次请求包含一个组合，显式将两端 Tail Trimming 设为零，选择 KDE 并沿用 Case 默认带宽。KDE 仅为现有公开 Case 请求所需的图表模式，同时避开固定宽度 Histogram 的箱数限制。Case 的资源上限和整体失败语义仍适用。

Adapter 从组合的 `effective_window` 取得实际窗口，按全部 `sample_references` 的 `observation_index` 解析同次共享 `observations`。筛选总体是满足日期、DTE 条件并通过 Case 准入的全部观察。图表载荷不参与筛选，`statistics_failed` 组的完整有效追溯仍可用于筛选。保留命中样本的原始 Observation、品种和价格口径、DTE、研究实际使用的两笔价格、基差、基差率和年化基差率。Case 级失败、无效追溯或容量超限使本次执行失败。容量超限时由用户调整研究窗口或 DTE 范围。工具没有 Top N、样本配额、随机采样或截断。

研究派生值只用于定位和说明。比对对象是原始日线价格，范围以本契约列出的字段为准。Case 的准入、裁剪和追溯细节由其 [DATA.md](../../market_research_v2/studies/futures_basis/annualized_basis_distribution/DATA.md)、[COMPUTATION.md](../../market_research_v2/studies/futures_basis/annualized_basis_distribution/COMPUTATION.md) 与 [RESULT.md](../../market_research_v2/studies/futures_basis/annualized_basis_distribution/RESULT.md) 拥有。

## 样本关联与行情获取

每个 Sample 是独立的筛选和报告单位，保留两条 Market Fact 引用。期货 Market Fact 的身份是 `(contract_code, trade_date)`，指数 Market Fact 的身份是 `(index_code, trade_date)`。指数身份来自 Observation 的 `underlying_index_code`。Query 根据这些身份构造两源查询，可对同次执行中相同 Market Fact 和实际行情请求去重。例如，同一指数日线只比对一次，结果关联回引用它的每个样本。Source Adapter 只访问并提取目标行情，不读取或筛选 Research Result。

### DataLake Source Adapter

原始侧读取 DataLake 中的 Tushare 行情，使用两个 Dataset 各自公开的 `create_service()` 与只读 `export()`。

| 公共服务 | 查询与匹配 |
| --- | --- |
| [Equity Index Futures Daily](../../data_lake/datasets/tushare_equity_index_futures/SERVICE.md) | `FuturesDailyRange` 按品种和 inclusive 日期窗口请求 `futures_daily` V2，按真实合约代码与交易日提取行。 |
| [Index Daily](../../data_lake/datasets/tushare_index_daily/SERVICE.md) | `IndexDailyRange` 按完整指数代码和 inclusive 日期窗口请求 `index_daily` V1，按指数代码与交易日提取行。 |

核对导出的 Dataset、view、版本、范围和记录身份。合法部分覆盖中可使用身份已确认的目标行，缺失目标须记录覆盖诊断。保留目标原始 public export 行。工具自己的读取禁止访问 SQLite、私有 Repository、内部 Source、CLI 或反解析 CLI JSON。Case 的正常数据准备按自身契约执行，工具在此之外仅做只读导出，不补齐、刷新或更正缓存，也不要求重取 Tushare 上游数据。

后续导出与 Case 执行可能取自不同 committed snapshot。逐样本核对其研究价格与对应的 DataLake 原始字段。普通 `open/high/low/close` 口径使用两边同名字段。研究 `settle` 使用期货日结算价和指数 `close`。保留两边值，并明确报告关联差异或无法确认的原因。原始研究价格始终按 Observation 保存。

### 外部 Source Adapter

工具使用根 Poetry 可选组中的 AKShare 1.20.70。外部行情来源和映射如下。请求日期均使用 `YYYYMMDD`。

| 实际行情来源 | AKShare 接口与标的映射 | 响应身份与价格 |
| --- | --- | --- |
| 中国金融期货交易所 | `futures_hist_daily_cffex(date=…)`，每交易日请求一次。DataLake 合约代码的 `.CFX` 后缀对应 CFFEX 标识，去掉后匹配原始 `symbol`。 | 精确匹配 `symbol`、`variety` 和 `date`。AKShare 从按日下载的行情文件提取各合约记录，并附上请求日期。读取同名 OHLC 和当日 `settle`，以点报价。 |
| 东方财富 | `index_zh_daily_em(symbol=…, start_date=…, end_date=…)`。`000300.SH → sh000300`、`000016.SH → sh000016`、`000905.SH → csi000905`。 | 指数由单指数查询标识绑定，返回行按 `date` 精确匹配。读取同名 OHLC，单位为指数点。 |
| 中证指数有限公司 | `index_hist_csindex(symbol="000852", start_date=…, end_date=…)`，对应 `000852.SH`。东方财富的 `sh000852` 和 `csi000852` 在实查期间未提供所需历史行，采用返回明确指数代码的中证指数接口。 | 逐行精确匹配 `指数代码` 和 `日期`，将 `开盘`、`最高`、`最低`、`收盘` 映射到 OHLC，单位为指数点。 |

来源映射固定。当前一次执行每个指数请求一次覆盖相应目标日的窗口，只保留命中所需的行情记录。接口目录见 [AKShare 期货文档](https://akshare.akfamily.xyz/data/futures/futures.html) 和 [AKShare 指数文档](https://akshare.akfamily.xyz/data/index/index.html)。

Adapter 将合约和指数代码、日期、调用参数、返回身份与字段的映射编码为确定性函数。它负责调用接口、确认响应所代表的标的和交易日、提取相关原始行并记录实际来源、接口、查询参数、获取时间和失败信息。返回行情必须对应指定真实合约或指数及交易日。主力连续合约、其他月份合约或相近日期不得替代。期货 `settle` 必须来自当日日结算价，禁止用收盘价或交割结算价替代。

实际接口已在根 Python 3.13、Pandas 3.0.6、NumPy 2.5.3 环境验证。中金所历史日线可返回已到期的 IM 合约与独立日结算价。三条东方财富映射和中证 1000 映射均取得过历史 OHLC。具体验证覆盖限于已查询的标的和日期。

## 标准化与确定性比较

标准化只处理可比所需的标的身份、交易日、字段名、数字类型和已证实的单位变换。保留转换前的相关记录。缺失、重复、无效或身份无法确认的数据须明确诊断，禁止填补、插值、任取重复行或用其他价格字段替代。

两源比较要求标的身份及交易日精确匹配。需逐字段比较期货 `open`、`high`、`low`、`close`、`settle`，以及指数 `open`、`high`、`low`、`close`。完整字段集适用于全部研究价格口径。成交量、持仓量、成交额、衍生指标或合约生命周期不在核验范围内。工具不复算年化基差、基差或统计结果，也不核验 Histogram、KDE 或金融计算模型。

价格按原始数值的十进制表示精确比较，等值的不同表示相等。期货报价点和指数点两侧单位一致。实查中金所 IM 期货以一位小数报价，外部指数样本以两位小数返回，部分 DataLake 指数记录有四位小数。保留两侧源精度，无容差、舍入或单位缩放。源精度不同导致的实际数值差也逐字段呈现。记录双方原值、标准化十进制值和可计算的差值（右值减左值）。研究使用价关联和跨源价格比较使用同一规则。

| 状态 | 字段判定 |
| --- | --- |
| `MATCH` | 两值均可比，且符合已确认的一致性规则。 |
| `MISMATCH` | 两值均可比，且存在已确认的价格差异。 |
| `UNVERIFIED` | 行情缺失、来源获取失败、身份不明或数值不可比，无法得出一致性结论。 |

Market Fact 用全部所需跨源价格字段汇总。Sample 用两条 Market Fact 及其两项研究价格关联检查汇总。两层均按同一优先级判定。任何必要项为 `MISMATCH` 时汇总为 `MISMATCH`，其余存在 `UNVERIFIED` 时汇总为 `UNVERIFIED`，所有必要项均为 `MATCH` 才汇总为 `MATCH`。关联检查的差异单独保留，Market Fact 判定仍反映两源行情比较。

## 最新 Artifact 与执行结果

唯一持久化产物为本地 `tools/basis_data_check/output/latest.json`，`output/` 由 Git 忽略。

| 顶层字段 | 内容 |
| --- | --- |
| `parameters` | 本次研究参数、实际生效的日期窗口、DTE、筛选阈值及筛选前 Case 样本数。 |
| `selected_samples` | 全部命中 Observation、研究价格口径和年化基差、两条 Market Fact 的身份引用。 |
| `original_data` | 目标 DataLake public export 原始行情、数据来源和取得情况。 |
| `external_data` | 目标外部原始行情、实际来源、访问接口、查询参数、获取时间、失败或缺失信息。 |
| `comparison` | 字段原值、可比值、可计算的差值、规则和判定，Market Fact 判定、研究价格关联检查、Sample 判定，以及命中和三态计数。 |

只保留目标相关记录和必要诊断。Artifact 不保存无关行情、凭证、GPT Request、Agent Session、Run ID 或历史校验次数。每个命中样本恰有一个校验结果，三态计数之和等于命中样本数。

Artifact 使用严格 JSON。上游行中的 Pandas 缺失标记、非有限数值及 JSON 无法原生表示的数值或时间标量保留其可读表示。缺失和不可比价格仍保留字段诊断与 `UNVERIFIED` 判定。

零命中是正常完整结果，跳过针对命中样本的额外行情读取。可归因到目标行情的来源不可用、缺失或不可比均记入相应字段诊断，保留所有命中样本及仍可完成的比对。即使存在 `MISMATCH` 或 `UNVERIFIED`，Pipeline 完整交付后也原子替换 `latest.json`。入口在替换成功后输出便于 Agent 读取的实际窗口、命中数、三态计数和 Artifact 路径。

无效输入、Case 级失败、Pipeline 中断或 Artifact 构造与写入失败均属于本次执行失败。报告失败阶段及安全诊断，保留先前完整 Artifact（若存在），并明确说明它属于先前执行。输出目录仅持久保留最后一份完整 Artifact。

## WP2 定向验收

- 通过独立入口修改参数并验证左侧、右侧、双侧、严格等值边界、非法阈值、原值筛选、日期与 DTE 约束。验证完整追溯、无截断、公开 Case 资源失败以及专用 Result Adapter 的映射。
- 验证真实合约、指数和交易日精确对应，重复查询复用且样本关系完整。验证期货五字段、指数四字段，以及研究 `settle` 对应两种原始字段的关联核对。
- 验证转换前记录、标准化值、规则与差值的留存。覆盖匹配、差异、外部部分缺失、重复、身份不明、关联差异及三态优先级。验证所有命中都有结果，三态计数与命中数一致。
- 验证零样本、带差异或不可比字段的完整执行、最新 Artifact 原子覆盖、执行中断保留旧文件及 Agent 可读摘要。
- 完成至少一次真实历史极端样本核验，输出真实行情和来源。行情无法获取时报告实际限制，测试夹具仅作为定向测试证据。
