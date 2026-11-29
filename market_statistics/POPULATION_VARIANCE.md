# Population Variance

Specializes the [public contract](CONTRACT.md). Backend conformance follows
[BACKEND.md](BACKEND.md). Authority defined. Runtime implementation is pending.

`PopulationVarianceSpec()` has only the `method=population_variance` tag. Every legal
nonempty NumericSample is compatible. `PopulationVarianceResult` carries the method,
estimator `population_centered_binary64_v1`, `variance`, `standard_deviation`,
`sample_count` and the unchanged sample `unit`. The variance is in the square of that
unit. The standard deviation uses the original unit. The unit identifier stays opaque.

For a sample of size N, compute its arithmetic mean and the sum of squared deviations
from the mean divided by N. The standard deviation is the square root of that variance.
Use binary64 centered computation with explicit `ddof=0`, no weights and full sample
multiplicity. A singleton or exact constant sample returns zero for both values. Handle
that case before reductions so that a large finite constant does not overflow a sum.
For nonconstant samples the preferred path is public NumPy `var` with float64 dtype and
explicit `ddof=0`, followed by the square root of the validated variance. Binary64
arithmetic and backend reduction order apply.

Check that both scalars are finite and nonnegative and that the count, method, estimator
and unit match the public result contract. Invalid input follows the existing validation
precedence. An overflowing intermediate, non-finite or malformed backend result, or
invalid numerical execution raises `CalculationFailure` under the scoped backend policy.
Do not clamp negative outputs, substitute another denominator or discard sample values.

Deterministic acceptance covers `[1, 1, 4]` (variance 2, standard deviation √2),
singletons, repeated large constants, mixed signs, a large common offset with a small
spread, nonconstant intermediate overflow, injected backend failures, sample immutability,
standalone spec validation and facade dispatch with unchanged unit and count.
