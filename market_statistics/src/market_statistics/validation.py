"""Sample-free public spec validation, also enforced by compute."""

from .failures import InvalidStatisticalSpec
from .models import (
    EmpiricalPercentileSpec,
    GaussianKDESpec,
    IntervalCountSpec,
    MeanSpec,
    PopulationVarianceSpec,
    QuantileSpec,
    StatisticalSpec,
)


def validate_spec(spec: StatisticalSpec) -> None:
    if type(spec) not in (
        QuantileSpec, IntervalCountSpec, MeanSpec, EmpiricalPercentileSpec, PopulationVarianceSpec,
        GaussianKDESpec,
    ):
        raise InvalidStatisticalSpec(
            "Expected a published StatisticalSpec variant"
        )
    try:
        spec._validate()
    except AttributeError as exc:
        raise InvalidStatisticalSpec("Incomplete StatisticalSpec") from exc
