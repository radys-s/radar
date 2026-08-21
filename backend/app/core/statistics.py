"""Small numeric helpers shared by the probe and localization layers."""

from __future__ import annotations

import math
from typing import Sequence


def percentile(values: Sequence[float], quantile: float) -> float:
    """Linear-interpolated percentile over an unsorted sequence."""
    if not values:
        raise ValueError("percentile requires at least one value")
    if not 0.0 <= quantile <= 1.0:
        raise ValueError("quantile must be between 0 and 1")
    ordered = sorted(values)
    position = (len(ordered) - 1) * quantile
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    fraction = position - lower
    return ordered[lower] + fraction * (ordered[upper] - ordered[lower])


def interquartile_range(values: Sequence[float]) -> float:
    return percentile(values, 0.75) - percentile(values, 0.25)


def clamp(value: float, lower: float = 0.0, upper: float = 1.0) -> float:
    return max(lower, min(upper, value))
