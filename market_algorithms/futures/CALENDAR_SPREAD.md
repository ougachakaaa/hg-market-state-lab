# Futures Calendar Spread

This contract owns the pure calculation published by [Market Algorithms](../ARCHITECTURE.md)
through `market_algorithms.futures`. The caller owns market fact selection,
same-date association, Slot resolution and trade-date lifecycle checks.

## Public Python API

`compute_calendar_spread(near_close, far_close, near_last_trade_date,
far_last_trade_date)` is the sole pure implementation of the three financial
metrics and their between-contract day difference under this contract.
It returns immutable named metrics with units and the definition version, or an
explicit validation/calculation failure. The caller owns trade-date lifecycle
checks and nonpositive-price exclusion before invoking this capability. The public
function also rejects illegal prices/dates/delta rather than trusting its caller.

The public signature accepts `near_close: int | float`, `far_close: int | float`,
`near_last_trade_date: date` and `far_last_trade_date: date`, returning
`CalendarSpreadResult`. Prices accept only exact built-in int/float types (no bool,
subclasses, Decimal or implicit string conversion), converted to finite positive
binary64. Conversion overflow is an input failure. Dates require exact
`datetime.date` values, excluding timestamps and subclasses; delta_days must be
positive. All inputs are validated before financial arithmetic.

`CalendarSpreadResult` and `CalendarSpreadMetric` are frozen, slotted dataclasses.
The result contains `signed_spread`, `annualized_point_spread` and
`annualized_spread_ratio` as named metric carriers, `delta_days: int` and
`definition_version`, fixed by computation to
`futures_calendar_spread_definition_v1`. Each metric retains `value: float`,
`metric_id` equal to its result field name, and the corresponding unit below.
No mutable containers or presentation rounding are introduced.

The facade exports `CalendarSpreadValidationError(ValueError)` for illegal input
and `CalendarSpreadCalculationError(ArithmeticError)` for valid-input numerical
failure. Callers distinguish these by exception type, without parsing messages.
Arithmetic exceptions retain their cause. Each executed intermediate and result
must be finite; a zero price ratio from underflow fails rather than reaching a
successful result. Evaluation follows the written operation order below,
without algebraic repair or partial success. The pure API performs no I/O and
requires neither trade_date nor near DTE; lifecycle checks belong to the caller.

## Same-day prices and formulas

```text
N = near_close
F = far_close
delta_days = (far_last_trade_date - near_last_trade_date).days

signed_spread = N - F
annualized_point_spread = signed_spread * 365 / delta_days
annualized_spread_ratio = 365 * ln(N / F) / delta_days
```

The caller supplies same-day Close values and actual last trading dates. Evaluate
the point calculation before the ratio calculation and check each executed
intermediate, including both numerators, the price ratio and its natural logarithm.
An underflowed zero ratio fails at the logarithm. Keep original finite values
without presentation rounding.

| Metric | Stored/sample unit | Meaning |
| --- | --- | --- |
| signed_spread | `index_points` | Near Close minus far Close |
| annualized_point_spread | `index_points_per_365_natural_days` | Point difference normalized to 365 natural days |
| annualized_spread_ratio | `decimal_ratio` | 365-natural-day normalized log price ratio |

Metric identity is retained separately from unit. Percent formatting of a decimal
ratio is presentation only; financial values and statistical coordinates remain
unrounded. Signed zero is numerical zero; no parity tolerance is defined.

With N=110, F=100 and delta_days=30, results are 10 points,
`10 * 365 / 30` normalized points and `365 * ln(1.1) / 30` decimal ratio.
N=90, F=100 produces negative values; equal positive prices produce zero for
all metrics. Tests must distinguish log from linear annualization and the
between-contract denominator from near DTE.
