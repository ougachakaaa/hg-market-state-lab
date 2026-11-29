# Gaussian Kernel Density Estimation

This method specializes the [public numerical contract](CONTRACT.md). It estimates
a one-dimensional density from an unweighted NumericSample and a caller-supplied
absolute bandwidth and evaluation grid.

## Public input and result

- `GaussianKDESpec` carries `method="gaussian_kde"`, `bandwidth`, `grid` and
  `unit`. Bandwidth is finite and strictly positive in the input unit. The grid is
  a nonempty ordered sequence of finite, strictly increasing binary64 coordinates
  in that unit. Public scalars follow the NumericSample conversion rules. There is
  no default bandwidth or grid. `validate_spec` checks these properties without
  the sample. `compute` also requires exact sample/spec unit equality.
- `GaussianKDEResult` carries the method, derived `sample_count`, unchanged
  `unit`, accepted `bandwidth` and `grid`, and ordered `density`. Density is
  measured per unit of the input coordinate, indexed one-to-one with the grid.
  Its values are finite and nonnegative.

## Estimator and numerical behavior

For sample values x₁ … xₙ and bandwidth h, at every requested grid point t use:

```text
f(t) = [Σ exp(-0.5 × ((t − xᵢ) / h)²)] / [n × h × sqrt(2π)]
```

The full real-line integral of the Gaussian estimator is one. Return the evaluated
densities without rescaling their sum or the finite-grid integral. The bandwidth is
an absolute scale. A singleton or constant sample yields the Gaussian kernel centered
on that value. Duplicates contribute with full multiplicity. Sample variance and
distribution shape are never used to select a scale. An empty sample raises
`InvalidSample` under the public validation precedence.

Follow [Backend](BACKEND.md) for approved implementation and scoped numerical failure
handling. Kernel contributions may underflow to zero. Use normalization stages that
avoid unnecessary overflow in the denominator. Unrepresentable or invalid evaluated
results raise `CalculationFailure`. Malformed inputs retain the public validation
error categories.

## Acceptance

Verify density at the center and off-center against the Gaussian formula for single,
constant and repeated samples. Compare a mixed sample with the explicit Gaussian sum.
Verify absolute bandwidth, grid order, density units, one-point grids, and that an
evaluated finite window is not renormalized. Check invalid or empty specifications,
unit mismatch, empty sample, very small bandwidth, tail underflow and invalid backend
payloads under the existing validation precedence and failure rules.
