# Option Trade Return Web 工作台

继承 [presentation authority](../../../presentation-architecture.md) 与 [Workspace authority](../../../workspace.md)。
研究语义归属 [Case](../../../../market_research_v2/studies/equity_index_options/trade_return/ARCHITECTURE.md)，
传输与生成类型依照 [HTTP contract](../../../../ui_http/products/option_trade_return/http-contract.md)。

工作台由 Online Workspace 的研究 V2 导航进入。公共范围应用于全部平等研究组。
每组拥有独立身份、名称、准入、退出和价格配置。复制保留配置并分配新身份。
Metadata 驱动产品准入状态、条件及参数控件、价格函数和资源上限。
表单按百分数编辑比例字段，提交时转换为 ratio。后端负责金融判断及数据规模验证。
日期可选择产品上市以来的完整历史，观察截止日不得晚于上海当前日。
回看交易日按 Metadata 校验正整数，真实历史覆盖由 Case 验证。

Online Controller 通过共享认证 transport 管理 Metadata、一次多组提交和追溯请求。
编辑草稿、请求快照及响应归属于当前页面实例。结果和组身份绑定到成功执行的快照，
编辑及失败重试期间继续对应实际执行。离开页面或退出 Workspace 时释放请求和状态。

结果使用后端原样提供的状态、覆盖、统计分母和共同分箱。分布显隐与指标切换只影响当前显示。
配对按组身份选择，解释类型及右减左统计使用同一响应。诊断区区分未完成、排除、失败和覆盖缺口。

附加入场条件可选 DTE 首次向下穿越阈值，Moneyness 可显式不限。公共配置可启用入场 Moneyness 条件收益分组，按百分点输入间距。MO · DTE 30 Crossing 预设填入两个可编辑平等组，用户确认日期后显式提交。结果使用后台返回的区间统计及共同收益分箱，条件曲线跨空区间断开。分布默认显示下界最接近零的已返回区间。区间、指标和图例切换只影响展示。

交易及诊断显示当前执行交付的有限明细、页范围和 FactReference。用户显式请求更多明细时，
使用此前成功提交的配置附加 trace 重新执行。新响应连同新执行身份整体替换旧结果。
交付范围为 Online Workspace。
