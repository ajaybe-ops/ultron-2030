"""ctypes wrapper for the compiled sensorium fusion loop.

`sensorium/fast_fusion.c` is the hot path: it clamps each channel, weights it by
inverse variance, and ORs the modality masks. This module is the Python face of
that object. It is deliberately thin — no classes, no allocator, no policy — so
the C path and the pure-Python path can be compared byte for byte.

The wrapper never requires a compiler. `backend()` reports ``"c"`` when the
native library loaded and ``"python"`` otherwise; every function falls back to
`sensorium.fusion.merge` in that case. CI builds the library first so the parity
tests exercise the compiled path; a fresh checkout still passes the suite.
"""

from __future__ import annotations

from typing import Sequence

from sensorium.fast import backend, library_path, merge_fast
from sensorium.fusion.bundle import CHANNELS
from sensorium.fusion.merge import (
    VAR_CEILING,
    VAR_EPS,
    FusedCell,
    merge_channels,
)

__all__ = [
    "CHANNELS",
    "FusedCell",
    "VAR_CEILING",
    "VAR_EPS",
    "backend",
    "fuse",
    "fuse_channels",
    "fuse_vector",
    "library_path",
]

#: The five-channel vector the sensorium promises every embodiment.
VECTOR_WIDTH = len(CHANNELS)


def fuse_channels(
    values: Sequence[float],
    variances: Sequence[float],
    masks: Sequence[int],
) -> FusedCell:
    """Merge aligned channel arrays with the compiled loop when available."""
    return merge_fast(values, variances, masks)


def fuse(
    values: Sequence[float],
    variances: Sequence[float],
    masks: Sequence[int],
) -> FusedCell:
    """Alias for `fuse_channels`.

    The name is kept because the C symbol is `u2030_fuse` and the browser
    replay engine calls the same operation a fuse. It is the channel merge, not
    the named-vector assembly in `sensorium.fusion.stage`.
    """
    return merge_fast(values, variances, masks)


def fuse_vector(
    values: Sequence[float],
    variances: Sequence[float] | None = None,
    masks: Sequence[int] | None = None,
) -> FusedCell:
    """Fuse exactly one five-channel perception vector.

    `values` must be ordered as `CHANNELS` (occupancy, surprise, viability,
    presence, audio). A missing variance defaults to `VAR_CEILING` — an absent
    modality is heard as maximally uncertain, never as confident. A missing
    mask defaults to the modality bit for that channel.
    """
    count = len(values)
    if count != VECTOR_WIDTH:
        raise ValueError(
            f"expected {VECTOR_WIDTH} channels ({', '.join(CHANNELS)}), got {count}"
        )
    if variances is None:
        variances = [VAR_CEILING] * VECTOR_WIDTH
    if masks is None:
        masks = [1 << index for index in range(VECTOR_WIDTH)]
    if len(variances) != VECTOR_WIDTH or len(masks) != VECTOR_WIDTH:
        raise ValueError("variances and masks must match the five-channel vector")
    return merge_fast(values, variances, masks)
