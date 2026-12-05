# Web Workspace navigation and layout authority

This specialized authority follows [application.md](application.md) and [ui-system.md](ui-system.md). It owns the application-level business areas, URL navigation and shell behavior. Feature-specific financial display and request semantics remain with the [feature catalog](FEATURES.md).

## Business areas and readiness

- **Strategy** groups one map entry per canonical Strategy node, in Graph order. Each entry uses the node title and ID.
- **Daily Data** exposes the implemented MO Option Chain, MO Premium Plane and Futures Calendar Spread pages for daily data inspection. It may consume published raw or derived products but never calculates their business values in React. Futures Basis Data Product integration is future work.
- **Research V2** exposes the Online-only research landing, Futures Basis studies and Equity Index Options → Option Trade Return.
- **Backtesting** exposes the implemented W2 Futures Roll Long consumer. The [feature authority](src/features/backtesting/ARCHITECTURE.md) owns the four-field form, advisory preflight, explicit submit, Run polling/restoration and result rendering. Strategy, execution and financial semantics remain with the [W2 case](../market_backtesting/cases/futures_roll_long/ARCHITECTURE.md). React only renders producer-owned results; manual integrated verification enters
[case Evidence](../market_backtesting/cases/futures_roll_long/EVIDENCE.md#explicit-integrated-verification).

An online descriptor may be shown as discoverable after its online read consumer is implemented; this does not claim Web execution or live provider readiness. An online execution surface may be shown as available only after its actual consumer and backend are implemented. No false execution controls or mock results are part of Production pages. Static Demo presents formal FastAPI HTTP business results after Bundle admission under the [Demo authority](demo/ARCHITECTURE.md). Controlled synthetic fixtures belong only to tests. The Bundle runtime and release pipeline are implemented; each publication requires the [Release Runbook](demo/release/RUNBOOK.md) gates and online acceptance.

## URLs and shell

| Path | Surface |
| --- | --- |
| `/` | Authentication gate, then redirect to the default Strategy URL |
| `/roadmap` | Compatibility alias for the default Strategy |
| `/roadmap/:strategyId` | Read-only Strategy Research Map for the selected Strategy |
| `/data` | Daily Data landing |
| `/data/mo-option-chain` | MO Option Chain |
| `/data/mo-premium-plane` | MO Premium Plane |
| `/data/futures-calendar-spread` | Futures Calendar Spread (Online and Static Demo) |
| `/research/v2` | Research overview |
| `/research/v2/futures-basis` | Futures Basis Study |
| `/research/v2/futures-basis/annualized-basis-distribution` | Annualized Basis Distribution Case |
| `/research/v2/futures-basis/conditional-forward-return` | Basis Conditional Forward Return & Attribution Case |
| `/research/v2/equity-index-options/trade-return` | Option Trade Return Case |
| `/backtesting` | Backtesting Overview |
| `/backtesting/futures-roll-long?run_id=<opaque>` | Futures Roll Long; query identity restores the immutable server Run |

Local opens the requested Online Workspace route after mode discovery. Authenticated deployments show the login gate to anonymous visitors, including on deep links. At the root both modes open the first Strategy in Graph order. The legacy alias and unknown Strategy IDs resolve to that canonical Strategy URL. Authenticated refresh preserves known deep links. Browser back/forward and direct reload select the same surface. Unknown routes resolve to the default Strategy after the access gate opens. Logging out or a protected-request 401 unmounts all business content and isolates old requests, according to [application authentication](application.md#5-application-authentication).

The shell uses a collapsible sidebar for the four groups and implemented child pages, a header with breadcrumb and composition-supplied identity/actions, and a responsive content region. Local supplies 「本地模式」 and authenticated deployments supply user/logout; Demo supplies anonymous disclosure describing the actual formal HTTP capture and provenance limitations without Auth controls. Daily Data and Backtesting each have an overview destination. Area headings expand and collapse, and visible routes select the corresponding leaf. The Strategy breadcrumb shows the group and selected node title. The URL supplies the Strategy selection, and node selection belongs to the map feature. Navigation opens the containing groups, and collapsing the sidebar keeps overview and child pages accessible.

The header breadcrumb identifies the area and current page, linking the parent when it has an overview. It does not repeat a separate page title; the content surface owns its primary heading. The shell only chooses page entrypoints; feature local state, requests, DTOs, charts and financial semantics stay inside each feature. The dark, near-black visual system uses Ant Design Dark Algorithm and shared tokens; Plotly remains the analytical chart renderer. Layout CSS is limited to concerns that Ant Design primitives cannot express cleanly.

## Market Research V2 navigation

Online 一级导航按「日常数据」「研究 V2」「回测」「策略」排列。Static Demo 的一级导航为「日常数据」「回测」「策略」，由共享路由约束验证 Strategy Map 的 workspace references。

```text
研究 V2
  ├── 研究总览                    /research/v2
  ├── Futures Basis
  │   ├── Study 导览              /research/v2/futures-basis
  │   ├── Annualized Basis Distribution
                                  /research/v2/futures-basis/annualized-basis-distribution
  │   └── Basis Conditional Forward Return & Attribution
                                  /research/v2/futures-basis/conditional-forward-return
  └── Equity Index Options
      └── Option Trade Return     /research/v2/equity-index-options/trade-return
```

导览和 Study 使用现有卡片交互。面包屑链接到有独立页面的上级，侧栏打开所属层级并选中当前页。适用现行登录门控、深链接、重载和浏览器历史规则。交互与展示见 [年化基差研究](src/features/annualized_basis_distribution/ARCHITECTURE.md) 和 [期权交易收益研究](src/features/option_trade_return/ARCHITECTURE.md)。

## Production Run navigation identity

Run navigation memory belongs to one browser tab and one online frontend
Workspace lifecycle. Leaving a Run page through application navigation remembers only
its opaque, nonempty `run_id`, unchanged, for `/backtesting/futures-roll-long`. Read the live URL when leaving, including identity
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

Auth and server Run query behavior apply to Production. Static uses the same fixed pages and Graph-derived Strategy routes under `/hg-market-state-lab/`. Default, unknown and legacy hash routes resolve to `#/roadmap/:strategyId` for the first Strategy. Its local navigation, deep reload, history and breadcrumb hrefs never escape that base. It neither restores server `run_id` nor calls the `/api` gateway. The [Demo authority](demo/ARCHITECTURE.md) owns this static specialization; Production keeps pathname/history routing and authenticated deep links.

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

Static pages and Graph-derived Strategy routes use five registered business-result
Bundles. The map and overview pages use no Bundle. Backtesting M1 and Q1 are
independent Results on one page. Daily Calendar Spread is available in both
runtimes. Capture and formal field omission follow the [Daily integration](demo/CALENDAR_SPREAD.md).
Research V2 is Online-only. [Bundle authority](demo/BUNDLES.md) owns static capture identities.
