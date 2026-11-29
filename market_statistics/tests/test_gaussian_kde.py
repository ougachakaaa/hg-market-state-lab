from math import exp, pi, sqrt
from sys import float_info

import numpy as np
import pytest

from market_statistics import (
    CalculationFailure,
    GaussianKDEResult,
    GaussianKDESpec,
    InvalidSample,
    InvalidStatisticalSpec,
    NumericSample,
    compute,
    validate_spec,
)


@pytest.mark.parametrize("values", [[2], [2, 2, 2], [-1, 2, 2, 4]])
def test_density_matches_gaussian_sum(values):
    grid = [-1, 0, 2, 3, 10]
    h = 0.75
    spec = GaussianKDESpec(h, grid, "ratio")
    assert validate_spec(spec) is None
    grid[0] = -50
    result = compute(NumericSample(values, "ratio"), spec)
    assert isinstance(result, GaussianKDEResult)
    assert (result.method, result.bandwidth, result.unit, result.sample_count) == (
        "gaussian_kde",
        h,
        "ratio",
        len(values),
    )
    assert result.grid == (-1, 0, 2, 3, 10)
    assert result.density == pytest.approx(
        [
            sum(exp(-0.5 * ((point - value) / h) ** 2) for value in values)
            / (len(values) * h * sqrt(2 * pi))
            for point in result.grid
        ]
    )


def test_one_point_no_rescaling_and_tail_underflow():
    sample = NumericSample([0], "ratio")
    center = compute(sample, GaussianKDESpec(2, [0], "ratio"))
    assert center.density == pytest.approx((1 / (2 * sqrt(2 * pi)),))
    assert compute(sample, GaussianKDESpec(1, [60], "ratio")).density == (0.0,)
    h = 1e-308
    assert compute(sample, GaussianKDESpec(h, [0], "ratio")).density == pytest.approx(
        ((1 / sqrt(2 * pi)) / h,)
    )
    assert np.isfinite(compute(sample, GaussianKDESpec(float_info.max, [0], "ratio")).density[0])


@pytest.mark.parametrize(
    ("bandwidth", "grid"),
    [
        (0, [0]),
        (-1, [0]),
        (True, [0]),
        ("1", [0]),
        (float("inf"), [0]),
        (1, []),
        (1, [2, 1]),
        (1, [1, 1]),
        (1, [[0]]),
        (1, [False]),
        (1, [float("nan")]),
        (1, {0}),
    ],
)
def test_invalid_specs(bandwidth, grid):
    with pytest.raises(InvalidStatisticalSpec):
        GaussianKDESpec(bandwidth, grid, "ratio")


def test_public_validation_and_numeric_failure():
    spec = GaussianKDESpec(1, [0], "ratio")
    with pytest.raises(InvalidSample):
        compute([], {})
    with pytest.raises(InvalidSample):
        NumericSample([], "ratio")
    with pytest.raises(InvalidStatisticalSpec):
        compute(NumericSample([0], "other"), spec)
    with pytest.raises(CalculationFailure, match="gaussian_kde"):
        compute(NumericSample([0], "ratio"), GaussianKDESpec(5e-324, [0], "ratio"))
    with pytest.raises(CalculationFailure):
        compute(
            NumericSample([-float_info.max], "ratio"), GaussianKDESpec(1, [float_info.max], "ratio")
        )


def test_blocks_and_malformed_backend_density(monkeypatch):
    sample = NumericSample([0] * 1000, "ratio")
    spec = GaussianKDESpec(1, list(range(300)), "ratio")
    exp_backend = np.exp
    shapes = []

    def record(values, **kwargs):
        shapes.append(values.size)
        return exp_backend(values, **kwargs)

    monkeypatch.setattr(np, "exp", record)
    assert compute(sample, spec).density[:2] == pytest.approx(
        (1 / sqrt(2 * pi), exp(-0.5) / sqrt(2 * pi))
    )
    assert len(shapes) > 2 and max(shapes) <= 65_536

    def corrupt(values, *, out):
        out[:] = np.nan
        return out

    monkeypatch.setattr(np, "exp", corrupt)
    with pytest.raises(CalculationFailure):
        compute(sample, spec)
