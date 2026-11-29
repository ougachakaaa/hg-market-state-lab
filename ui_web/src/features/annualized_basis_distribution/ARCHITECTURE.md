# Annualized Basis Distribution Web feature

Status: delivered in the Online Workspace.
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

## Histogram and statistics

Use one canvas with the Research-defined axes 年化基差率 and 相对频率. Project the
result to the existing [Visualization V1 categorical bar/View](../../../VISUALIZATION.md)
contract and Plotly overlay renderer. For every successful series, emit the same ordered
category IDs derived from bin indices, including bins with zero counts. Bind these
categories to the shared interval labels and preserve exact raw bin identity even if
labels round alike. Use supplied frequencies as mark values and supplied boundaries
as label inputs. Lower and upper brackets follow the Case's IntervalCount closure.

Series use distinct colors and sufficient transparency for bars to remain visible
where they overlap. Use the stable combination ID as the binding identity and render
the name in the legend. Add renderer-only options for axis titles, legend names and
bar colors/opacity as needed. The feature controls visibility without modifying the
shared category domain, result, frequencies or statistical values. Render empty
states without fake bars. Plot the successful visible combinations on the same axes.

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
