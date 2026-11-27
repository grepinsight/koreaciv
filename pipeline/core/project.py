"""The project's name and version, read from pyproject.toml: the build stamp and the User-Agent both say them."""

from __future__ import annotations

import tomllib
from pathlib import Path

from .paths import ROOT


def project(root: Path = ROOT) -> dict:
    """The [project] table of `root`/pyproject.toml."""
    return tomllib.loads((Path(root) / "pyproject.toml").read_text(encoding="utf-8"))["project"]


VERSION: str = project()["version"]
