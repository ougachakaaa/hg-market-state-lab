# Futures Basis Study

研究股指期货基差的统计性质、演化规律，以及基差与指数涨跌之间的关系。

## 研究目标

1. 研究如何提高基差端的收益。当前优先推进这一目标。
2. 研究基差是否对指数未来收益具有预测价值。

## Case

- [Annualized Basis Distribution](annualized_basis_distribution/ARCHITECTURE.md) 比较单一股指期货品种在多个日期和 DTE 窗口下的年化基差分布。已提供同步执行及 Online Workspace 入口。
- [Basis Conditional Forward Return & Attribution](conditional_forward_return/ARCHITECTURE.md) 以初始年化基差为介入条件，研究固定持有周期内的期货远期收益、Basis / Index 收益来源、可比基准增量与参数敏感性。单组研究提供同步执行与 Online Workspace 入口。参数组合执行按后续工作包交付。

## 初始研究方向

- **Basis Distribution**　直接基差及年化基差的分布。
- **Basis Convergence**　基差收敛速度及持有期间的基差变化。
- **Basis Calendar Effect**　基差的日历效应。
- **Basis & Index Return Relationship**　基差与指数涨跌的关系。
- **Basis Conditional Forward Return**　指定年化基差区间介入后的未来收益分布、收益来源与介入条件优势。由 Basis Conditional Forward Return & Attribution Case 承接。

这些方向用于选择后续研究问题。具体 Case、金融公式、研究参数、统计口径和结果 schema 随实际研究定义。
