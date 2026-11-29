# Annualized Basis Distribution Web feature

The baseline Histogram is delivered in the Online Workspace. This authority defines
the target behavior for Enhancement WP2.
Inherit the [frontend architecture](../../../ARCHITECTURE.md),
[Workspace navigation](../../../workspace.md) and
[formatting policy](../../../PRESENTATION_FORMATTING.md).
Consume the [HTTP contract](../../../../ui_http/products/annualized_basis_distribution/http-contract.md)
through generated OpenAPI types. The [Case](../../../../market_research_v2/studies/futures_basis/annualized_basis_distribution/ARCHITECTURE.md)
owns the financial and statistical meanings.

## Page and execution

- Load product metadata from the relative same-origin product endpoint on page entry.
  Use its product listing dates, price types, defaults and constraints. Refresh
  the dynamic dates on return to the active page and when the Beijing date rolls
  over. Use the latest successful metadata for validation. A metadata read
  performs no market-data preparation.
- Present Product, Price Type, Histogram/KDE, the active chart parameter in
  percentage points, and independently editable lower and upper tail exclusions
  in percent. Initialize the controls from the published defaults. Mode changes
  update the draft controls. Submit only the active mode
  parameter, and use explicit Execute to refresh the chart and statistics.
- Use an editable combinations table for name, Start Date, End Date, DTE bounds
  and visibility. Generate an ID on creation and retain it across edits and
  reordering. Allow duplicate names. The initial row and new rows display the
  product listing date, the proven default end date, Min DTE 4 and an empty Max DTE.
  A date marked as default is sent as null. Editing a date makes it manual.
  Clearing it restores the default. Product changes update default start dates and
  revalidate manual dates without overwriting them.
- If metadata cannot prove a default End Date, show its unavailable state by the
  control. Users may supply an explicit date, or execute with the missing bound so
  the Case can attempt bounded Calendar preparation. Display each resolved window
  and the Beijing date used for execution. If the resolved default differs from
  the displayed preview, show the update with the submitted result and refresh
  default previews. Preserve manual dates and subsequent draft edits.
- Validate the draft using Case metadata and the published parameter rules. Mark
  invalid fields and their reasons, and block submission of known invalid values.
  Apply group-specific backend errors to the returned stable IDs and field names.
  Show the observed DTE range from the matching submitted window as a nonblocking
  diagnostic, and label it as based on that result's market coverage. When a DTE
  bound exceeds the matching observed maximum, show a hint and allow execution.
- Execute explicitly through the same-origin research route. While pending, show
  that Calendar or historical coverage can be filled and prevent duplicate
  submission. Display each successful result with its submitted parameters and
  effective values as one snapshot. Show pending draft edits or failed retries
  without relabeling the earlier snapshot. Ignore stale responses after teardown.
  Visibility changes stay local and never trigger an execution.
- Present distinct feedback for Calendar and market coverage, unavailable upstream,
  input failures, capacity limits, invalid shared grid, busy execution, statistics
  failures and legal empty results. Show coverage and separate data quality
  exclusions from user-selected tail exclusions.

## Distribution charts

Follow the [Case Visualization Authority](../../../../market_research_v2/studies/futures_basis/annualized_basis_distribution/VISUALIZATION.md).
Within the selected mode, render successful visible combinations on one canvas with
a shared linear X axis labeled 年化基差率. Show 相对频率 on the Histogram Y axis
and 概率密度 on the KDE Y axis.

- Project Histogram bars from the supplied frequencies and raw interval edges, including
  zero-count bins. Use each interval's midpoint and width for Plotly bar geometry.
  Preserve the original bin index for sample drill-down and use raw edges for hover
  text with the Case's interval closure. Plot KDE as a numeric line on the supplied
  evaluation grid with the supplied density values. Show the Case's grid
  resolution notice when `kde_resolution_limited` is true.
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

## Descriptive statistics and sample detail

Display one statistics comparison table for the visible combinations. Match chart
names, colors and IDs. Use the supplied Count, Mean, Variance, Standard Deviation,
Min, Max and P5/P10/P25/P50/P75/P90/P95. Display Count as integer, ratio quantities
using the shared percentage policy, and Variance in ratio squared, labeled as such,
with six significant digits and scientific notation for small values. Rows with duplicate
names retain their stable IDs. Interval text may use additional precision under the
formatting authority. Read all statistical values from the result.

Provide a collapsible sample-detail region with a combination selector and local
pagination. Read the selected group's references into the shared observations
array. Support ascending and descending annualized-rate sort with identity as
the tie breaker, direct navigation to effective minimum and maximum observations,
and viewing retained, lower-excluded and upper-excluded samples. Show original,
excluded and effective counts and the actual percentages. Show the instrument,
dates, DTE, input prices and supplied basis calculations with their units.

Clicking a Histogram bar opens the detail region for its combination and original
bin index and shows the corresponding retained samples. KDE uses the combination
selector, sorting and details table. Details stay attached to the displayed result
and use its data without additional market or sample requests.

## Delivery acceptance

Verify formal Online Workspace navigation and deep links with real DataLake data.
Check initialization with proven metadata and with an unproven default end date.
Exercise weekend and holiday dates, Beijing midnight, manual dates on product
switch, explicit current date, and field feedback. Check all five price types,
editing combinations and bounds, both modes, width, bandwidth and independent
tail exclusions. Compare the chart, descriptive values and diagnostics after each
explicit execution. Verify sample pagination and sort, extremes, exclusion views,
and click-through to the exact Histogram bin. Exercise coverage, empty results,
statistics failures, resource limits, pending, retry and the previous result snapshot.
Extend the scoped browser acceptance entry and run it from repository root in WP2
with `node ui_web/tests/browser/annualized_basis_distribution_browser.mjs`.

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
