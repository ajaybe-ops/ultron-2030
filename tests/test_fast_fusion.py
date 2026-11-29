"""Channel merge: the reference loop, the compiled loop, and byte parity."""

from __future__ import annotations

import math
import struct

import pytest

from sensorium import fast
from sensorium.fast import backend, merge_fast
from sensorium.fusion.merge import (
    VAR_CEILING,
    FusedCell,
    merge,
    merge_channels,
)


def packed(cell: FusedCell) -> bytes:
    """The ABI-level representation both implementations must agree on."""
    return struct.pack("<ddI", cell.value, cell.variance, cell.mask)


def test_empty_channel_set_returns_the_body_prior() -> None:
    fused = merge_channels([], [], [])
    assert fused == FusedCell(value=0.5, variance=VAR_CEILING, mask=0)


def test_single_channel_round_trips() -> None:
    fused = merge_channels([0.4], [0.0004], [1])
    assert fused.value == pytest.approx(0.4)
    assert fused.variance == pytest.approx(0.0004, abs=1e-8)
    assert fused.mask == 1


def test_equal_channels_merge_to_their_mean() -> None:
    fused = merge_channels([0.2, 0.6], [0.01, 0.01], [1, 2])
    assert fused.value == pytest.approx(0.4)
    assert fused.mask == 3


def test_low_variance_channel_dominates() -> None:
    confident = merge_channels([0.1, 0.9], [0.0001, 0.1], [1, 2])
    assert confident.value < 0.2


def test_values_and_variances_are_clamped() -> None:
    fused = merge_channels([2.0, -1.0], [9.0, -3.0], [1, 2])
    assert 0.0 <= fused.value <= 1.0
    assert 0.0 <= fused.variance <= VAR_CEILING
    assert fused.mask == 3


def test_channel_objects_are_accepted() -> None:
    class Channel:
        value = 0.25
        variance = 0.01
        mask = 4

    assert merge([Channel()]).mask == 4


def test_mismatched_arrays_are_rejected() -> None:
    with pytest.raises(ValueError, match="same length"):
        merge_channels([0.1, 0.2], [0.01], [1, 2])


def test_non_finite_inputs_are_rejected() -> None:
    with pytest.raises(ValueError, match="finite"):
        merge_channels([math.nan], [0.01], [1])
    with pytest.raises(ValueError, match="finite"):
        merge_channels([0.1], [math.inf], [1])


def _cases() -> list[tuple[list[float], list[float], list[int]]]:
    cases: list[tuple[list[float], list[float], list[int]]] = [
        ([], [], []),
        ([0.4], [0.0004], [1]),
        ([0.2, 0.6], [0.01, 0.01], [1, 2]),
        ([0.1, 0.9], [0.0001, 0.1], [1, 2]),
        ([2.0, -1.0], [9.0, -3.0], [1, 2]),
        ([0.0, 0.5, 1.0], [0.0, 0.0, 0.0], [1, 2, 4]),
        ([0.123456789, 0.987654321], [1e-12, 1e-6], [0xFFFFFFFF, 1]),
    ]
    # Deterministic pseudo-random sweep: no RNG object, no hidden state.
    values: list[float] = []
    variances: list[float] = []
    masks: list[int] = []
    for index in range(97):
        values.append(((index * 37) % 101) / 100.0)
        variances.append(((index * 53) % 251) / 1000.0)
        masks.append((index * 7) & 0xFF)
    cases.append((values, variances, masks))
    return cases


@pytest.mark.skipif(backend() != "c", reason="compiled fusion library not built")
def test_c_and_python_are_byte_identical() -> None:
    for values, variances, masks in _cases():
        reference = merge_channels(values, variances, masks)
        compiled = merge_fast(values, variances, masks)
        assert packed(compiled) == packed(reference), (values, variances, masks)


def test_fast_falls_back_to_python_when_no_library(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(fast, "_loaded", True)
    monkeypatch.setattr(fast, "_library", None)
    assert fast.backend() == "python"
    assert fast.merge_fast([0.2, 0.6], [0.01, 0.01], [1, 2]) == merge_channels(
        [0.2, 0.6], [0.01, 0.01], [1, 2]
    )
