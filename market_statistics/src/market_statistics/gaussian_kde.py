"""One-dimensional Gaussian kernel on caller-owned coordinates."""

from math import frexp, pi, sqrt

import numpy as np

from .failures import CalculationFailure
from .models import GaussianKDEResult, GaussianKDESpec, NumericSample

_MAX_BLOCK_ENTRIES = 65_536
_GRID_BLOCK = 256


def gaussian_kde(sample: NumericSample, spec: GaussianKDESpec) -> GaussianKDEResult:
    values = np.asarray(sample.values, dtype=np.float64)
    grid = np.asarray(spec.grid, dtype=np.float64)
    density = np.empty(grid.shape, dtype=np.float64)
    bandwidth_mantissa, bandwidth_exponent = frexp(spec.bandwidth)

    with np.errstate(under="ignore"):
        for start in range(0, grid.size, _GRID_BLOCK):
            points = grid[start : start + _GRID_BLOCK]
            sample_block = _MAX_BLOCK_ENTRIES // points.size
            total = np.zeros(points.size, dtype=np.float64)
            for offset in range(0, values.size, sample_block):
                distance = points[:, None] - values[None, offset : offset + sample_block]
                distance /= spec.bandwidth
                np.square(distance, out=distance)
                distance *= -0.5
                np.exp(distance, out=distance)
                total += np.sum(distance, axis=1, dtype=np.float64)
            mantissa, exponent = np.frexp(total)
            mantissa /= values.size * sqrt(2 * pi) * bandwidth_mantissa
            density[start : start + points.size] = np.ldexp(mantissa, exponent - bandwidth_exponent)

    if density.shape != grid.shape or not np.all(np.isfinite(density) & (density >= 0)):
        raise CalculationFailure(spec.method, "Malformed Gaussian KDE density")
    return GaussianKDEResult(
        spec.bandwidth,
        spec.grid,
        tuple(map(float, density)),
        sample.sample_count,
        sample.unit,
    )
