"""Centered binary64 population variance and its standard deviation."""

import numpy as np

from .failures import CalculationFailure
from .models import NumericSample, PopulationVarianceResult, PopulationVarianceSpec


def population_variance(
    sample: NumericSample, spec: PopulationVarianceSpec,
) -> PopulationVarianceResult:
    if all(value == sample.values[0] for value in sample.values):
        return PopulationVarianceResult(0.0, 0.0, sample.sample_count, sample.unit)

    values = np.array(sample.values, dtype=np.float64)
    variance = np.var(values, dtype=np.float64, ddof=0)
    if not isinstance(variance, np.float64) or not np.isfinite(variance) or variance < 0:
        raise CalculationFailure(spec.method, "Malformed NumPy population variance")
    deviation = np.sqrt(variance)
    if not isinstance(deviation, np.float64) or not np.isfinite(deviation) or deviation < 0:
        raise CalculationFailure(spec.method, "Malformed population standard deviation")
    return PopulationVarianceResult(
        float(variance), float(deviation), sample.sample_count, sample.unit,
    )
