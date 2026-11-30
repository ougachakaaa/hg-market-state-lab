# ui_http HTTP Product Catalog

本文件是 `ui_http` 的 HTTP authority 导航 catalog，不定义 endpoint、DTO、业务语义或实现状态。先阅读 [ARCHITECTURE.md](ARCHITECTURE.md) 确认 transport ownership，再进入当前任务需要的 specialized contract。

| HTTP product | Owning business module | Canonical HTTP contract |
| --- | --- | --- |
| MO Option Chain | `data_snapshot` | [HTTP contract](products/mo_option_chain/http-contract.md) |
| Descriptive Research | `market_research` | [HTTP contract](products/research/http-contract.md) |
| Online Futures Basis Research | `market_research` | [HTTP contract](products/futures_basis_research/http-contract.md) |
| Annualized Basis Distribution | `market_research_v2` | [HTTP contract](products/annualized_basis_distribution/http-contract.md) |
| Futures Roll Backtesting | `market_backtesting` | [HTTP contract](products/backtesting/http-contract.md) |
| Research Publication | `market_research` | [HTTP contract](products/research_publication/http-contract.md) |
| Daily Data — Futures Calendar Spread | `data_snapshot` | [HTTP contract](products/futures_calendar_spread/http-contract.md) |
| Research — Calendar Spread Historical Relative Value | `market_research` | [HTTP contract](products/calendar_spread_relative_value/http-contract.md) |
| MO Premium Plane | `data_snapshot` | [HTTP contract](products/mo_option_premium/http-contract.md) |

Owning business module 定义 query/result 与 classified semantic failures；本 catalog 只导航 HTTP transport authority，不创建 repository product catalog、shared DTO schema 或通用 API framework。

所有产品的 HTTP access 前置条件共同遵循 [Authentication MVP V1](AUTHENTICATION.md)。公共 Auth endpoints、认证错误与 Cookie 生命周期只由该专题契约定义；产品错误表继续只拥有通过 access gate 后的产品响应。

## Market Research V1 硬退役目标

以上 catalog 适用于当前运行时。WP2 移除 `research`、`research_publication`、`futures_basis_research` 和 `calendar_spread_relative_value` 四个 Product 的 Router、Endpoint、DTO、runtime 初始化、异常映射、OpenAPI、生成入口以及共享组件中的专属配置。

目标 catalog 保留 Annualized Basis Distribution、Daily Data — Futures Calendar Spread、Futures Roll Backtesting、MO Option Chain 和 MO Premium Plane，并沿用当前 Auth 契约。Daily Calendar Spread Transport 继续提供现行 GET 与 POST 的请求校验、错误映射和资源约束，移除 Historical 专属路径、内部参数及限制。Daily 已发布的 DTO 枚举和所有保留产品的 HTTP Wire Contract 继续有效。
