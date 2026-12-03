"""Numerical projection helpers shared within the Futures Basis Study."""

from bisect import bisect_right
from fractions import Fraction
from itertools import pairwise
from math import ceil, floor, isfinite

from market_statistics import (
    CalculationFailure,
    GaussianKDEResult,
    GaussianKDESpec,
    IntervalCountResult,
)


class HistogramDomainError(ValueError):
    """The requested Histogram domain is too large or cannot be represented."""


def _covers(domain: tuple[float, ...], minimum: float, maximum: float) -> bool:
    return (
        all(map(isfinite, domain))
        and domain[0] <= minimum
        and domain[-1] >= maximum
        and all(a < b for a, b in pairwise(domain))
    )


def histogram_edges(minimum: float, maximum: float, width: float, limit: int) -> tuple[float, ...]:
    step = Fraction(width)
    left = floor(Fraction(minimum) / step)
    right = max(left + 1, ceil(Fraction(maximum) / step))
    if right - left > limit:
        raise HistogramDomainError("The Histogram bin limit would be exceeded.")
    try:
        edges = tuple(float(index * step) for index in range(left, right + 1))
    except OverflowError:
        raise HistogramDomainError("The Histogram edges cannot be represented.") from None
    if not _covers(edges, minimum, maximum):
        raise HistogramDomainError("The Histogram edges cannot be represented.")
    return edges


def kde_grid(
    minimum: float, maximum: float, bandwidth: float, points: int
) -> tuple[tuple[float, ...], bool]:
    h = Fraction(bandwidth)
    left, right = Fraction(minimum) - 4 * h, Fraction(maximum) + 4 * h
    step = (right - left) / (points - 1)
    try:
        grid = tuple(float(left + index * step) for index in range(points))
    except OverflowError:
        grid = ()
    if not grid or not _covers(grid, minimum, maximum):
        raise CalculationFailure(
            "gaussian_kde", "The shared KDE evaluation grid cannot be represented."
        )
    return grid, step > h / 2


def bin_indices(values: tuple[float, ...], edges: tuple[float, ...]) -> tuple[int, ...]:
    if any(x < edges[0] or x > edges[-1] for x in values):
        raise CalculationFailure("interval_count", "Histogram sample outside shared edges.")
    last = len(edges) - 2
    return tuple(min(last, bisect_right(edges, value) - 1) for value in values)


def validate_histogram(
    result: IntervalCountResult, edges: tuple[float, ...], indices: tuple[int, ...]
) -> None:
    counts = [0] * (len(edges) - 1)
    for index in indices:
        counts[index] += 1
    if (
        result.edges != edges
        or result.underflow_count
        or result.overflow_count
        or len(result.bins) != len(counts)
        or result.sample_count != len(indices)
        or any(
            bin.count != count or bin.frequency != count / len(indices)
            for bin, count in zip(result.bins, counts, strict=True)
        )
    ):
        raise CalculationFailure("interval_count", "Histogram accounting mismatch.")


def validate_density(
    result: GaussianKDEResult, spec: GaussianKDESpec, sample_count: int
) -> tuple[float, ...]:
    density = result.density
    if (
        result.grid != spec.grid
        or result.bandwidth != spec.bandwidth
        or result.sample_count != sample_count
        or result.unit != spec.unit
        or len(density) != len(spec.grid)
        or any(not isfinite(y) or y < 0 for y in density)
    ):
        raise CalculationFailure("gaussian_kde", "KDE density mismatch.")
    return density
