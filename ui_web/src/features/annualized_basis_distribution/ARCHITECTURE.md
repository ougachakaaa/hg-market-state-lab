# Annualized Basis Distribution Web feature

The baseline Histogram is delivered in the Online Workspace. The distribution chart
rules below define the Histogram and KDE behavior for Enhancement WP2.
Inherit the [frontend architecture](../../../ARCHITECTURE.md),
[Workspace navigation](../../../workspace.md) and
[formatting policy](../../../PRESENTATION_FORMATTING.md).
Consume the [HTTP contract](../../../../ui_http/products/annualized_basis_distribution/http-contract.md)
through generated OpenAPI types. The [Case](../../../../market_research_v2/studies/futures_basis/annualized_basis_distribution/ARCHITECTURE.md)
owns the financial and statistical meanings.

## Page and execution

- Present Product, Price Type and Histogram Bin Width in one parameter area. Width input is in percentage points. Start with IM, Close and 1 percentage point, with one visible combination using blank dates, Min DTE 4 and blank Max DTE.
- Use a compact editable combination table for name, Start Date, End Date, Min DTE, Max DTE and visibility. Allow add, edit and delete. Generate stable IDs on creation. Duplicated names are allowed. Visibility stays local and never appears in the request. An empty list can be edited but cannot be submitted.
- Explicit execution submits the current parameters through the relative same-origin `/api/research` route. While waiting, display that historical gaps can be filled and prevent duplicate submission. A successful result and its submitted parameters are one display snapshot. If the draft changes, retain the submitted parameters with the result until a later successful execution. On request failure, show the error and manual retry, and label any displayed earlier result with its submitted parameters. Ignore stale responses after teardown through the existing workspace request lifecycle. Navigation and visibility changes do not initiate execution.
- Show actual coverage and data-quality diagnostics. Present legal empty groups and individual statistics failures alongside successful groups. Show distinct feedback for incomplete coverage, unavailable data, invalid width and an already executing request. The page receives no DTO or presentation state from sibling features.

## Distribution charts

Follow the [Case Visualization Authority](../../../../market_research_v2/studies/futures_basis/annualized_basis_distribution/VISUALIZATION.md).
Within the selected mode, render successful visible combinations on one canvas with
a shared linear X axis labeled 年化基差率. Show 相对频率 on the Histogram Y axis
and 概率密度 on the KDE Y axis.

- Project Histogram bars from the supplied frequencies and raw interval edges, including
  zero-count bins. Use each interval's midpoint and width for Plotly bar geometry.
  Preserve the original bin index for sample drill-down and use raw edges for hover
  text with the Case's interval closure. Plot KDE as a numeric line on the supplied
  evaluation grid with the supplied density values.
- Use stable combination IDs as series identities and names as legend labels. Give
  series distinct colors and use transparency for overlapping bars. Show the existing
  empty states when there are no drawable visible combinations.
- Initialize the X range from the full execution result's shared Histogram boundaries
  or KDE grid, extended to include zero. Use display padding if necessary to keep a
  zero line at the edge legible. A new successful execution supplies the new default
  range. Hiding or restoring combinations preserves the result's shared range and the
  current zoom when the chart is shown. Visibility changes stay local.
- Use Plotly's axis and reference-line capabilities to draw one full-height line at
  numeric `x = 0` with a style distinct from ordinary grid lines. Build eleven major
  tick candidates at equal intervals over the visible range. Add `0%` as an explicit
  label when zero is in range and reuse the zero tick if it is already a candidate.
  Select percentage precision for the visible tick spacing. Omit labels that collide
  with `0%` first, then thin the other labels as needed for the plot width. Recompute
  ticks when the range or plot size changes. Explicit zoom may pan or zoom away from
  zero. Reset restores the default range, ticks and zero line.

### WP1 Reconciliation

The baseline [categorical bar/View](../../../VISUALIZATION.md) assigns positions to
bin categories. It cannot express the required continuous axis, including zero on a
bin boundary. WP2 replaces that projection for this Feature with numeric-width
Plotly bars and a numeric line for KDE. Numeric bar geometry and axis options stay
in frontend rendering. The Feature supplies the business axis, range, labels and
reference value. Any shared renderer addition exposes only generic capabilities.
The axis requirements introduce no fields in serialized Visualization, HTTP or
Statistics contracts.

## Descriptive statistics

Display one statistics comparison table for the visible combinations. Match chart
names, colors and IDs. Use the supplied Count, Mean, Variance, Standard Deviation,
Min, Max and P5/P10/P25/P50/P75/P90/P95. Display Count as integer, ratio quantities
using the shared percentage policy, and Variance in ratio squared, labeled as such,
with six significant digits and scientific notation for small values. Rows with duplicate
names retain their stable IDs. Interval text may use additional precision under the
formatting authority. Presentation never re-bins or recalculates the result.

## Delivery acceptance

Verify formal Online Workspace navigation and deep links, all five prices, and
typing dates, DTE bounds and widths. Exercise overlapping real-data combinations
and verify the chart and table change after execution. Verify display switches
affect both regions without submitting a request. Verify that a width-only edit
changes bins while preserving descriptive statistics. Exercise the distinct empty,
statistics-failure, pending, retry and coverage feedback paths. Run the real-data
browser acceptance from the repository root with
`node ui_web/tests/browser/annualized_basis_distribution_browser.mjs`.

### Enhancement WP2 axis acceptance

- Check both modes for one distinct `0%` reference line at actual numeric zero.
  Include a Histogram with zero on a bin boundary between adjacent bars, a range where
  zero is outside the regular tick positions, and all-positive and all-negative
  effective samples. Compare the rendered bar edges and line coordinates with the
  original result values.
- Verify the eleven default tick candidates, readable percentage labels, zero label
  priority on narrow charts, and tick updates after zoom and reset. Verify multiple
  combinations share the axes and line. Exercise adding and removing combinations
  followed by execution, plus hiding and restoring combinations without a request.
- Execute changes to Bin Width, Bandwidth and tail trimming and check the axis against
  each new result. For a fixed result, verify range, tick, zoom and visibility changes
  leave effective samples, descriptive statistics, Histogram boundaries and frequencies,
  and KDE grid and densities identical. Include these cases in the formal Web UI acceptance.
