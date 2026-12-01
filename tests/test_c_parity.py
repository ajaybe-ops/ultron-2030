"""C/Python byte parity for the five-channel sensorium merge.

`sensorium/c_wrapper.py` is the public face of `sensorium/fast_fusion.c`. The
contract is narrow and absolute: for the same five channels the compiled loop
and the pure-Python reference must produce the same three fields, down to the
last bit. These tests compare the ABI-level bytes (`<ddI`) rather than floats,
because two values that print the same can still replay differently.

The parity assertions skip when no native library is present. A checkout with
no compiler is still valid; CI builds the library first, so the skip is a local
convenience, not a hole in the release gate.
"""

from __future__ import annotations

import math
import struct

import pytest

from sensorium import c_wrapper, fast
from sensorium.c_wrapper import (
    CHANNELS,
    VECTOR_WIDTH,
    backend,
    fuse,
    fuse_channels,
    fuse_vector,
    library_path,
)
from sensorium.fusion.merge import (
    VAR_CEILING,
    FusedCell,
    merge_channels,
)

needs_c = pytest.mark.skipif(backend() != "c", reason="compiled fusion library not built")


def packed(cell: FusedCell) -> bytes:
    """The ABI representation: two doubles and one uint32, little-endian."""
    return struct.pack("<ddI", cell.value, cell.variance, cell.mask)


def test_backend_reports_the_loaded_implementation() -> None:
    assert backend() in {"c", "python"}
    if backend() == "c":
        assert library_path() is not None
        assert library_path().exists()
    else:
        assert library_path() is None or not library_path().exists()


def test_vector_width_matches_the_declared_channels() -> None:
    assert VECTOR_WIDTH == 5
    assert CHANNELS == ("occupancy", "surprise", "viability", "presence", "audio")


def test_empty_prior_is_the_same_on_both_backends() -> None:
    reference = merge_channels([], [], [])
    wrapped = fuse_channels([], [], [])
    assert reference == FusedCell(value=0.5, variance=VAR_CEILING, mask=0)
    assert packed(wrapped) == packed(reference)


@needs_c
def test_five_channel_vector_is_byte_identical() -> None:
    values = [0.82, 0.14, 0.97, 0.33, 0.05]
    variances = [0.0025, 0.04, 0.0001, 0.01, 0.09]
    masks = [1, 2, 4, 8, 16]
    reference = merge_channels(values, variances, masks)
    compiled = fuse_channels(values, variances, masks)
    assert packed(compiled) == packed(reference)
    assert compiled.mask == 0b11111


@needs_c
def test_fuse_vector_defaults_are_byte_identical() -> None:
    values = [0.5, 0.5, 0.5, 0.5, 0.5]
    reference = merge_channels(
        values,
        [VAR_CEILING] * VECTOR_WIDTH,
        [1 << index for index in range(VECTOR_WIDTH)],
    )
    assert packed(fuse_vector(values)) == packed(reference)


@needs_c
def test_deterministic_sweep_is_byte_identical() -> None:
    """A fixed sweep of five-channel vectors, compared at the byte level."""
    for step in range(64):
        values = [((step * 37 + slot * 11) % 101) / 100.0 for slot in range(5)]
        variances = [((step * 53 + slot * 17) % 251) / 1000.0 for slot in range(5)]
        masks = [(step * 7 + slot) & 0xFF for slot in range(5)]
        reference = merge_channels(values, variances, masks)
        compiled = fuse_channels(values, variances, masks)
        assert packed(compiled) == packed(reference), (step, values, variances, masks)


@needs_c
def test_out_of_range_inputs_clamp_identically() -> None:
    values = [2.0, -1.0, 0.25, 1.5, -0.5]
    variances = [9.0, -3.0, 0.0, 0.25, 1e-12]
    masks = [0xFFFFFFFF, 1, 2, 4, 8]
    reference = merge_channels(values, variances, masks)
    compiled = fuse_channels(values, variances, masks)
    assert packed(compiled) == packed(reference)
    assert 0.0 <= compiled.value <= 1.0
    assert 0.0 <= compiled.variance <= VAR_CEILING
    assert compiled.mask == 0xFFFFFFFF


@needs_c
def test_alias_fuse_is_the_same_operation() -> None:
    values = [0.1, 0.2, 0.3, 0.4, 0.5]
    variances = [0.01] * 5
    masks = [1, 2, 4, 8, 16]
    assert packed(fuse(values, variances, masks)) == packed(
        fuse_channels(values, variances, masks)
    )


def test_non_finite_inputs_are_rejected_before_the_backend() -> None:
    with pytest.raises(ValueError, match="finite"):
        fuse_channels([math.nan, 0.0, 0.0, 0.0, 0.0], [0.01] * 5, [1] * 5)
    with pytest.raises(ValueError, match="finite"):
        fuse_channels([0.0] * 5, [math.inf, 0.01, 0.01, 0.01, 0.01], [1] * 5)


def test_mismatched_lengths_are_rejected() -> None:
    with pytest.raises(ValueError, match="same length"):
        fuse_channels([0.1, 0.2], [0.01], [1, 2])


def test_fuse_vector_requires_exactly_five_channels() -> None:
    with pytest.raises(ValueError, match="expected 5 channels"):
        fuse_vector([0.1, 0.2, 0.3, 0.4])
    with pytest.raises(ValueError, match="expected 5 channels"):
        fuse_vector([0.1, 0.2, 0.3, 0.4, 0.5, 0.6])
    with pytest.raises(ValueError, match="variances and masks"):
        fuse_vector([0.1] * 5, variances=[0.01] * 4)


def test_wrapper_falls_back_to_python_without_a_library(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(fast, "_loaded", True)
    monkeypatch.setattr(fast, "_library", None)
    assert c_wrapper.backend() == "python"
    values = [0.2, 0.6, 0.4, 0.8, 0.1]
    variances = [0.01, 0.02, 0.03, 0.04, 0.05]
    masks = [1, 2, 4, 8, 16]
    assert packed(fuse_channels(values, variances, masks)) == packed(
        merge_channels(values, variances, masks)
    )
