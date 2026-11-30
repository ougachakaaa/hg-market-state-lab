# Web Workspace navigation and layout authority

This specialized authority follows [application.md](application.md) and [ui-system.md](ui-system.md). It owns the application-level business areas, URL navigation and shell behavior. Feature-specific financial display and request semantics remain with the [feature catalog](FEATURES.md).

## Business areas and readiness

- **Strategy** groups one map entry per canonical Strategy node, in Graph order. Each entry uses the node title and ID.
- **Daily Data** exposes the implemented MO Option Chain, MO Premium Plane and Futures Calendar Spread pages for daily data inspection. It may consume published raw or derived products but never calculates their business values in React. Futures Basis Data Product integration is future work.
- **Research** opens on Research Overview, its topic-oriented discovery surface. The overview presents Research Studies as user-facing cards; completion means an independent Web page exists, not backend or provider readiness. Implemented study pages appear directly under Research without methodology categories; studies without a Web page appear only in the overview. Research Explorer is a secondary technical reader for existing Publications, evidence and views; it does not execute Research or imply that every topic has a publication. Futures Basis Online Research provides an online execution page at `/research/futures-basis`. R01-A offline report remains independently readable when generated locally.
- **Backtesting** exposes the implemented W2 Futures Roll Long consumer. The [feature authority](src/features/backtesting/ARCHITECTURE.md) owns the four-field form, advisory preflight, explicit submit, Run polling/restoration and result rendering. Strategy, execution and financial semantics remain with the [W2 case](../market_backtesting/cases/futures_roll_long/ARCHITECTURE.md). React only renders producer-owned results; manual integrated verification enters
[case Evidence](../market_backtesting/cases/futures_roll_long/EVIDENCE.md#explicit-integrated-verification).

An online descriptor may be shown as discoverable after its online read consumer is implemented; this does not claim Web execution or live provider readiness. An online execution surface may be shown as available only after its actual consumer and backend are implemented. No false execution controls or mock results are part of Production pages. Static Demo presents formal FastAPI HTTP business results after Bundle admission under the [Demo authority](demo/ARCHITECTURE.md). Controlled synthetic fixtures belong only to tests. The Bundle runtime and release pipeline are implemented; each publication requires the [Release Runbook](demo/release/RUNBOOK.md) gates and online acceptance.

## URLs and shell

| Path | Surface |
| --- | --- |
| `/` | Authentication gate, then redirect to the default Strategy URL |
| `/roadmap` | Compatibility alias for the default Strategy |
| `/roadmap/:strategyId` | Read-only Strategy Research Map for the selected Strategy |
| `/research` | Read-only Research Overview |
| `/research/publications` | Research Explorer |
| `/research/futures-basis?run_id=<opaque>` | Futures Basis Research; query identity restores server state |
| `/data` | Daily Data landing |
| `/data/mo-option-chain` | MO Option Chain |
| `/data/mo-premium-plane` | MO Premium Plane |
| `/data/futures-calendar-spread` | Futures Calendar Spread (WP7: both runtimes) |
| `/research/calendar-spread-relative-value` | Calendar Spread Historical Relative Value (WP7: both runtimes) |
| `/backtesting` | Backtesting Overview |
| `/backtesting/futures-roll-long?run_id=<opaque>` | Futures Roll Long; query identity restores the immutable server Run |

Local opens the requested Online Workspace route after mode discovery. Authenticated deployments show the login gate to anonymous visitors, including on deep links. At the root both modes open the first Strategy in Graph order. The legacy alias and unknown Strategy IDs resolve to that canonical Strategy URL. Authenticated refresh preserves known deep links. Browser back/forward and direct reload select the same surface. Unknown routes resolve to the default Strategy after the access gate opens. Logging out or a protected-request 401 unmounts all business content and isolates old requests, according to [application authentication](application.md#5-application-authentication-g3-implemented).

The shell uses a collapsible sidebar for the four groups and implemented child pages, a header with breadcrumb and composition-supplied identity/actions, and a responsive content region. Local supplies 「本地模式」 and authenticated deployments supply user/logout; Demo supplies anonymous disclosure describing the actual formal HTTP capture and provenance limitations without Auth controls. Research, Daily Data and Backtesting each have one overview destination within their navigation group; area headings only expand/collapse and category labels do not navigate. Visible routes select their corresponding leaf. The first group is Strategy, followed by Daily Data, Research and Backtesting. The Strategy breadcrumb shows the group and selected node title. The URL supplies the Strategy selection, and node selection belongs to the map feature. Research shows only Research Overview and implemented study pages directly. Sidebar visibility is independent of route registration: Research Explorer remains in the canonical route inventory at `/research/publications` but is hidden from the sidebar in both runtimes. The overview contains only its heading, Study cards, completion states, available study navigation and minimal footer disclosure. Explorer has no visible navigation entry in this release. All three overviews share AppstoreOutlined; visible instance pages share FileTextOutlined. Area icons remain distinct. At Explorer, the Research group opens and the breadcrumb identifies Explorer; no unrelated visible leaf is selected. Direct access, reload and browser history remain supported. Navigation opens its containing group, and collapsing the sidebar must keep every overview and child page accessible. Separate overview buttons outside the menu are not additional navigation entries.

The header breadcrumb identifies the area and current page, linking the parent when it has an overview. It does not repeat a separate page title; the content surface owns its primary heading. The shell only chooses page entrypoints; feature local state, requests, DTOs, charts and financial semantics stay inside each feature. The dark, near-black visual system uses Ant Design Dark Algorithm and shared tokens; Plotly remains the analytical chart renderer. Layout CSS is limited to concerns that Ant Design primitives cannot express cleanly.

`/research/publications` is both a browser page URL and the published backend GET path. Browser API requests therefore use same-origin `/api/research/publications...`; development and deployment gateways strip `/api` before forwarding to the unchanged backend. The published HTTP/OpenAPI path stays `/research/publications...`. The gateway must serve HTML for direct page navigation and forward the `/api` path with Cookie and query intact. This is a deployment prerequisite, not a new HTTP product.

## Market Research V2 navigation

Online Workspace 的 Research 区内提供 Market Research V2 子入口。
从 `/research/v2` 进入 V2 导览，经 `/research/v2/futures-basis` 进入 Futures Basis
Study，再打开 `/research/v2/futures-basis/annualized-basis-distribution`。导览和 Study
使用现有 overview/card 交互，面包屑链接到各上级，侧栏打开所属层级并选中当前页。
适用现行 Online Workspace 路径、登录门控、直接访问、重载和浏览器历史规则。
年化基差研究的交互与展示由 [Web feature](src/features/annualized_basis_distribution/ARCHITECTURE.md) 定义。此链路只用于 Online Workspace。

### Market Research V1 硬退役目标

WP2 切换后，Online 一级导航按「日常数据」「研究 V2」「回测」「策略」排列。「研究 V2」拥有现有三条 Online 路径，侧栏结构为：

```text
研究 V2
  ├── 研究总览                    /research/v2
  └── Futures Basis              /research/v2/futures-basis
      └── Annualized Basis Distribution
                                  /research/v2/futures-basis/annualized-basis-distribution
```

Futures Basis Study 页面保留现有导览入口。面包屑、侧栏选中与展开状态、登录门控、深链接、重载和浏览器历史沿用现有规则。Static Demo 的一级导航为「日常数据」「回测」「策略」，仍由共享路由约束验证 Strategy Map 的 workspace references。

`/research`、`/research/futures-basis`、`/research/calendar-spread-relative-value` 和隐藏的 `/research/publications` 在切换后从路由 inventory 移除，由现有 unknown-route handling 统一处理。`research_catalog`、`research_explorer`、`futures_basis_research`、`calendar_spread_relative_value` 的菜单、页面、客户端和生成契约随 WP2 整体退役。上方现行导航和下方 Run identity 规则在切换前仍适用。

## Production Run navigation identity

Run navigation memory belongs to one browser tab and one online frontend
Workspace lifecycle. Leaving a Run page through application navigation remembers only
its opaque, nonempty `run_id`, unchanged, separately for `/research/futures-basis` and
`/backtesting/futures-roll-long`. Read the live URL when leaving, including identity
written by an accepted submission since the last application render. An absent or
empty identity clears that route's previous memory. No other route participates.

Ordinary application navigation back to a Run page restores its remembered identity
into the destination URL. Clicking the current page preserves its complete URL and
does not add history. Explicit deep links, reload and browser Back/Forward instead
use their original URL as authoritative, including a URL without `run_id`; memory
must never rewrite them or substitute another route's identity. Existing legacy URL
normalization remains in force. Run IDs are navigation parameters, not cached results
or frontend interpretations of Run status.

Memory is destroyed when the online Workspace ends, including logout or a
protected-request 401, and is discarded before any later Workspace opens. Full reload, tab
closure and application termination also discard it. No LocalStorage, SessionStorage,
IndexedDB, DTOs, market data, tokens or credentials are retained by navigation.
Server Run lifetime is independent; refresh with an explicit ID uses existing GET
restoration and does not restore unsubmitted form state.

Navigation restoration never creates or resubmits a Run. Features continue to own
GET/POST, polling, validation, cancellation and result presentation. WP-01 retains
navigation identity; WP-02 retains the first-visited Production Backtesting
page instance with React Activity, within the online Workspace only. Other pages
retain conditional mounting and Static Demo does not participate. Application owns
visibility and instance lifetime; the feature owns its form, Run, Result and chart state.
A validated completed Result with matching identity is reused without Run/Result GET.
Hidden pages stop reads and polling; unfinished reads resume against the backend on return.
Read errors retain manual retry. Unconfirmed POSTs are aborted without replay and show
unknown-outcome feedback on return. Workspace teardown destroys retained state.
Retention keeps state only for the matching identity: an explicit
different URL identity must be recognized by the feature and must hide obsolete
results before restoring the selected Run.

## Static routing specialization

Auth and server Run query behavior apply to Production. Static uses the same fixed pages and Graph-derived Strategy routes under `/hg-market-state-lab/`. Default, unknown and legacy hash routes resolve to `#/roadmap/:strategyId` for the first Strategy. Its local navigation, deep reload, history and breadcrumb hrefs never escape that base. It neither restores server `run_id` nor calls the `/api` gateway. Report section navigation must coexist with routing. The [Demo authority](demo/ARCHITECTURE.md) owns this static specialization; Production keeps pathname/history routing and authenticated deep links.

## Overview completion and Backtesting navigation

All overview cards show Web page availability with 已完成 in the theme success text
color or 未完成 in secondary gray text. Text remains explicit. This is independent
of cache readiness, Run lifecycle and scientific result status.
Backtesting is a collapsible area with 回测总览 and 期货展期做多回测 as children.
The overview contains one completed card for the implemented case, its concise purpose
and explicit 查看回测 action. It mounts no execution controller and creates no requests.
Production legacy `/backtesting` URLs containing a `run_id` query key redirect with
history replace to `/backtesting/futures-roll-long`, preserving query and fragment.
Bare `/backtesting` opens the overview. Login and history follow the same normalization.

## Route and Bundle identities

Fixed page identities and Graph-derived Strategy identities are independent of the nine registered business-result Bundles. The map and overview pages create no additional Bundle. Research Explorer remains directly accessible through its hash route with its Publications Bundle retained. Backtesting M1/Q1 remain two independent Results on the same instance page. Bundle identity is owned by [Bundle authority](demo/BUNDLES.md). The retained StaticWorkspace exhaustively composes fixed pages and the Strategy route family using shared formal Presentation. DDB-04 owns admitted Bundle adapters and the official runtime/build.

## WP6 transition (historical; Static extended by WP7 below)

WP6 registers `/data/futures-calendar-spread` and
`/research/calendar-spread-relative-value` as independent authenticated Production
surfaces. Production overviews mark only Web delivery complete. Shared route metadata
explicitly distinguishes Production-only pages; Static keeps its eight admitted pages
and seven Bundles until WP7, including unknown-hash fallback for these new paths.

Daily fetches `/api/data/futures-calendar-spread`; gateways must strip `/api`, preserve
Cookie/query/status/body, and keep browser `/data/*` HTML navigation on SPA fallback.
Research uses the existing `/api/research` gateway. No actual Production Nginx site
configuration is tracked here, so local acceptance does not verify deployed routing.

## WP7 admitted Static Calendar Spread

The two Calendar Spread pages now participate in both runtimes. WP7 acceptance
covered the nine registered Bundles and the ten hash routes present at that time.
Sidebar and both overviews expose the admitted pages. Static composition uses the
WP6 public Presentations after feature validation, with fixed captured product/date
or history window and source disclosure. It mounts no Production query controller.
The eight existing static routes remain present. Capture and static consumption follow
[Calendar Spread integration](demo/CALENDAR_SPREAD.md); this does not publish Pages.
