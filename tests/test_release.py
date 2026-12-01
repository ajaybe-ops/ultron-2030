"""Release metadata: one version, one protocol name, and every extra declared."""

from __future__ import annotations

import tomllib
from pathlib import Path

import ultron_2030
from protocol.agent_link import PROTOCOL

ROOT = Path(__file__).resolve().parents[1]


def _project() -> dict:
    with (ROOT / "pyproject.toml").open("rb") as handle:
        return tomllib.load(handle)["project"]


def test_pyproject_and_package_agree_on_the_release_version() -> None:
    assert _project()["version"] == "1.0.0"
    assert ultron_2030.__version__ == "1.0.0"


def test_the_wire_protocol_has_one_name() -> None:
    assert ultron_2030.__protocol__ == PROTOCOL == "ultra-link-1"


def test_optional_dependency_groups_are_declared() -> None:
    extras = _project()["optional-dependencies"]

    assert set(extras) >= {"test", "pi", "c-ext", "voice"}
    assert any("picamera2" in item for item in extras["pi"])
    assert any("RPi.GPIO" in item for item in extras["pi"])
    # The C backend is built from source, not installed as a Python package.
    assert extras["c-ext"] == []


def test_release_packages_are_installable() -> None:
    packages = set(
        tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
            "tool"
        ]["setuptools"]["packages"]
    )

    assert {
        "protocol",
        "ultron_2030",
        "dialogue",
        "body.embodiments.pi_rig",
        "lab.parity",
    } <= packages


def test_release_documents_exist() -> None:
    for name in (
        "README.md",
        "MANIFESTO.md",
        "CHANGELOG.md",
        "RELEASE_NOTES.md",
        "docs/ARCHITECTURE.md",
        "docs/LIMITATIONS.md",
    ):
        assert (ROOT / name).is_file(), name
