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


def test_machine_label_defaults_to_laptop(monkeypatch) -> None:
    """An unset MESH_MACHINE must mean "laptop", never an empty or missing label.

    Amendment A12 requires every row to say which machine produced it. The default
    has to be the machine every row so far came from, so that forgetting the variable
    cannot turn a laptop row into an unlabelled one.
    """
    from experiments.environment import machine_label

    monkeypatch.delenv("MESH_MACHINE", raising=False)
    assert machine_label() == "laptop"
    monkeypatch.setenv("MESH_MACHINE", "   ")
    assert machine_label() == "laptop"


def test_machine_label_is_recorded_in_every_row(monkeypatch) -> None:
    """The label reaches the environment record, which is what lands in each CSV row."""
    from experiments.environment import environment_record

    monkeypatch.setenv("MESH_MACHINE", "kaggle-t4")
    record = environment_record(now="2026-12-01T00:00:00+00:00")
    assert record["machine"]["machine_label"] == "kaggle-t4"


def test_machine_label_is_never_the_host_name(monkeypatch) -> None:
    """The record must not leak the machine or user name (module docstring)."""
    import platform

    from experiments.environment import environment_record

    monkeypatch.delenv("MESH_MACHINE", raising=False)
    flat = str(environment_record(now="2026-12-01T00:00:00+00:00"))
    assert platform.node() not in flat
