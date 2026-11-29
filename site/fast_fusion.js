/**
 * fast_fusion.js — the browser's handle on the sensorium's compiled loop.
 *
 * The module loads `fast_fusion.wasm`, which is built from
 * `sensorium/fast_fusion.c` by `wasm/build.sh` (Emscripten) or, on a machine
 * without emcc, from the checked-in `wasm/fuse.wat` mirror. The ABI is one
 * exported memory plus `u2030_fuse`, so the same loader works for both.
 *
 * The loader allocates from a small bump arena in the module's linear memory.
 * Calls are short-lived and the arena is reset per call, so there is nothing to
 * free and no allocator to keep in sync with Emscripten's libc.
 */

const WASM_URL = new URL("./fast_fusion.wasm", import.meta.url);
const ARENA_START = 1024;

let cached = null;

async function readBytes() {
  if (typeof process !== "undefined" && process.versions && process.versions.node) {
    const { readFile } = await import("node:fs/promises");
    return new Uint8Array(await readFile(WASM_URL));
  }
  const response = await fetch(WASM_URL);
  if (!response.ok) {
    throw new Error(`cannot fetch ${WASM_URL}: ${response.status}`);
  }
  return new Uint8Array(await response.arrayBuffer());
}

function importObject() {
  const stub = () =>
    new Proxy(
      {},
      {
        get: () => () => 0,
      },
    );
  return {
    env: stub(),
    wasi_snapshot_preview1: stub(),
  };
}

function align8(value) {
  return (value + 7) & ~7;
}

function makeFuse(exports, memory) {
  const call = exports.u2030_fuse || exports._u2030_fuse;
  if (typeof call !== "function") {
    throw new Error("wasm module does not export u2030_fuse");
  }

  function mergeArrays(values, variances, masks) {
    const count = values.length;
    if (variances.length !== count || masks.length !== count) {
      throw new Error("values, variances, and masks must have the same length");
    }
    for (const value of values) {
      if (!Number.isFinite(value)) throw new Error("channel values must be finite");
    }
    for (const variance of variances) {
      if (!Number.isFinite(variance)) throw new Error("channel variances must be finite");
    }

    // One arena reset per call keeps the loader deterministic.
    let arena = ARENA_START;
    const alloc = (bytes) => {
      const pointer = align8(arena);
      arena = pointer + align8(Math.max(bytes, 8));
      const needed = arena - memory.buffer.byteLength;
      if (needed > 0) {
        memory.grow(Math.ceil(needed / 65536));
      }
      return pointer;
    };

    const valuesPtr = alloc(count * 8);
    const variancesPtr = alloc(count * 8);
    const masksPtr = alloc(count * 4);
    const outValuePtr = alloc(8);
    const outVariancePtr = alloc(8);
    const outMaskPtr = alloc(4);

    new Float64Array(memory.buffer, valuesPtr, count).set(values);
    new Float64Array(memory.buffer, variancesPtr, count).set(variances);
    new Uint32Array(memory.buffer, masksPtr, count).set(masks.map((m) => m >>> 0));

    const code = call(
      valuesPtr,
      variancesPtr,
      masksPtr,
      count,
      outValuePtr,
      outVariancePtr,
      outMaskPtr,
    );
    if (code !== 0) {
      throw new Error(`u2030_fuse failed with code ${code}`);
    }

    return {
      value: new Float64Array(memory.buffer, outValuePtr, 1)[0],
      variance: new Float64Array(memory.buffer, outVariancePtr, 1)[0],
      mask: new Uint32Array(memory.buffer, outMaskPtr, 1)[0],
    };
  }

  return { backend: "wasm", merge: mergeArrays };
}

/**
 * Load and cache the WASM fusion backend.
 * @returns {Promise<{backend: string, merge: Function}>}
 */
export async function loadFusion() {
  if (cached) return cached;
  cached = (async () => {
    const bytes = await readBytes();
    const result = await WebAssembly.instantiate(bytes, importObject());
    const exports = result.instance.exports;
    const memory = exports.memory;
    if (!(memory instanceof WebAssembly.Memory)) {
      throw new Error("wasm module does not export memory");
    }
    return makeFuse(exports, memory);
  })();
  return cached;
}

export default loadFusion;
