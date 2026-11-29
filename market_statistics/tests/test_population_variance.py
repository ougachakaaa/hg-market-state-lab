import math

import numpy as np
import pytest

from market_statistics import (
    CalculationFailure,
    InvalidStatisticalSpec,
    NumericSample,
    PopulationVarianceResult,
    PopulationVarianceSpec,
    compute,
    validate_spec,
)


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        ([1, 1, 4], 2),
        ([4], 0),
        ([1e308, 1e308, 1e308], 0),
        ([-2, 2], 4),
        ([1e12 - 1, 1e12 + 1], 1),
    ],
)
def test_population_variance(values: list[float], expected: float) -> None:
    sample = NumericSample(values, "opaque")
    spec = PopulationVarianceSpec()
    assert validate_spec(spec) is None
    assert compute(sample, spec) == PopulationVarianceResult(
        expected,
        math.sqrt(expected),
        len(values),
        "opaque",
    )
    assert sample.values == tuple(values)


def test_overflow() -> None:
    with pytest.raises(CalculationFailure, match="population_variance"):
        compute(NumericSample([-1e308, 1e308], "u"), PopulationVarianceSpec())


@pytest.mark.parametrize("output", [np.float64(np.nan), np.float64(-1), [1.0]])
def test_rejects_malformed_backend_output(monkeypatch: pytest.MonkeyPatch, output: object) -> None:
    monkeypatch.setattr(np, "var", lambda *args, **kwargs: output)
    with pytest.raises(CalculationFailure, match="population_variance"):
        compute(NumericSample([1, 2], "u"), PopulationVarianceSpec())


def test_rejects_backend_exception(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*args: object, **kwargs: object) -> float:
        raise RuntimeError("backend failure")

    monkeypatch.setattr(np, "var", fail)
    with pytest.raises(CalculationFailure, match="population_variance"):
        compute(NumericSample([1, 2], "u"), PopulationVarianceSpec())


def test_standalone_validation() -> None:
    spec = PopulationVarianceSpec()
    object.__setattr__(spec, "method", "unknown")
    with pytest.raises(InvalidStatisticalSpec):
        validate_spec(spec)
