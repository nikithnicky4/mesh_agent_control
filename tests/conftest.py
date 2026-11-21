"""Test-wide safety net: no test may reach a real language model.

``experiments/run.py`` and ``experiments/controls.py`` call ``load_dotenv`` in their
entry points, which is what makes ``.env`` work for a real run. A test that drives
those entry points therefore inherits the developer's ``.env`` -- and on 2026-11-21 a
newly added test did exactly that and spent minutes talking to the local Ollama server
instead of the mock.

Keeping the loader out of library code was necessary but not sufficient. This fixture
is the sufficient half: every test runs with ``LLM_BACKEND=mock`` and no base URL, so
the worst a mistake can cost is a wrong assertion rather than an hour of inference or,
on a metered provider, money.

A test that *wants* a scripted model injects its own client; none needs a real one.
"""

from __future__ import annotations

import pytest

#: Everything that could point the client somewhere real.
LLM_ENVIRONMENT = (
    "LLM_BACKEND",
    "LLM_BASE_URL",
    "LLM_API_KEY",
    "LLM_MODEL",
    "LLM_TEMPERATURE",
)


@pytest.fixture(autouse=True)
def force_the_mock_backend(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pin every test to the offline mock, whatever ``.env`` or the shell says."""
    for name in LLM_ENVIRONMENT:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LLM_BACKEND", "mock")
