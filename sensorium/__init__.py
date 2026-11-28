"""Sensorium: the stage that turns per-channel observations into one estimate.

A body reports what each of its channels saw. The core is not allowed to know
how many channels there are, which ones are noisy, or which one is a camera;
it receives a single `FusedCell` per slot. That keeps the core body-agnostic
and gives replay one canonical arithmetic path.

The arithmetic lives in `fusion.py` (pure Python, the reference) and in
`fast_fusion.c` (the same loop, compiled). `fast.py` loads the compiled version
when a build is present and falls back to the reference otherwise. The
WebAssembly build uses the same C file, so the browser replay engine runs the
same operations as the Pi.
"""

from __future__ import annotations

from sensorium.fusion import FusedCell, fuse, fuse_arrays
from sensorium.fast import backend, fuse_fast

__all__ = ["FusedCell", "backend", "fuse", "fuse_arrays", "fuse_fast"]
