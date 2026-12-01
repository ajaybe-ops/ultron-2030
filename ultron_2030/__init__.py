"""ULTRON-2030 release metadata.

The executable packages are flat (`negotiation`, `protocol`, `runtime`, ...)
because the repository is also a collection of importable layers, not a single
distribution package. This module is the one canonical place for the release
version and the wire-protocol version.
"""

__version__ = "1.0.0"
__protocol__ = "ultra-link-1"

__all__ = ["__protocol__", "__version__"]
