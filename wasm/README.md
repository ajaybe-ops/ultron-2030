# WASM build

The browser replay engine loads `site/fast_fusion.wasm`. That module is built
from `sensorium/fast_fusion.c` — the same C the ctypes wrapper loads.

```bash
bash wasm/build.sh
node --test site
```

`build.sh` tries, in order:

1. **Emscripten** (`emcc`) — the canonical CI path. Compiles the C source to a
   standalone WASM module with no imports.
2. **zig** — `zig cc -target wasm32-freestanding`, used when Emscripten is not
   installed. It compiles the same C source and exports the same ABI.
3. **wat2wasm** — compiles `wasm/fuse.wat`, a hand-maintained mirror. This is a
   last resort for a machine with neither compiler; CI never uses it.

The checked-in `site/fast_fusion.wasm` was built from the C source with zig.
The ABI is one exported `memory` and `u2030_fuse` (or `_u2030_fuse` under
Emscripten); the symbol is the inverse-variance channel merge. See
[docs/70-sensorium.md](../docs/70-sensorium.md) for the operation order and the
floating-point rules.

`python wasm/build_fallback.py` is the Windows-friendly equivalent. Set
`ULTRON_ZIG` to a zig executable if it is not on `PATH`; otherwise it looks for
`wat2wasm`.
