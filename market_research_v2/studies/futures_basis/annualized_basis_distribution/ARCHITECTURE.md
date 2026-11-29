# Annualized Basis Distribution

本 Case 属于 [Futures Basis Study](../README.md)，继承 [Market Research V2](../../../ARCHITECTURE.md)。当前运行基线已交付同步 Histogram、HTTP 与 Online Workspace。以下专题定义 Enhancement 的目标契约，由 WP2 实现。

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

## 公共应用边界

`market_research_v2.studies.futures_basis.annualized_basis_distribution` 发布同步、transport-neutral 的 `get_metadata() -> AnnualizedBasisDistributionMetadata` 和 `execute(request: AnnualizedBasisDistributionRequest) -> AnnualizedBasisDistributionResult`。Metadata 查询只读。一次 Execute 内共享数据准备和衍生计算，再对各组合分别计算。Case 独立执行。

- [Data](DATA.md) 拥有上市日、默认日期、DataLake 操作权限、行情准入和覆盖。
- [Computation](COMPUTATION.md) 拥有请求约束、样本选择、裁剪及统计编排。
- [Result](RESULT.md) 拥有返回的统计、追溯和诊断不变量。
- [Visualization](VISUALIZATION.md) 拥有图表的轴含义和展示范围。
- [HTTP](../../../../ui_http/products/annualized_basis_distribution/http-contract.md) 拥有传输投影，[Web Feature](../../../../ui_web/src/features/annualized_basis_distribution/ARCHITECTURE.md) 拥有渲染和交互。

## Enhancement WP2 验收

- 验证五种价格口径、真实合约日身份、生命周期与正 DTE、行情复用、数据质量及覆盖失败。覆盖默认日期、周末、节假日、缓存缺口、跨午夜、显式当日及上市前日期，区分非法窗口与合法空样本。
- 验证单值、常量、重复值、合法极值、裁剪取整及守恒、组合重叠、容量限制、箱端点与数值失败隔离。宽度、带宽和模式不改变相同有效样本的描述统计。覆盖公共网格、分辨率提示及无效共享网格。
- 验证 AccessGate、只读 Metadata、Execute 的参数与错误投影、OpenAPI/TypeScript 一致性。通过正式 Online Workspace 完成 [Web Feature 验收](../../../../ui_web/src/features/annualized_basis_distribution/ARCHITECTURE.md#delivery-acceptance)。

历史分位查询、收敛、预测、交易策略、回测和持久化留给独立需求。观察值与追溯关系由本 Case 拥有。
