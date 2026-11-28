#!/usr/bin/env bash
# Build the browser replay engine's fusion module.
#
# Primary path: Emscripten compiles sensorium/fast_fusion.c — the exact same C
# that the ctypes wrapper loads on the Pi — to a standalone WASM module.
# Fallback: wasm/fuse.wat is a hand-maintained mirror with the same ABI, used
# only when emcc is unavailable so a fresh checkout still has a runnable
# replay engine. CI uses the primary path.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SOURCE="$ROOT/sensorium/fast_fusion.c"
OUT="$ROOT/site/fast_fusion.wasm"
mkdir -p "$ROOT/site"

if command -v emcc >/dev/null 2>&1; then
  emcc "$SOURCE" \
    -O3 \
    -ffp-contract=off \
    --no-entry \
    -s STANDALONE_WASM=1 \
    -s ERROR_ON_UNDEFINED_SYMBOLS=1 \
    -s EXPORTED_FUNCTIONS='["_u2030_fuse"]' \
    -o "$OUT"
  echo "built $OUT from C with emcc"
elif command -v zig >/dev/null 2>&1; then
  # Zig's C frontend is a portable fallback for machines without Emscripten.
  # It compiles the same C file and exports the same ABI.
  zig cc \
    -target wasm32-freestanding \
    -O3 \
    -ffp-contract=off \
    -Wl,--no-entry \
    -Wl,--export=u2030_fuse \
    -Wl,--export-memory \
    -o "$OUT" \
    "$SOURCE"
  echo "built $OUT from C with zig"
elif command -v wat2wasm >/dev/null 2>&1; then
  echo "emcc/zig not found; building the WAT mirror with wat2wasm" >&2
  wat2wasm "$ROOT/wasm/fuse.wat" -o "$OUT"
  echo "built $OUT from wasm/fuse.wat"
else
  echo "error: install Emscripten (emcc), zig, or wabt (wat2wasm)" >&2
  exit 1
fi
