# 60 — Sensorium, C ABI, and the browser replay engine

Normative for the Phase 3 boundary. The Python core does not read camera or
microphone channels directly; it reads one `FusedCell` per slot. This document
fixes the arithmetic, the C ABI, the WASM export, and the shape of the
`RefusalRecord` the browser consumes. If an implementation disagrees, the
implementation is wrong.

## 1. The fusion operation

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
variance channel is heard but not obeyed. The mask is an OR, because the fused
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

Return `0` on success, a negative code on invalid input. The function performs
no allocation, no I/O, and no libc calls, which is why the same object can be
loaded by `ctypes` and compiled to a standalone WASM module.

The build must disable floating-point contraction. GCC/Clang:
`-ffp-contract=off`. MSVC: `/fp:precise`. An FMA changes the last bit, and a
last-bit change is a replay divergence.

`sensorium/fast.py` loads `_fast_fusion.dll`, `_fast_fusion.dylib`, or
`_fast_fusion.so` from the package directory (or `ULTRON_FUSION_LIB`). If the
library is absent or fails to load, `fuse_fast()` calls the Python reference.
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
memory, and returns `{ value, variance, mask }`. It accepts either export name
and needs no Emscripten runtime.

## 4. RefusalRecord

The browser replay engine accepts a JSON object with this shape. Every field is
optional except `state`; missing fields render as explicit defaults rather than
being omitted from the utterance.

```json
{
  "state": "REFUSING",
  "invariant": { "name": "sensor_liveness", "floor": 0.9 },
  "capability": null,
  "evidence": {
    "channels": [
      { "value": 0.88, "variance": 0.0004, "mask": 4 },
      { "value": 0.92, "variance": 0.0009, "mask": 2 }
    ],
    "t_mono": 19.5,
    "t_wall": 1700000019.5,
    "signature": null
  },
  "alternative": { "verb": "OBSERVE", "target": ["grid", 5] },
  "counter_offer": { "kind": "time", "at_tick": 35 }
}
```

`site/replay.js` fuses `evidence.channels` through the WASM module and renders:

```
STATE · INVARIANT or CAPABILITY · EVIDENCE · ALTERNATIVE · COUNTER-OFFER
```

The five parts are always present and always in that order. Numbers are
formatted with six decimal places and trailing zeros removed, so the same
record produces the same string in every browser.

## 5. Tests

- `tests/test_fusion.py` checks the reference arithmetic, the fallback, and
  byte parity between the compiled and Python loops.
- `site/replay.test.mjs` checks the five-part grammar, WASM/JS parity over a
  deterministic sweep, and replay determinism.
- CI builds the native library on Ubuntu and Windows, and builds the WASM
  module with Emscripten on Ubuntu before running the Node tests.
