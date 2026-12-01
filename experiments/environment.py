"""What the machine, the code and the model were when a run was produced.

The project plan requires every run to carry an environment record: CPU, RAM, OS,
Python and library versions, git commit hash, LLM provider and model id, date. The
point is falsifiability. "PDR was 0.91" is not a result; "PDR was 0.91 at commit
a9e334a, with networkx 3.7, on this CPU, with this model id" is one, because someone
can check it and because a later contradictory number can be explained instead of
argued about.

The git hash matters most. The simulator changes daily during development; without the
commit, two CSV files that disagree are simply a mystery. ``git_dirty`` is recorded
next to it: a result produced from uncommitted code is not reproducible, and the
analysis says so rather than hiding it.

**Deliberately not recorded: the machine name, the user name and the API key.** None
of them is needed to reproduce a run, all three end up in a public repository through
``results/raw``, and the key would be a real credential leak. The CPU model is enough
to describe the hardware.
"""

from __future__ import annotations

import json
import os
import platform
import subprocess
import sys
from functools import lru_cache
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

#: Libraries whose version can change a result. Anything that only affects how a
#: figure looks is still listed, because a figure in the paper is a result too.
TRACKED_PACKAGES = (
    "networkx",
    "simpy",
    "numpy",
    "pandas",
    "matplotlib",
    "scipy",
    "openai",
    "psutil",
)


def _package_version(name: str) -> str:
    try:
        return version(name)
    except PackageNotFoundError:
        return "not installed"


@lru_cache(maxsize=1)
def git_state() -> dict[str, Any]:
    """Commit hash, branch and whether the working tree had uncommitted changes.

    Cached: the runner asks once per run and the answer cannot change mid-run.
    Every failure mode (git missing, not a repository) returns ``"unknown"`` rather
    than raising -- an experiment must not die because it could not describe itself.
    """

    def git(*args: str) -> str | None:
        try:
            completed = subprocess.run(
                ["git", *args],
                capture_output=True,
                text=True,
                timeout=10,
                cwd=Path(__file__).resolve().parent.parent,
            )
        except (OSError, subprocess.SubprocessError):
            return None
        if completed.returncode != 0:
            return None
        return completed.stdout.strip()

    commit = git("rev-parse", "HEAD")
    branch = git("rev-parse", "--abbrev-ref", "HEAD")
    status = git("status", "--porcelain")
    return {
        "git_commit": commit or "unknown",
        "git_commit_short": (commit or "unknown")[:7],
        "git_branch": branch or "unknown",
        "git_dirty": "unknown" if status is None else bool(status),
    }


def llm_state() -> dict[str, Any]:
    """Which model the run was configured to use, from the environment variables.

    Only the *host* of ``LLM_BASE_URL`` is kept, never the full URL with a possible
    token in it, and ``LLM_API_KEY`` is never read here at all -- only whether one was
    set, because "no key" explains a run that fell back to the mock.
    """
    base_url = os.environ.get("LLM_BASE_URL", "")
    host = urlsplit(base_url).netloc if base_url else ""
    return {
        "llm_provider_host": host or "mock",
        "llm_model": os.environ.get("LLM_MODEL", "mock"),
        "llm_api_key_present": bool(os.environ.get("LLM_API_KEY")),
    }


#: The label that answers "which machine produced this row", required by amendment
#: A12 once more than one machine may produce rows. It is a *role*, set by the
#: ``MESH_MACHINE`` environment variable -- never the host name, which the module
#: docstring deliberately excludes. The default is the machine every row so far came
#: from, so an unset variable can never silently mark a run as something it was not.
MACHINE_LABEL_DEFAULT = "laptop"


def machine_label() -> str:
    """The A12 machine label: ``MESH_MACHINE``, or ``laptop`` if it is unset.

    Blank or whitespace-only counts as unset. A row produced on a second machine that
    forgot to set the variable therefore claims to be a laptop row -- which is why the
    A12 gate is a *separate* check against recorded digests and fixed-prompt answers,
    and does not trust this label on its own.
    """
    return (os.environ.get("MESH_MACHINE") or "").strip() or MACHINE_LABEL_DEFAULT


def machine_state() -> dict[str, Any]:
    """CPU model, core counts, RAM and OS. No machine or user name (see module docstring)."""
    record: dict[str, Any] = {
        "machine_label": machine_label(),
        "os": f"{platform.system()} {platform.release()}",
        "os_version": platform.version(),
        "machine": platform.machine(),
        "cpu": platform.processor() or "unknown",
        "cpu_count_logical": os.cpu_count() or 0,
        "python": platform.python_version(),
        "python_implementation": platform.python_implementation(),
    }
    try:  # psutil is optional: a missing dependency must not stop an experiment
        import psutil

        record["cpu_count_physical"] = psutil.cpu_count(logical=False) or 0
        record["ram_total_gb"] = round(psutil.virtual_memory().total / 1024**3, 1)
    except Exception:  # pragma: no cover - only on a machine without psutil
        record["cpu_count_physical"] = 0
        record["ram_total_gb"] = 0.0
    return record


def environment_record(*, now: str | None = None) -> dict[str, Any]:
    """The full record, nested by area. One of these per run.

    ``now`` is injectable so a test can assert on a fixed record; the runner leaves it
    out and gets the real UTC timestamp.
    """
    from datetime import datetime, timezone

    timestamp = now or datetime.now(timezone.utc).isoformat(timespec="seconds")
    return {
        "recorded_at_utc": timestamp,
        "machine": machine_state(),
        "git": git_state(),
        "llm": llm_state(),
        "packages": {name: _package_version(name) for name in TRACKED_PACKAGES},
        "command": " ".join(sys.argv[:1]),
    }


def flat_record(*, now: str | None = None) -> dict[str, Any]:
    """The same record flattened to one CSV row, every column prefixed ``env_``.

    Flat because every run's summary row carries it: a results table that can be
    grouped by ``env_git_commit`` answers "was this run produced by the current code?"
    without opening a second file.
    """
    record = environment_record(now=now)
    flat: dict[str, Any] = {"env_recorded_at_utc": record["recorded_at_utc"]}
    for section in ("machine", "git", "llm"):
        for key, value in record[section].items():
            flat[f"env_{key}"] = value
    for name, package_version in record["packages"].items():
        flat[f"env_pkg_{name}"] = package_version
    return flat


def write_json(path: str | Path, *, now: str | None = None) -> Path:
    """Write the nested record next to the results it describes."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(environment_record(now=now), indent=2) + "\n", encoding="utf-8"
    )
    return destination


def main() -> None:  # pragma: no cover - manual inspection helper
    print(json.dumps(environment_record(), indent=2))


if __name__ == "__main__":  # pragma: no cover
    main()
