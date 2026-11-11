"""Smoke test: the environment and the import path are set up correctly.

This test exists so that a clean clone can prove its setup worked before any
simulator code runs (Day 10 reproducibility check from a clean clone).
"""

from __future__ import annotations

import sys


def test_python_version_supported() -> None:
    """The code uses 3.10+ syntax (e.g. `X | None` type hints)."""
    assert sys.version_info >= (3, 10)


def test_required_libraries_import() -> None:
    """All pinned runtime libraries are installed."""
    import matplotlib  # noqa: F401
    import networkx  # noqa: F401
    import numpy  # noqa: F401
    import pandas  # noqa: F401
    import simpy  # noqa: F401


def test_project_packages_importable() -> None:
    """`src/` is on the import path, so `import meshsim` works in tests."""
    import agents  # noqa: F401
    import controllers  # noqa: F401
    import meshsim  # noqa: F401
