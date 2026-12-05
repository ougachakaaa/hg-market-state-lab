# Option Trade Return parameters and result

继承 [Case architecture](ARCHITECTURE.md)。本文拥有业务接口语义。HTTP 和前端类型在交付阶段由各自的 authority 定义。

## 参数与身份

单组合包含 `product_code`、`entry_start_date`、`entry_end_date`、`observation_end_date`、`call_put`、`expiry_slot`、`strike_rank`、`entry_rule` 和 `exit_rule`。产品为 DataLake canonical code，日期为 date，方向为 CALL/PUT，Slot 为 M0–M2 或 Q1–Q3，Rank 为 ATM 或带正整数 N 的 OTM/ITM。首轮规则取 `UNCONDITIONAL` 和 `AT_EXPIRY`。详见 [Data](DATA.md)、[Computation](COMPUTATION.md) 和 [Analysis](ANALYSIS.md)。

每条同次执行的样本由完整组合身份与 `entry_date` 定位，并保留所选真实 `contract_code`。同一合约从多日或多个档位进入时各自成样。结果携带实际执行参数、数据口径及来源、观察上界、窗口与覆盖、状态、逐候选日结果和统计。来源足以定位使用的 Dataset、view 和请求范围。

## 样本与退出

| Entry Observation 字段 | 类型与单位 |
| --- | --- |
| `product_code`、`underlying_index_code`、`contract_code` | DataLake canonical 字符串 |
| `entry_date`、`expiry`、`delist_date`、`last_exercise_date` | date，分别为介入、正式到期、最后交易、最后行权 |
| `call_put`、`expiry_slot`、`strike_rank` | 对应组合参数 |
| `settlement_month` | YYYYMM 字符串 |
| `strike`、`underlying_close`、`entry_premium` | 有限正数，指数点 |
| `entry_dte` | 正整数，自然日 |
| `moneyness` | 有限数，无量纲比率 |
| `contract_multiplier` | 有限正数，人民币元每点每张 |
| `volume` | 有限正数，手 |

Entry Observation 仅含介入时事实及其衍生值。完成的 Trade Outcome 由该 Observation、Exit Rule identity、Exit Result 和 Return Metrics 组成。Exit Result 包含 `exit_date`（date）、`exit_value`（非负有限数，点）、`exit_reason`（首轮正式到期）、`exit_price_basis`（首轮经核实的合约最后交易日结算值）、`holding_calendar_days`、`holding_trading_days`（非负整数）。Return Metrics 遵循 [Computation](COMPUTATION.md) 的点、人民币元和无量纲比率。

## 覆盖与对账

候选数等于介入窗口中已证实的 CFFEX 开市日数。每个候选日恰有一个最终状态，计数可加总至候选数。按事实获取、合约选择和介入、退出的先后确定首个失败或排除原因。

| 状态 | 含义 |
| --- | --- |
| 完成 | 介入合格且有已验证退出值，合法零值仍计入 |
| 档位不足 | 完整挂牌集合中不存在请求档位 |
| 介入不合格 | 选中合约后未满足日期、价格或成交资格 |
| 尚未到期 | 介入合格且最后交易日晚于观察上界 |
| 数据或覆盖缺失 | 上游覆盖、合约或结算事实无法证明 |
| 其他明确排除 | 如 DataLake 已证明的上市前空全集 |

区分合法空样本、上游不可用、必需覆盖不足和业务计算失败。未知日历时报告无法确定候选总量。已知候选日下，影响样本资格或到期结果的未解决事实缺口使受影响组合报告覆盖不足，并保留诊断与可对账的已有证据。每项有效统计只使用同次执行对应样本，并能回查逐候选日状态。

## Python 应用

`market_research_v2.studies.equity_index_options.trade_return` 发布
`get_metadata()`、`execute(TradeReturnRequest)` 和 `execute_sweep(TradeReturnPlan)`。
Rank 为 `ATM`、`OTM N` 或 `ITM N` 的规范字符串，N 为无前导零的正整数。
Plan 提交产品、日期和规则等固定参数，以及有序的方向、期限与档位轴。
未指定轴时使用默认 36 组。可仅提供部分轴，其余使用默认轴并排在显式轴之后。
Metadata 标明支持的参数、产品准入和执行限制。

单组和扫描均提供按展开顺序编号的组合、逐日终态、事实来源、覆盖和同次执行样本表。
组合编号与介入日期定位一条样本，追溯索引指向响应内的样本表。组合覆盖不足时保留
已知的逐日和完成样本证据，统计缺席。统计失败标记为 `calculation_failed`，保留同次
样本。请求最多容纳 100,000 条候选日追溯引用，超过时整体返回
`resource_limit_exceeded`。IO 与 HO 使用同一路径，未验证的到期结算标记
`DATA_READINESS_NOT_VERIFIED`，不作为完成交易。
