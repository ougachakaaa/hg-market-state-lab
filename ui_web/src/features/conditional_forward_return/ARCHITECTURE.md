# Basis Conditional Forward Return & Attribution in Online Workspace

This feature consumes the [HTTP contract](../../../../ui_http/products/conditional_forward_return/http-contract.md)
and follows the [Case visualization contract](../../../../market_research_v2/studies/futures_basis/conditional_forward_return/VISUALIZATION.md).
The Futures Basis study card and navigation open the same online-only route.

## Page and execution

Present 研究参数, 收益概览 with a factual summary, 收益分布, 描述性统计,
收益归因, and 样本质量与追溯 in that order. The final section starts collapsed
and retains coverage diagnostics, both group compositions and the locally paginated
contract-day trace. Use the existing Workspace layout, theme, Plotly and tables.

Use 条件介入 and 无条件介入基准 consistently. On first use, explain that they
share the same product, history, initial DTE, holding horizon and eligibility rules.
The benchmark omits only the annualized Basis interval filter.

Metadata supplies products, listing dates, date defaults and constraints. Enter
Basis in signed percentage points and the fixed horizon in CFFEX open days. Provide
one Histogram/KDE control for all three charts and the active Bin Width or Bandwidth
in percentage points, initialized from metadata. Keep chart settings and research
draft inputs separate.

- 执行研究 submits the current research draft with the active chart settings and
  displays a new successful result with its resolved settings.
- 应用图表设置 submits newly selected chart settings with the displayed result's
  effective product, entry dates, Basis bounds, DTE bounds and horizon. Use the
  resolved dates even when the original request used defaults. Retain unsaved form
  edits. Compare effective conditions, the complete ordered trace, both group
  results and excess with the displayed result before replacing its distribution.
  A changed comparison field means a new research execution is needed. Keep the
  displayed result and explain this state. Request failures also keep the displayed
  result. Distinguish pending or failed settings from applied settings and prevent
  overlapping submissions.

## Distribution and trace

Render all three distributions together using the
[Case chart semantics](../../../../market_research_v2/studies/futures_basis/conditional_forward_return/VISUALIZATION.md#收益分布).
Reuse the domain-neutral range, percent ticks and interval label behavior from
[Annualized Basis Distribution](../annualized_basis_distribution/ARCHITECTURE.md#distribution-charts)
through shared presentation helpers. Follow the
[formatting policy](../../../PRESENTATION_FORMATTING.md). TypeScript projects the
published samples, coordinates and plot payloads without recomputing statistics.

- Keep stable colors for the two groups across all dimensions and modes. Overlay
  numeric-width bars at the supplied edges with transparency and distinct outlines.
  Render KDE as lines on the numeric grid and show the resolution notice per chart.
  Hover shows interval and frequency for Histogram or return coordinate and density
  for KDE. Display group-specific empty and failure states alongside any usable series.
- Keep each chart's display domain and zoom stable when legend visibility changes.
  Reset restores its default domain and zero reference line. Chart visibility and
  descriptive dimension selection are local presentation actions.
- A Histogram bar opens the trace section filtered by its dimension, group and
  original bin index. Use the Case's `bin_index_by_trace` and `conditional_member`.
  Allow clearing the bin filter to restore the original trace. KDE
  uses the ordinary trace view with no grid-point selection.

## Statistics, summary and attribution

The statistics region has a dimension selector, defaulting to 综合收益. Use the
[Case display rules](../../../../market_research_v2/studies/futures_basis/conditional_forward_return/VISUALIZATION.md#描述性统计与样本信息)
for table rows, derived scalar comparisons, units and shared sample information.
Keep the separate attribution table on formal Case means and excess.

Generate up to four brief statements near the overview from the same response and
the same display formatting as the table:

- 收益水平 reports both groups' futures-return mean and median and the formal mean
  difference.
- 收益分布风险 compares population standard deviation, P5 and positive ratio for
  futures return. Describe standard deviation as dispersion of terminal returns
  and P5 as the lower-tail quantile of terminal returns.
- 收益来源 reports formal Basis, Index and combined increments in percentage
  points. When the component increments have opposite nonzero display signs,
  identify the positive contribution as raising and the negative contribution as
  dragging on the combined increment.
- 样本 reports the conditional retained contract-day count, distinct retained
  entry dates and both coverage rates with their denominators.

For a comparison, use the sign of the difference at the table's one-decimal
percentage-point display precision. Express a rounded zero as 显示精度下持平.
For a missing statistic, show the applicable unavailable comparison and keep
available facts. A singleton can contribute its observed descriptive values.
Use deterministic text and avoid significance, causal, effectiveness, optimality
or trading claims.
