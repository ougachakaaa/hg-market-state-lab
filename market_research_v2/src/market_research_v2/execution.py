"""Ordered, business-neutral research plan expansion."""

from dataclasses import dataclass
from itertools import product
from math import prod
from typing import Literal

MAX_COMBINATIONS = 256


@dataclass(frozen=True, slots=True)
class Axis:
    name: str
    values: tuple[str, ...]


class PlanError(ValueError):
    def __init__(
        self,
        kind: Literal["invalid_request", "resource_limit_exceeded"],
        detail: str,
    ) -> None:
        super().__init__(detail)
        self.kind = kind
        self.param = "axes"


def expand_axes(
    axes: tuple[Axis, ...] | None, defaults: tuple[Axis, ...]
) -> tuple[dict[str, str], ...]:
    """Complete omitted axes with Case defaults, then retain declared order."""
    supported = {axis.name for axis in defaults}
    provided = set()
    if axes is not None and (not isinstance(axes, tuple) or not axes):
        raise PlanError("invalid_request", "Provide at least one sweep axis.")
    for axis in axes or ():
        if (
            not isinstance(axis, Axis)
            or type(axis.name) is not str
            or axis.name not in supported
            or axis.name in provided
        ):
            raise PlanError("invalid_request", "Sweep axis names must be supported and unique.")
        if (
            not isinstance(axis.values, tuple)
            or not axis.values
            or any(type(value) is not str for value in axis.values)
            or len(set(axis.values)) != len(axis.values)
        ):
            raise PlanError("invalid_request", "Sweep axis values must be nonempty and unique.")
        provided.add(axis.name)
    ordered = (axes or ()) + tuple(axis for axis in defaults if axis.name not in provided)
    if prod(len(axis.values) for axis in ordered) > MAX_COMBINATIONS:
        raise PlanError("resource_limit_exceeded", "The sweep exceeds 256 combinations.")
    names = tuple(axis.name for axis in ordered)
    return tuple(
        dict(zip(names, values, strict=True))
        for values in product(*(axis.values for axis in ordered))
    )
