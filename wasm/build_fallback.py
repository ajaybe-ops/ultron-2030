"""Build the browser WASM module without requiring a shell.

The shell script `wasm/build.sh` is the canonical builder (Emscripten first,
then zig, then the `wat2wasm` mirror). This module is for Windows developers
and CI jobs that only have Python and Node. It compiles the real C source with
zig when available, and falls back to `wasm/fuse.wat` only as a last resort.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

__all__ = ["main"]

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "sensorium" / "fast_fusion.c"
WAT = ROOT / "wasm" / "fuse.wat"
OUT = ROOT / "site" / "fast_fusion.wasm"


def _zig() -> str | None:
    override = os.environ.get("ULTRON_ZIG")
    if override and Path(override).exists():
        return override
    return shutil.which("zig")


def _wat2wasm() -> str | None:
    found = shutil.which("wat2wasm")
    if found:
        return found
    for candidate in (
        ROOT / "node_modules" / ".bin" / "wat2wasm",
        ROOT / "node_modules" / ".bin" / "wat2wasm.cmd",
    ):
        if candidate.exists():
            return str(candidate)
    return None


def main() -> int:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    zig = _zig()
    if zig is not None:
        command = [
            zig,
            "cc",
            "-target",
            "wasm32-freestanding",
            "-O3",
            "-ffp-contract=off",
            "-Wl,--no-entry",
            "-Wl,--export=u2030_fuse",
            "-Wl,--export-memory",
            "-o",
            str(OUT),
            str(SOURCE),
        ]
        subprocess.run(command, check=True)
        print(f"built {OUT} from C with zig")
        return 0

    tool = _wat2wasm()
    if tool is None:
        print(
            "zig and wat2wasm not found; install zig or wabt, or use wasm/build.sh",
            file=sys.stderr,
        )
        return 1
    subprocess.run([tool, str(WAT), "-o", str(OUT)], check=True)
    print(f"built {OUT} from wasm/fuse.wat")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
