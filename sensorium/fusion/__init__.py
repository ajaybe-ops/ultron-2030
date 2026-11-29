"""Unified perception: embodiment-agnostic fusion into one timestamped vector.

`stage.fuse` assembles a named vector from a body's readings. `merge` handles
the narrower case where several noisy observations describe the same slot and
must be combined by inverse variance; it has a C backend and a WebAssembly
build of the same C for the browser replay engine.
"""

from sensorium.fusion.bundle import (
    CHANNELS,
    CHANNEL_MODALITY,
    GridWorldBundle,
    PerceptionBundle,
    PiPerceptionBundle,
    Reading,
    StaticBundle,
)
from sensorium.fusion.merge import (
    FusedCell,
    VAR_CEILING,
    VAR_EPS,
    merge,
    merge_channels,
)
from sensorium.fusion.stage import (
    DEFAULT_FRESHNESS,
    DEFAULT_VALUE,
    FusedPerception,
    FusionStage,
    fuse,
)

__all__ = [
    "CHANNELS",
    "CHANNEL_MODALITY",
    "DEFAULT_FRESHNESS",
    "DEFAULT_VALUE",
    "FusedCell",
    "FusedPerception",
    "FusionStage",
    "GridWorldBundle",
    "PerceptionBundle",
    "PiPerceptionBundle",
    "Reading",
    "StaticBundle",
    "VAR_CEILING",
    "VAR_EPS",
    "fuse",
    "merge",
    "merge_channels",
]
