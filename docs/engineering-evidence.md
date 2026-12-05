# Engineering evidence

The maintainer declares sole human project ownership from inception, Codex-generated
project code, and human direction of decisions and acceptance. Git records the
changes. Author metadata alone cannot establish how the maintainer and Codex
divided the work. The two examples below link maintainer decisions to current contracts,
implementations and tests.

## Calendar Spread: financial definition to Demo

**Problem.** Compare near and far contract prices consistently across Daily Data and Demo.

**Human decision and trade-off.** The [Pair-day contract](../data_snapshot/src/data_snapshot/products/futures_calendar_spread/PAIR_DAYS.md)
fixes six ordered Slot pairs. The [financial definition](../market_algorithms/futures/CALENDAR_SPREAD.md)
fixes the near-minus-far sign and three metrics. Annualization uses the contracts'
actual last-trading-date gap.

**Codex implementation.** The delivery can be inspected across these commits and current consumers:

| Delivery | Commit | Current evidence |
| --- | --- | --- |
| Pure financial calculation | [cb9f778](https://github.com/ougachakaaa/hg-market-state-lab/commit/cb9f778ae72cb5a331ea890b61bda99c8d8777d8) | [Market Algorithms implementation](../market_algorithms/src/market_algorithms/futures/calendar_spread.py) |
| Authenticated HTTP and generated-contract Web | [e18c52c](https://github.com/ougachakaaa/hg-market-state-lab/commit/e18c52c3dc4a494c0163665bd3c371561f2b7b1a), [29736db](https://github.com/ougachakaaa/hg-market-state-lab/commit/29736db8402c29c69ea740c4048ecb5cfa7a4954) | [Daily HTTP contract](../ui_http/products/futures_calendar_spread/http-contract.md), [Daily Web feature](../ui_web/src/features/futures_calendar_spread/ARCHITECTURE.md) |
| Formal HTTP capture and offline consumption | [10a2743](https://github.com/ougachakaaa/hg-market-state-lab/commit/10a2743119d20a60e7ea143e49abbc96670bb58d) | [Demo integration](../ui_web/demo/CALENDAR_SPREAD.md), [static composition](../ui_web/demo/runtime/StaticWorkspace.tsx) |

**Verification.** Current [financial tests](../market_algorithms/tests/test_futures_calendar_spread_financial.py)
check sign, units, logarithmic annualization and date spacing;
[HTTP tests](../ui_http/tests/test_calendar_spread_http.py) and
[static tests](../ui_web/demo/runtime/calendarSpread.test.tsx) cover Daily projection
and delivery. The [Demo integration](../ui_web/demo/CALENDAR_SPREAD.md) defines static
field omission and keeps the original capture bytes intact.

## Issue #13: preparation belongs to explicit execution

**Problem.** Legal incomplete caches forced users to prepare DataLake manually before
Calendar Spread execution. [Issue #13](https://github.com/ougachakaaa/hg-market-state-lab/issues/13)
records both the user feedback and the previous deliberate read-only contract.

**Human decision and trade-off.** Required-fact preparation moved into owning-case explicit
execution. [Inputs](../data_snapshot/src/data_snapshot/products/futures_calendar_spread/INPUTS.md)
preserve read-only queries, preflight and static consumers. Synchronous requests retain
bounded shared capacity rather than introducing a durable job framework. Cold requests
can take longer; classified failures remain visible and no unconditional retry is added.

**Codex implementation.** [98b6458](https://github.com/ougachakaaa/hg-market-state-lab/commit/98b6458ed11ca66f100008fff2b1730ee129d637)
changed authority first; [e465a05](https://github.com/ougachakaaa/hg-market-state-lab/commit/e465a050fd57e92cf7f05695db8e76c08198bc88)
implemented the sequence now owned by [DataSnapshot preparation](../data_snapshot/src/data_snapshot/products/futures_calendar_spread/preparation.py):
validate Export → at most one Ensure per incomplete dependency → validate final Export.
[010815f](https://github.com/ougachakaaa/hg-market-state-lab/commit/010815fedb689b04c0e673765675afd6699647d5)
connected explicit HTTP/Web submission and safe reason-specific feedback while preserving
successful result identities and financial/statistical definitions.

**Verification.** The [preparation acceptance tests](../ui_http/tests/test_calendar_spread_preparation_acceptance.py),
added in [0782c34](https://github.com/ougachakaaa/hg-market-state-lab/commit/0782c3440deeb3f8af24fe4750bea3b809453ed6),
exercise formal submission with real services/SQLite and controlled Source inputs.
HTTP tests cover cancellation retaining worker capacity. The [issue closure](https://github.com/ougachakaaa/hg-market-state-lab/issues/13#issuecomment-6915917819)
records the bounded integration evidence and its verification limits.

**Outcome and limits.** Explicit Daily execution prepares missing facts
through public Dataset services. GET and static display remain read-only.
