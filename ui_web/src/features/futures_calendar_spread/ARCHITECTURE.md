# Daily Data — Futures Calendar Spread Presentation authority

Online and Static Demo implement the shared single-day presentation and copy/export.
Online loads real-contract history and lets users select the day from the chart.

Inherits [Web boundaries](../../../ARCHITECTURE.md),
[Presentation architecture](../../../presentation-architecture.md) and the
[UI system](../../../ui-system.md). Business meaning belongs to the
[DataSnapshot Product](../../../../data_snapshot/src/data_snapshot/products/futures_calendar_spread/ARCHITECTURE.md).
Transport belongs to [Daily HTTP](../../../../ui_http/products/futures_calendar_spread/http-contract.md).

## Online history and day selection

Online uses the price-aware History and Daily GETs.

The independent Daily Data page stays at `/data/futures-calendar-spread`, titled
“股指期货跨期价差”. Put the history chart above the existing day presentation.
The user chooses a product explicitly and selects the displayed day from the
chart. There is no separate date picker or submit action for selecting a day.

Use `protectedRequest` with the generated OpenAPI contracts. Selecting a product
loads its full available history through the history GET. Cache successful responses
by `(product_code, price_basis)` for the page session and reuse hits.

| State | Initial value after loading a product | Changes |
| --- | --- | --- |
| `visibleTimeRange` | One calendar year ending on the latest selectable day, clamped to available history | Horizontal pan, zoom or the bottom range control |
| `selectedContract` | None | Clicking an observation selects its full contract code and trade date |
| `selectedTradeDate` | Latest selectable day | Clicking an observation or the plot's time position |
| `metric` | Annualized ratio | Switch to signed spread and back |
| `priceBasis` | settle | Open, Close, High, Low or Settle |
| `minDte` | 7 | Integer ≥1, with 1/3/7/14/30 shortcuts |
| `yAxisMode`, `yAxisRangeByMetric` | Auto for both metrics | Set a manual range or restore Auto |
| `colorMode` | contract | Switch between contract and Slot colors |

For a time-position click choose the nearest day with a filtered observation within the visible
range. On equal distance choose the earlier day. With no candidate keep the
selection. A time-position click preserves the selected contract. Hover only
shows details. Moving the viewport preserves the selected date and contract.
Selections do not narrow the viewport. The metric switch changes neither the
viewport nor either selection.

Use the price-aware single-day GET with `(product_code, price_basis, trade_date)`,
including initial selection and explicit retry. On a price switch, reuse cached history
or load the full history once for that key. Preserve viewport, contract and date
where available. Intersect a partially overlapping viewport with the new history
and use its initial window if disjoint. If the selected date is absent from the new
basis's selectable dates, clear the Daily result and copy source and prompt for a
new date. Chart and Daily use the
same basis. Re-clicking the same date, highlighting, hovering, panning, zooming and
switching metrics need no request. History is requested for a product/basis cache miss
or explicit retry of a failed history load. There is no polling or automatic retry.

Show explicit loading, empty, partial coverage and error states. With no selectable
day leave date and contract unselected and skip daily loading. Change of product, basis
or date clears the old daily result and copy source. Preserve the chart and selections
through a daily failure. Cancel replaced or unmounted requests, and isolate late
responses by request identity. Clear page-session data on authentication closure.
Client cancellation does not terminate the server worker. Use the safe HTTP error
kind and reason for display. A missing cache is distinct from a contract defect or
service error. Never expose credentials, raw errors, paths or provider diagnostics.

## Chart and daily presentation

Use the existing Plotly stack and Dark Theme, with feature-owned chart projection.
The x-axis uses trade dates. Default to 年化基差比例（%） and offer 绝对基差（点）.
Plot server-provided values under [History](../../../../data_snapshot/src/data_snapshot/products/futures_calendar_spread/HISTORY.md).
Preserve their precision and finite extremes. Apply the shared
[formatting conventions](../../../PRESENTATION_FORMATTING.md) to labels and hover.
Break lines across confirmed CFFEX trading days with missing observations and gaps
between verified calendar intervals. Known closures between valid observations need
no break. The bottom range control can reach the full loaded range. Plotly tracks
its drag live and commits presentation bounds when the gesture ends.

Keep observations with `dte_days >= minDte` for both metrics. Break lines at removed
observations and restrict hits to visible filtered observations. Show a distinct empty
state when filtering removes all results. Changes preserve viewport, contract, date
and the full Daily result. DTE, Y-axis, color and metric controls issue no requests.

Automatic Y range uses effective observations in the current time window, with
stable padding for constant data and a stable default for empty windows. Manual
bounds must be finite with lower < upper. Use percentages for annualized ratio and
index points for absolute basis. Retain independent mode and ranges per metric, keep
manual bounds during pan, zoom and DTE filtering, and offer Auto restoration.
Clip observations visually without altering their values.

Draw the zero line and visible selected-date reference. Assign full contract codes
from `contract_codes` to a fixed Dark Theme palette, favoring distinction between
concurrent contracts. Maintain color across price, metric, viewport and filter changes.
Use line width and opacity for selection. Slot mode uses fixed M0/M1/Q1/Q2 colors
and a neutral null color. Each continuous segment takes the starting observation's
Slot; same-color runs may become Plotly traces. Keep contract identity and selection
throughout. Show the contract label on hover or selection without a per-contract legend.

Keep the six ordered calendar-spread pairs, four futures–spot rows, index reference
and all existing metrics, outcomes and disclosure. The selected contract may highlight
matching daily rows. Preserve all rows and complete exports. The frontend does not
resolve Slots, calculate DTE or derive financial values. Disclose the chosen basis and
actual fields. Explain that annualized price relationships do not measure returns.

Share the transport-free Presentation through `presentation.ts`
with [Static Demo](../../../demo/CALENDAR_SPREAD.md). Online loads via feature
controllers and Static Demo loads the admitted single-day Bundle. Use generated
OpenAPI and TypeScript for the wire schema.

Online puts the four export actions after the tables and reading notes.
Static Demo keeps the actions at the top of the result.

## Chinese presentation and index

All user-facing labels, controls, status/reason explanations and feature-owned
reading notes use Chinese. Product options retain IF/IH/IC/IM, with underlying names
as labels; these names never select prices. Label fields as 品种、查询日期、比较组合、
近端合约、远端合约、近端价格、远端价格、
价差（点）、年化点差（点 / 365 自然日）、年化价差比例（%）、期限差（自然日）、
近端剩余到期天数、到期阶段. Outcome/reason and dates remain in the complete response and exports. Slots retain M0/M1/Q1/Q2 identities.
Stage labels are 0–7 天、8–21 天、22 天及以上; machine values/boundaries remain
0_7, 8_21, 22_plus. Preserve every existing datum, six-pair order and all metrics;
column widths, wrapping, grouped headers and fixed columns may support readability.

Add an independent 标的指数参考 section with returned index identity, date, price
and Chinese availability/reason. Online labels follow the actual selected fields.
The Close presentation retains 收盘价 labels. Apply common number formatting.
Do not derive identity/price, calculate metrics, infer closure from the Futures day
or use earlier prices. Translate known state/reason codes using fixed labels;
reference errors remain visible alongside intact pairs. Explain unavailable/cache_incomplete
as 缓存尚不完整. Preserve the distinction between cache coverage and Source absence.

An omitted underlying_index displays 历史数据包未提供指数参考信息. Explicit null,
wrong identity/date or illegal state combinations fail contract validation. The public
validator accepts omission under the formal additive schema. Online adaptation additionally
requires the field. Both paths preserve validated payloads and all existing checks.
Translate fixed known source-context explanations for display while retaining raw strings
for export; unknown captured prose is preserved verbatim rather than silently discarded
or interpreted. Machine JSON keys, HTTP enums and result identity remain unchanged.

Four local actions and complete business column/context mappings are owned by
[Daily Export](EXPORT.md), inheriting [Daily Data Copy / Export](../../../data-copy-export.md).
Online and Demo reuse these builders through the same public Presentation.

## Independent period-to-spot rows

In one result area, render adjacent Ant Design tables labeled 跨期比较 (six existing pairs) and
期现比较 (M0/现货, M1/现货, Q1/现货, Q2/现货). The six-pair table orders columns:
比较组合, 近端合约, 远端合约, 近端价格, 远端价格, 价差（点）, 年化点差,
年化价差比例, 期限差（自然日）, 近端剩余到期天数, 到期阶段.
The period-to-spot table substitutes 期货合约/现货指数 and the corresponding price labels;
its final columns are 期货剩余期限（自然日） and 到期阶段, avoiding duplicated DTE.
Explain that calendar-spread annualization uses between-contract dates while
period-to-spot uses remaining contract life. Never calculate any of these values here.
Neither table shows last trading dates, outcome or reason columns. Missing metrics
show —, including expiry-day annualizations; numeric zero remains zero. Brief alerts
and a default-collapsed 数据说明 expose unavailable/excluded/error reasons per row.
An omitted collection renders no invented rows and states 历史数据包未提供期现比较结果.
Online adaptation requires both the collection and underlying_index. Demo accepts
formal historical omission. Complete JSON/CSV use [Export](EXPORT.md), never table rows.
