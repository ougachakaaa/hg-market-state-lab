# Historical Calendar Spread delivery scope and limitations

The [case](ARCHITECTURE.md) is implemented through Python, Statistics,
[Historical HTTP](../../../../ui_http/products/calendar_spread_relative_value/http-contract.md),
Web and [static Demo](../../../../ui_web/demo/CALENDAR_SPREAD.md). Current
operational limits are recorded in [Application](APPLICATION.md#operational-verification-limits).
Completed delivery records remain in Git history.

Historical metadata is not proven point-in-time. Sample filtering prevents
future observation leakage but does not establish that the underlying metadata
was known at the time. See [Relative Value](RELATIVE_VALUE.md) for analytical
limits and [DataSnapshot Product](../../../../data_snapshot/src/data_snapshot/products/futures_calendar_spread/ARCHITECTURE.md) for shared inputs and Daily.
