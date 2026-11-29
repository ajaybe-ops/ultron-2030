"""Inverse-variance channel merging: the reference every backend must match.

This is the narrow half of fusion. `sensorium.fusion.stage` assembles one
named perception vector from a body's readings; this module answers a different
question: when several noisy observations describe the same slot, what is the
best single estimate? The operation is deliberately small and total:

1. Clamp each channel's value to `[0, 1]` and its variance to
   `[0, VAR_CEILING]`. A sensor that reports outside its declared range is
   saturated, not trusted.
2. Merge the channels by inverse-variance weighting. A channel with low
   variance is confident and gets more weight; a channel with high variance is
   heard but not obeyed.
3. OR the modality masks. The fused cell says which senses contributed, not
   which one "won".

There is no randomness and no clock. Every arithmetic operation is performed in
the same order in C and WebAssembly, and the C build disables floating-point
contraction, so the three implementations produce the same bytes for the same
inputs. The parity test is the contract; this docstring is the explanation.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence

__all__ = [
    "FusedCell",
    "VAR_CEILING",
    "VAR_EPS",
    "merge",
    "merge_channels",
]

#: Variance floor. A zero-variance channel would otherwise divide by zero.
VAR_EPS = 1e-9

#: A cell's variance never exceeds the body's prior for an unseen cell.
VAR_CEILING = 0.25


@dataclass(frozen=True, slots=True)
class FusedCell:
    """One slot after channel merging. Values are in the body's canonical range."""

    value: float
    variance: float
    mask: int

    def as_tuple(self) -> tuple[float, float, int]:
        return (self.value, self.variance, self.mask)


def _clamp(value: float, low: float, high: float) -> float:
    if value < low:
        return low
    if value > high:
        return high
    return value


def _validate(
    values: Sequence[float],
    variances: Sequence[float],
    masks: Sequence[int],
) -> int:
    count = len(values)
    if len(variances) != count or len(masks) != count:
        raise ValueError(
            "values, variances, and masks must have the same length: "
            f"{count}, {len(variances)}, {len(masks)}"
        )
    for value in values:
        try:
            finite = math.isfinite(float(value))
        except (TypeError, ValueError) as exc:
            raise ValueError("channel values must be finite") from exc
        if not finite:
            raise ValueError("channel values must be finite")
    for variance in variances:
        try:
            finite = math.isfinite(float(variance))
        except (TypeError, ValueError) as exc:
            raise ValueError("channel variances must be finite") from exc
        if not finite:
            raise ValueError("channel variances must be finite")
    return count


def merge_channels(
    values: Sequence[float],
    variances: Sequence[float],
    masks: Sequence[int],
) -> FusedCell:
    """Merge aligned arrays. This is the shape the C ABI and WASM export use."""
    count = _validate(values, variances, masks)
    if count == 0:
        return FusedCell(value=0.5, variance=VAR_CEILING, mask=0)

    total_weight = 0.0
    weighted = 0.0
    mask = 0
    for index in range(count):
        value = _clamp(float(values[index]), 0.0, 1.0)
        variance = _clamp(float(variances[index]), 0.0, VAR_CEILING)
        weight = 1.0 / (variance + VAR_EPS)
        total_weight += weight
        weighted += value * weight
        mask |= int(masks[index]) & 0xFFFFFFFF

    return FusedCell(
        value=_clamp(weighted / total_weight, 0.0, 1.0),
        variance=_clamp(1.0 / total_weight, 0.0, VAR_CEILING),
        mask=mask,
    )


def merge(channels: Sequence[object]) -> FusedCell:
    """Merge `(value, variance, mask)` triples or objects with those attributes."""
    values: list[float] = []
    variances: list[float] = []
    masks: list[int] = []
    for channel in channels:
        if isinstance(channel, (tuple, list)):
            value, variance, mask = channel
        else:
            value = getattr(channel, "value")
            variance = getattr(channel, "variance")
            mask = getattr(channel, "mask")
        values.append(float(value))
        variances.append(float(variance))
        masks.append(int(mask))
    return merge_channels(values, variances, masks)
