# 70 — Sensorium, C ABI, and the browser replay engine

Normative for the Phase 3 boundary. The sensorium has two related operations,
and they are deliberately separate:

- **Perception fusion** (`sensorium.fusion.stage.fuse`) assembles one named,
  timestamped vector from a body's readings. Its shape is fixed by `CHANNELS`
  so a gridworld and a Pi rig produce the same tensor.
- **Channel merge** (`sensorium.fusion.merge`) answers a narrower question:
  when several noisy observations describe the same slot, what is the best
  single estimate? This is the operation with a C backend and a WebAssembly
  build of the same C.

This document fixes the merge arithmetic, the C ABI, the WASM export, and the
`RefusalRecord` shape the browser consumes. If an implementation disagrees, the
implementation is wrong.

## 1. The merge operation

For aligned arrays `values`, `variances`, and `masks` of length `n`:

```
for i in 0..n-1:
    v  = clamp(values[i], 0, 1)
    σ² = clamp(variances[i], 0, 0.25)
    w  = 1 / (σ² + 1e-9)
    total += w
    weighted += v * w
    mask |= masks[i]

value    = clamp(weighted / total, 0, 1)
variance = clamp(1 / total, 0, 0.25)
```

`n == 0` returns `(0.5, 0.25, 0)`: the same prior a body uses for an unseen
cell. A low-variance channel is confident and dominates the mean; a high-
variance channel is heard but not obeyed. The mask is an OR, because the merged
cell records which senses contributed, not which one won.

There is no clock, no randomness, and no hidden state. The same inputs must
produce the same bytes on the Pi, in Python, and in the browser.

## 2. C ABI

`sensorium/fast_fusion.c` exports exactly one function:

```c
int u2030_fuse(const double *values,
               const double *variances,
               const uint32_t *masks,
               int32_t count,
               double *out_value,
               double *out_variance,
               uint32_t *out_mask);
```

The symbol keeps the historical `u2030_fuse` name; it is the channel merge, not
the perception-vector assembly in `sensorium/fusion/stage.py`. Return `0` on
success, a negative code on invalid input. The function performs no allocation,
no I/O, and no libc calls, which is why the same object can be loaded by
`ctypes` and compiled to a standalone WASM module.

The build must disable floating-point contraction. GCC/Clang:
`-ffp-contract=off`. MSVC: `/fp:precise`. An FMA changes the last bit, and a
last-bit change is a replay divergence.

`sensorium/fast.py` loads `_fast_fusion.dll`, `_fast_fusion.dylib`, or
`_fast_fusion.so` from the package directory (or `ULTRON_FUSION_LIB`). If the
library is absent or fails to load, `merge_fast()` calls the Python reference.
`backend()` reports `"c"` or `"python"`. The rest of the suite never requires a
compiler.

## 3. WASM export

`wasm/build.sh` is Emscripten-first. It compiles the C source to
`site/fast_fusion.wasm` with `STANDALONE_WASM=1`, exports `_u2030_fuse`, and
leaves the module import-free. If `emcc` is unavailable, the script tries
`zig cc -target wasm32-freestanding` with the same C source, then the
`wasm/fuse.wat` mirror. CI uses the Emscripten path.

The module exports:

- `memory` — the linear memory the loader writes arrays into.
- `u2030_fuse` (or `_u2030_fuse` when Emscripten adds the prefix) — the same
  seven-argument ABI as the native library.

`site/fast_fusion.js` loads the module, allocates a small bump arena in linear
memory, and returns `{ value, variance, mask }` from `merge(...)`. It accepts
either export name and needs no Emscripten runtime.

## 4. RefusalRecord

The browser replay engine accepts the JSON shape produced by
`negotiation.state.RefusalRecord.to_dict()`. The canonical fields are:

```json
{
  "tick": 19,
  "outcome": "REFUSE_WITH_REASON",
  "state": "REFUSING",
  "subject": "intention:OBSERVE",
  "command": { "verb": "MOVE", "target": ["grid", 5], "tick": 19 },
  "intention": null,
  "self_model": null,
  "drive_pressures": [],
  "outranking_drive": "D2",
  "reason": "margin power is 0.210 below its floor 0.300",
  "alternative": "REST until power recovers",
  "evidence": {
    "tick": 19,
    "margin": "power",
    "margin_value": 0.21,
    "margin_floor": 0.3,
    "capability": null,
    "lease_until": null
  },
  "counter_offer": "re-evaluate at tick 20 or when power >= 0.300",
  "ticket": null
}
```

`site/replay.js` renders the same string as `RefusalRecord.utterance()`:

```
STATE · SUBJECT · REASON at tick N · ALTERNATIVE · COUNTER-OFFER
```

The five parts are always present and always in that order. An absent field
renders as the empty string, matching `RefusalRecord.from_dict`'s defaults.

A record may also carry `evidence.channels`, an optional sensorium extension:

```json
"evidence": {
  "channels": [
    { "value": 0.88, "variance": 0.0004, "mask": 4 },
    { "value": 0.92, "variance": 0.0009, "mask": 2 }
  ]
}
```

When present, the channels are merged through the WASM loop before the
utterance is rendered. The merged cell is returned alongside the grammar; it
does not alter the five parts, so the browser string stays byte-identical to the
Python one. The canonical refusal machine does not emit channels today; the
extension is for Pi sensor evidence and replay fixtures.

## 5. Tests

- `tests/test_fast_fusion.py` checks the reference merge, the fallback, and
  byte parity between the compiled and Python loops.
- `site/replay.test.mjs` checks the five-part grammar against
  `RefusalRecord.utterance()`, WASM/JS parity over a deterministic sweep, replay
  determinism, and the optional channel extension.
- CI builds the native library on Ubuntu, Windows, and macOS, and builds the
  WASM module with Emscripten on Ubuntu before running the Node tests.
