# Basis Conditional Forward Return & Attribution in Online Workspace

This feature consumes the [HTTP contract](../../../../ui_http/products/conditional_forward_return/http-contract.md)
and follows the [Case visualization contract](../../../../market_research_v2/studies/futures_basis/conditional_forward_return/VISUALIZATION.md).
The Futures Basis study card and navigation open the same online-only route.

Metadata supplies products, listing dates, date defaults and input constraints. Basis is
entered in signed percentage points and the fixed horizon in CFFEX open days. The result
shows return, attribution, the Benchmark and its difference, plus expandable coverage,
both group compositions and a locally paginated contract-day trace.

The chart switches between futures return, Basis contribution and Index contribution.
It displays published Type 7 quantile points against the empirical quantile levels
0%, 5%, 25%, 50%, 75%, 95% and 100%, with a vertical zero reference. The two groups
share return units and a numeric axis. The chart plots point estimates without
interpolating between published quantiles. Series with unavailable statistics are omitted
and the corresponding group state is visible. Attribution and excess use percentage points.
