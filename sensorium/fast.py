"""Load the compiled channel-merge loop, with a pure-Python fallback.

The library is built by `python -m sensorium.build_fast_fusion` and is loaded
lazily on first use. A checkout without a compiler is still a working checkout:
`merge_fast()` silently uses the reference implementation, and `backend()`
reports which path is live. The test suite asserts that the compiled path, when
present, produces byte-identical results; it does not require a compiler to
run the rest of the suite.
"""

from __future__ import annotations

import ctypes
import os
from pathlib import Path
from typing import Sequence

from sensorium.fusion.merge import FusedCell, _validate, merge_channels

__all__ = ["backend", "library_path", "merge_fast"]

_LIB_NAMES = ("_fast_fusion.dll", "_fast_fusion.dylib", "_fast_fusion.so")
_loaded = False
_library: ctypes.CDLL | None = None


def library_path() -> Path | None:
    """Return the first candidate library, or the explicit `ULTRON_FUSION_LIB`."""
    override = os.environ.get("ULTRON_FUSION_LIB")
    if override:
        path = Path(override)
        return path if path.exists() else None
    here = Path(__file__).resolve().parent
    for name in _LIB_NAMES:
        candidate = here / name
        if candidate.exists():
            return candidate
    return None


def _load() -> ctypes.CDLL | None:
    global _loaded, _library
    if _loaded:
        return _library
    _loaded = True
    path = library_path()
    if path is None:
        return None
    try:
        library = ctypes.CDLL(str(path))
    except OSError:
        return None
    function = library.u2030_fuse
    function.restype = ctypes.c_int
    function.argtypes = (
        ctypes.POINTER(ctypes.c_double),
        ctypes.POINTER(ctypes.c_double),
        ctypes.POINTER(ctypes.c_uint32),
        ctypes.c_int32,
        ctypes.POINTER(ctypes.c_double),
        ctypes.POINTER(ctypes.c_double),
        ctypes.POINTER(ctypes.c_uint32),
    )
    _library = library
    return _library


def backend() -> str:
    """`"c"` when a compiled library is loaded, `"python"` otherwise."""
    return "c" if _load() is not None else "python"


def merge_fast(
    values: Sequence[float],
    variances: Sequence[float],
    masks: Sequence[int],
) -> FusedCell:
    """Merge with the compiled loop when available, else the reference loop."""
    count = _validate(values, variances, masks)
    library = _load()
    if library is None:
        return merge_channels(values, variances, masks)

    doubles = ctypes.c_double * max(count, 1)
    words = ctypes.c_uint32 * max(count, 1)
    value_array = doubles(*(float(v) for v in values))
    variance_array = doubles(*(float(v) for v in variances))
    mask_array = words(*(int(m) & 0xFFFFFFFF for m in masks))
    out_value = ctypes.c_double(0.0)
    out_variance = ctypes.c_double(0.0)
    out_mask = ctypes.c_uint32(0)

    code = library.u2030_fuse(
        value_array,
        variance_array,
        mask_array,
        count,
        ctypes.byref(out_value),
        ctypes.byref(out_variance),
        ctypes.byref(out_mask),
    )
    if code != 0:
        raise RuntimeError(f"u2030_fuse failed with code {code}")
    return FusedCell(
        value=out_value.value,
        variance=out_variance.value,
        mask=int(out_mask.value),
    )
