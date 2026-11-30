# Market Statistics V1

Pure Python numerical API with NumPy as its implementation dependency. Install from
the repository root with `poetry install`; use the root Poetry environment. The
[module authority](ARCHITECTURE.md) routes to the public and method contracts.

```python
from market_statistics import NumericSample, QuantileSpec, compute

result = compute(
    NumericSample(values=[3, 1, 1, 9], unit="points"),
    QuantileSpec(points=[0, .25, .5, .75, 1]),
)
assert result.points_and_values == ((0, 1), (.25, 1), (.5, 2), (.75, 4.5), (1, 9))
assert result.sample_count == 4
assert result.unit == "points"
```

```python
from market_statistics import IntervalCountSpec, NumericSample, compute

result = compute(
    NumericSample(values=[-1, 0, 1, 1, 2, 3], unit="points"),
    IntervalCountSpec(edges=[0, 1, 2], unit="points"),
)
assert [bin_.count for bin_ in result.bins] == [1, 3]
assert result.underflow_count == result.overflow_count == 1
assert result.sample_count == 6
assert [bin_.frequency for bin_ in result.bins] == [1 / 6, 3 / 6]
assert result.underflow_frequency == result.overflow_frequency == 1 / 6
```

Population variance and standard deviation use `PopulationVarianceSpec()` with the
same facade. For `NumericSample([1, 1, 4], "points")`, the result has variance 2
(in points squared) and standard deviation √2 (in points). See the
[method contract](POPULATION_VARIANCE.md).

These examples also run independently as
`poetry run pytest market_statistics/tests/test_public_api.py::test_quantile_example -q`
and
`poetry run pytest market_statistics/tests/test_public_api.py::test_interval_count_example -q`.

Samples and specs validate on construction, copy coordinates into immutable binary64
tuples and preserve opaque units exactly. `validate_spec` performs sample-free preflight;
`compute` revalidates sample, spec and compatibility in that order. Results contain
immutable Python values. Invalid requests raise `InvalidSample` or
`InvalidStatisticalSpec`; numerical failures raise `CalculationFailure` with `method`,
`reason` and an original cause where available. All belong to `StatisticalFailure`.

The original STAT-IMP-01 evidence below used NumPy 2.5.3 on Python 3.13. Quantile's frozen binary64 adaptation
is explained in [BACKEND.md](BACKEND.md); the statistical contracts are unchanged.
The original deterministic suite covered public legality, both V1 methods, backend failure injection,
isolated installed imports and architecture boundaries. Research Converter, result
association and Job / Batch Executor remain outside this implementation; prior blocked
live-data acceptance remains unchanged.

## Verification

From the repository root, run `poetry run pytest market_statistics/tests -q` for
the numerical contract tests. The architecture checks are manual diagnostics
under the [repository verification policy](../AGENTS.md#verification-policy-user-decision-2026-11-14).

## Mean

[Mean](MEAN.md) adds `MeanSpec` and `MeanResult` to the public unions without changing
Quantile or IntervalCount. `compute(NumericSample([1, 3], "u"), MeanSpec())` returns
`MeanResult(value=2.0, sample_count=2, unit="u")`. NumPy float64 accumulation may
fail on intermediate overflow even when a mathematical average is finite.
Numerical conformance and injected backend failures: `tests/test_mean.py`.

## Empirical Percentile (Calendar Spread WP3)

[Empirical Percentile](EMPIRICAL_PERCENTILE.md) implements Midrank V1 through the
same public `compute` entry. The result and its query rows are immutable typed DTOs.

```python
from market_statistics import NumericSample, EmpiricalPercentileSpec, compute

result = compute(
    NumericSample([1, 1, 3, 9], "points"),
    EmpiricalPercentileSpec([0, 1, 2, 3, 9, 10], "points"),
)
assert [r.percentile for r in result.query_results] == [0, .25, .5, .625, .875, 1]
```

Current numerical coverage: [Empirical Percentile tests](tests/test_empirical_percentile.py)
and [public API tests](tests/test_public_api.py). Select relevant cases under the root
verification policy. Consumer delivery scope is in the
[Public percentile contract](EMPIRICAL_PERCENTILE.md).
