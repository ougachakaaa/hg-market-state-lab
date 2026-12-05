# Market Research V2 architecture authority

## 定位与边界

`market_research_v2/` 拥有同名 Python namespace，是仓库唯一的金融研究模块。它使用仓库根 Python 项目，拥有 Case 的研究语义、执行接口、结果和同次执行的 Sample Traceability。Annualized Basis Distribution 通过 Python、HTTP 和 Online Workspace 交付；Basis Conditional Forward Return & Attribution 通过 Python、HTTP 和 Online Workspace 交付单组研究。参数组合契约已锁定，运行时交付按后续工作包推进。

## Study 与 Case

Study 组织相关金融研究问题，可以用目录与研究目标说明容纳多个 Case。Study 没有运行时类型、基类、生命周期、Executor、Registry 或持久化模型。研究范式不决定物理目录划分。

Case 是最小的独立金融研究业务单元，可以独立执行。每个 Case 首先用自然语言定义金融问题、研究动机、对象及边界、预期结果。Case 拥有以下职责，具体代码组织由研究需求决定。

| 职责 | Case 所有权 |
| --- | --- |
| Parameters | 定义参数形状、类型、金融语义、合法性及组合的业务筛选规则。 |
| Data Adapter | 定义所需市场事实，通过 DataLake 公共接口获取、对齐、验证和组织数据。 |
| Computation | 管理金融衍生计算、样本构造、筛选、分组及统计工具调用。Case 按实际问题演化自己的计算过程。 |
| Result | 定义结果金融语义、计算与统计口径、实际执行参数、生成上下文、必要的数据来源及样本质量信息。统计结果直接进入对应的业务结果结构。 |
| Visualization | 定义业务标签、数据选择、图表组合、轴含义与展示口径。独立 Visualization / UI 能力负责实际渲染。通用统计图表数据适配属于展示能力，可供 Case 使用。 |

## 公共依赖

- [DataLake](../data_lake/ARCHITECTURE.md) 提供原始市场事实。Case 仅消费已发布的 Dataset 公共接口及其允许的操作，禁止直接访问内部 Repository、SQLite 或 Provider。
- [Statistics](../market_statistics/ARCHITECTURE.md) 提供业务无关的公共数值 API，现有方法为 Quantile、IntervalCount、Mean、EmpiricalPercentile、PopulationVariance 和 Gaussian KDE。Case 构造合法数值样本并保留其金融上下文。Statistics 拥有数值计算契约，独立于 Research V2、DataLake 与 UI。

## 专题与延期范围

- [Execution](execution/ARCHITECTURE.md) 拥有业务无关的参数化执行边界。首个真实 Case（[Basis Conditional Forward Return & Attribution](studies/futures_basis/conditional_forward_return/ARCHITECTURE.md)）已驱动 ResearchPlan、维度展开、失败汇总及参数与结果对应契约。
- [Futures Basis](studies/futures_basis/README.md) 是首个 Study 的目标与方向入口。首个 [Annualized Basis Distribution Case](studies/futures_basis/annualized_basis_distribution/ARCHITECTURE.md) 提供同步 Python 执行，通过正式 HTTP 与 Online Workspace 交付；第二个 [Basis Conditional Forward Return & Attribution Case](studies/futures_basis/conditional_forward_return/ARCHITECTURE.md) 承接条件远期收益、收益归因与参数敏感性研究。
- [Equity Index Options](studies/equity_index_options/README.md) 组织股指期权研究。首个 Case [Option Trade Return](studies/equity_index_options/trade_return/ARCHITECTURE.md) 定义真实合约日的条件收益研究。Case 通过 Python 和 HTTP 交付多组统计与样本追溯。

Observation、样本转换和结果组合可作为 Case 内部业务职责。V2 禁止建设通用 Observation、Conversion、Association、SampleBinding 框架、通用 Research Engine、Research DSL、Case Registry 或插件框架。共享目录与抽象须有实际复用需求。Publication、持久化 Research Run、通用成果存储、调度及并行执行暂缓设计。
