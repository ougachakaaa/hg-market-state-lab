# Annualized Basis Distribution Visualization Authority

本文件定义 [Case](ARCHITECTURE.md) 的分布图语义，适用于 Enhancement 的 Histogram 和 KDE。渲染、标签布局与交互由 [Web Feature](../../../../ui_web/src/features/annualized_basis_distribution/ARCHITECTURE.md) 定义。

## 坐标与零点

- 两种图以年化基差率为线性数值 X 轴。坐标使用原始 `decimal_ratio`，标签显示为百分数。负值为贴水，正值为升水。
- Histogram 使用各箱相对频率作为 Y 值。柱体横向覆盖原始分箱的左右边界。KDE 使用公共 evaluation grid 的原始坐标与对应概率密度。每种图使用自身的 Y 轴单位和刻度，同一画布内的组合共用坐标轴。
- 两种图都在真实 `x = 0` 处绘制贯穿绘图区的纵向参考线，清楚标为 `0%`，并通过颜色、线宽或线型与普通网格线区分。零点位置取自数值轴，包括零点恰好处于分箱边界的情况。

## 展示范围与统计边界

- 默认 X 轴覆盖本次执行结果的公共 Histogram 边界或 KDE 网格，以及数值零点。有效样本全部在零点一侧时，仍需保证默认视图可见零线。组合显示切换沿用同一执行结果的公共坐标范围。
- 默认按十个等距区间安排主刻度，通常显示十一处主刻度值。零点位于当前视图时优先标注 `0%`，包括它落在常规主刻度之间的情况。
- 零线、展示范围和刻度属于 Visualization。它们独立于有效样本、描述性统计、Histogram Bin Width、Bin Count 和边界，以及 KDE Bandwidth、evaluation grid 和密度。展示范围超出统计域的部分仅显示坐标和参考线，柱体和曲线保持统计结果提供的范围。
