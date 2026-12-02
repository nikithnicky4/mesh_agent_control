"""The arms of the experiment, named once.

WHY THIS FILE EXISTS. A run's filename is ``{topology}_{scenario}_{controller}_seed{NN}``
and does **not** name the model, so every model arm writes into its own ``--out`` tree and
its own prompt-log tree. Each tool therefore needs a *list* of directories, and every tool
that had its own default got that list wrong at least once on 2026-12-02:

* ``experiments.analyze`` and ``experiments.figures`` defaulted to ``results/raw/runs``
  alone, so ``all_hypotheses`` reported H6 and H7 as **"not evaluated"** rather than
  failing. ``experiments.final_package`` re-runs both with no arguments, so it silently
  overwrote a correct ``summary.json`` with one missing two hypotheses, and built the
  upload package from it.
* ``experiments.schema_valid`` defaulted to ``logs/llm`` alone, so the same
  ``final_package`` run replaced an all-arms, 138-run rate file with 45 rows of 3B — which
  then removed H6a–c and H7a from the analysis entirely, because their metric was gone.
* ``experiments.cause_labels`` listed the two H6 arms and, having been written before H7
  existed, never learned about its four.

Each of those is a **quiet** failure: the output looks complete and is wrong. One list,
imported everywhere, is the only fix that does not rely on remembering a command line.

**Quarantined and pilot runs are deliberately absent.** ``results/raw/quarantine/`` holds
runs set aside for bad provenance and nothing may count them; ``results/raw/pilot-local/``
is the three-run harness pilot, from before the frozen model and A12, and was never part
of the matrix. Both exclusions are asserted by tests.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

#: Run directories, in report order. The first is the confirmatory matrix (every
#: centralised arm plus H5's local arm, all at `mesh-qwen3b:v1`); the rest are one model
#: each.
ARM_DIRS: tuple[Path, ...] = (
    ROOT / "results" / "raw" / "runs",
    ROOT / "results" / "raw" / "h6-05b",
    ROOT / "results" / "raw" / "h6-15b",
    ROOT / "results" / "raw" / "h7-tuned-05b",
    ROOT / "results" / "raw" / "h7-base-05b",
    ROOT / "results" / "raw" / "h7-tuned-05b-1000",
    ROOT / "results" / "raw" / "h7-tuned-05b-200",
)

#: Directories holding `agents_local` runs that are deliberately NOT analysed, so that
#: excluding them is a decision on the record rather than an oversight.
NOT_ANALYSED: frozenset[str] = frozenset({"pilot-local", "quarantine"})

#: The main arm's prompt logs predate the per-arm trees and live at the repository root.
MAIN_LOG_DIR: Path = ROOT / "logs" / "llm"


def log_dir_for(arm: Path) -> Path:
    """Where `arm`'s prompt logs are written.

    The runner puts an arm's logs under ``results/raw/logs/<arm name>/llm`` when it is
    given ``--out``; the first arm was produced without one, so its logs are at
    ``logs/llm``.
    """
    if arm.name == "runs":
        return MAIN_LOG_DIR
    return ROOT / "results" / "raw" / "logs" / arm.name / "llm"


def default_run_dirs() -> list[Path]:
    """`ARM_DIRS` that exist, so the default works before an arm has been run."""
    return [path for path in ARM_DIRS if path.is_dir()] or [ARM_DIRS[0]]


def default_log_dirs() -> list[Path]:
    """Prompt-log directories for every arm that exists, in the same order."""
    dirs = [log_dir_for(path) for path in ARM_DIRS if path.is_dir()]
    present = [path for path in dirs if path.is_dir()]
    return present or [MAIN_LOG_DIR]
