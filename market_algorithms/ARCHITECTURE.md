# Market Algorithms module authority

`market_algorithms` owns reusable financial algorithms. Its independent Python API
accepts caller-prepared inputs, validates their algorithm-level contract and returns
deterministic results or typed failures. The module is stateless and depends only on
the Python standard library. Callers own acquisition, source completeness, orchestration,
research, strategy decisions, persistence and delivery. Business-independent numerical
statistics belong to [Market Statistics](../market_statistics/ARCHITECTURE.md).

The root Python project installs this module's source root. Consumers use the public
facade authorized by their own module authority.

| Capability | Public Python boundary | Contract |
| --- | --- | --- |
| Futures Calendar Spread | `market_algorithms.futures` | [Calendar Spread](futures/CALENDAR_SPREAD.md) |
| CFFEX equity-index futures Slot Resolution | `market_algorithms.futures` | [Futures Slot Resolution](futures/SLOT_RESOLUTION.md) |
