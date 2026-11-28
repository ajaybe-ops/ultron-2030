"""Build the native fusion library used by `sensorium.fast`.

This is a convenience builder, not a packaging step: the project ships no
binary wheels and no runtime dependencies. CI runs this script before pytest;
a developer without a C compiler can ignore it and the pure-Python fallback
keeps working.

Usage:
    python -m sensorium.build_fast_fusion
    python -m sensorium.build_fast_fusion --check
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

__all__ = ["build", "main"]

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "fast_fusion.c"


def _output_name() -> str:
    if sys.platform == "win32":
        return "_fast_fusion.dll"
    if sys.platform == "darwin":
        return "_fast_fusion.dylib"
    return "_fast_fusion.so"


def _compiler() -> tuple[str, str] | None:
    explicit = os.environ.get("CC")
    if explicit:
        return (explicit, "cl" if Path(explicit).stem.lower() == "cl" else "cc")
    for name in ("cc", "gcc", "clang"):
        found = shutil.which(name)
        if found:
            return (found, "cc")
    for name in ("cl", "cl.exe"):
        found = shutil.which(name)
        if found:
            return (found, "cl")
    return None


def build(*, quiet: bool = False) -> Path:
    """Compile `fast_fusion.c` and return the library path.

    Raises `RuntimeError` when no compiler is available or the compiler fails.
    """
    if not SOURCE.exists():
        raise RuntimeError(f"missing C source: {SOURCE}")
    found = _compiler()
    if found is None:
        raise RuntimeError(
            "no C compiler found; install gcc, clang, or MSVC, or set CC"
        )
    compiler, kind = found
    output = ROOT / _output_name()

    if kind == "cl":
        command = [
            compiler,
            "/nologo",
            "/LD",
            "/O2",
            "/fp:precise",
            f"/Fe:{output}",
            f"/Fo:{ROOT / '_fast_fusion.obj'}",
            str(SOURCE),
        ]
    else:
        command = [
            compiler,
            "-O3",
            "-ffp-contract=off",
            "-fPIC",
            "-shared",
            "-o",
            str(output),
            str(SOURCE),
        ]

    if not quiet:
        print("+", " ".join(command))
    completed = subprocess.run(
        command,
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()
        raise RuntimeError(f"C build failed:\n{detail}")
    if not output.exists():
        raise RuntimeError(f"compiler reported success but {output} is missing")
    return output


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="exit 0 when a compiler is available, 1 otherwise; do not build",
    )
    args = parser.parse_args(argv)

    if args.check:
        found = _compiler()
        if found is None:
            print("no C compiler found", file=sys.stderr)
            return 1
        print(found[0])
        return 0

    try:
        output = build()
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(f"built {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
