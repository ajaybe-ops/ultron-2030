"""The sensorium: perception before it reaches the core.

`sensorium.fusion` assembles a named, timestamped perception vector from a
body's readings. `sensorium.fusion.merge` is the narrower operation used when
several noisy observations describe the same slot: it merges them by inverse
variance. That merge has a compiled C backend (`fast_fusion.c`) and a
WebAssembly build of the same C, so the Pi, Python, and the browser replay
engine run the same arithmetic.
"""

from __future__ import annotations

from sensorium.fast import backend, merge_fast
from sensorium.fusion.merge import FusedCell, merge, merge_channels

__all__ = [
    "FusedCell",
    "backend",
    "merge",
    "merge_channels",
    "merge_fast",
]
