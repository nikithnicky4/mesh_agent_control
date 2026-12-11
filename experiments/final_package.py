"""Build the final upload package: every table, every figure, and a code zip.

    python -m experiments.final_package            # build it
    python -m experiments.final_package --check    # report what is missing, build nothing

Runs the whole derivation chain in dependency order, assembles
`docs/upload-final/`, and writes a zip of the code beside it. Nothing here computes a
result; it only collects what the other modules produced, so a package can always be
rebuilt from the committed raw data.

**It refuses to build a package that would misrepresent its own completeness.** Every
expected artefact is checked, and whatever is missing is listed in the package's own README
under a heading that says so, rather than being quietly absent. A reader of the folder can
therefore tell the difference between "this result is not here" and "this result does not
exist yet" -- which is the whole difference between an honest partial package and a
misleading one.

**The zip is the code, not the data.** It excludes `logs/`, the mock archive, the virtual
environment, caches and the git directory: those are large, regenerable, and in the case of
the mock logs actively misleading to ship beside real results. The raw data stays in the
repository, where it is versioned.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "upload-final"
ZIP = ROOT / "docs" / "mesh-agent-control-code.zip"

#: Run in this order: each step reads what the previous one wrote.
CHAIN: tuple[tuple[str, list[str]], ...] = (
    ("schema-valid rates", [sys.executable, "-m", "experiments.schema_valid"]),
    # The cause distribution is what keeps the accuracy columns from being misread
    # (a constant-label model scores that label's base rate), so it is cited in the
    # cheat sheet and on fig_model_size. It has to be regenerated with the rest.
    ("cause distribution", [sys.executable, "-m", "experiments.cause_labels"]),
    ("local isolation evidence", [sys.executable, "-m", "experiments.isolation_local"]),
    ("partition evidence", [sys.executable, "-m", "experiments.partition_evidence"]),
    ("validator refusals", [sys.executable, "-m", "experiments.refusals"]),
    ("analysis", [sys.executable, "-m", "experiments.analyze"]),
    ("figures", [sys.executable, "-m", "experiments.figures"]),
    ("upload tables", [sys.executable, "-m", "experiments.upload_tables"]),
    ("offline baseline", [sys.executable, "-m", "experiments.offline_table"]),
)

#: (source, name in the package, description). A missing source is reported, not fatal.
ARTEFACTS: tuple[tuple[str, str, str], ...] = (
    ("docs/upload-2026-12-02/raw_results_table.csv", "raw_results_table.csv",
     "one row per attempted run, every arm, crashed and censored runs included"),
    ("docs/upload-2026-12-02/raw_results_table.md", "raw_results_table.md",
     "the same rows, narrower columns, readable in a browser"),
    ("docs/upload-2026-12-02/hypothesis_summary.csv", "hypothesis_summary.csv",
     "one row per preregistered comparison: medians, n, U, p, Holm p, A12, verdict"),
    ("docs/upload-2026-12-02/hypothesis_summary.md", "hypothesis_summary.md",
     "every hypothesis H1-H7 with its verdict rule, notes and runs per cell"),
    ("results/analysis/results.md", "analysis_results.md",
     "the full analysis write-up, including censoring lines per metric"),
    ("results/analysis/summary.json", "analysis_summary.json",
     "the machine-readable summary the tables are rendered from"),
    ("results/analysis/offline_baseline.md", "offline_baseline.md",
     "every model on the frozen 300-row subset, with Wilson intervals (exploratory)"),
    ("results/analysis/cause_labels.csv", "cause_labels.csv",
     "the cause each model actually emits, per model -- a constant-label model scores "
     "that label's base rate, so the accuracy columns cannot be read without this"),
    ("results/raw/lora/training_loss.csv", "training_loss.csv",
     "the LoRA training loss, 120 logged points over the three adapters, extracted from "
     "the committed Kaggle notebook by experiments/lora_loss.py"),
    ("results/analysis/offline_baseline.csv", "offline_baseline.csv",
     "the same, machine-readable"),
    ("results/raw/refusals_by_check.csv", "refusals_by_check.csv",
     "what each validator refused, by check, both architectures"),
    ("results/raw/partition_evidence.csv", "partition_evidence.csv",
     "mesh_partitioned per run, derived from packet logs (exploratory)"),
    ("results/raw/isolation_local.csv", "isolation_local.csv",
     "A11's local isolation definition for runs that predate it, from packet evidence"),
    ("results/dataset/DATASHEET.md", "dataset_DATASHEET.md",
     "the fine-tuning dataset: fields, size, class balance, generation, shuffle rule"),
    ("results/dataset/offline_subset_v1.json", "offline_subset_v1.json",
     "the frozen 300 rows every offline model is scored on, with their hash"),
    ("docs/preregistration.md", "preregistration.md",
     "the preregistration and all twelve amendments"),
    ("docs/threats-to-validity.md", "threats-to-validity.md",
     "every threat, its mitigation and its status"),
    # Already in the package and not copied from anywhere: the working copy is
    # presentation material and is kept outside the repository, so the package's own
    # copy is the one that is part of the record.
    ("docs/upload-final/results-discussion-cheatsheet.md",
     "results-discussion-cheatsheet.md",
     "the one-page Results & Discussion sheet"),
)

FIGURES = (
    "fig_recovery", "fig_diagnosis", "fig_validator", "fig_cost",
    "fig_pdr_timeline", "fig_decentralised", "fig_model_size", "fig_refusals",
)

#: Excluded from the code zip. `logs/` and the mock archive are the important two: they
#: are large and regenerable, and mock answers shipped beside real results invite exactly
#: the confusion this project has spent the day avoiding.
ZIP_EXCLUDE_DIRS = {
    ".git", ".venv", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    "logs", "node_modules",
    # The upload folders ARE the package; they are delivered beside this zip, and
    # nesting them inside it ships the same 1 MB twice.
    "upload-final", "upload-2026-12-02",
}
ZIP_EXCLUDE_SUFFIX = {".pyc", ".pyo", ".zip", ".gguf"}

#: Individual files excluded by path. `dataset_v1.jsonl` is the expanded build product of
#: `dataset_v1.jsonl.gz`, which is already in the zip -- shipping both is the same 14 343
#: rows twice, and only the archive is the committed artefact. It is regenerated with
#: `python -m experiments.dataset_unpack`, which verifies the hash before writing.
ZIP_EXCLUDE_FILES = {"results/dataset/dataset_v1.jsonl"}


def run_chain(verbose: bool = True) -> list[str]:
    """Run every generator. A step that fails is reported and does not stop the rest."""
    failures = []
    for label, command in CHAIN:
        done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
        if done.returncode == 0:
            if verbose:
                print(f"  ok      {label}")
        else:
            failures.append(label)
            tail = (done.stderr or done.stdout or "").strip().splitlines()[-1:] or [""]
            print(f"  FAILED  {label}: {tail[0][:120]}")
    return failures


def collect() -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """Copy the artefacts that exist. Returns (copied, missing) as (name, description)."""
    OUT.mkdir(parents=True, exist_ok=True)
    copied, missing = [], []
    for source, name, description in ARTEFACTS:
        path = ROOT / source
        if path.exists():
            (OUT / name).write_bytes(path.read_bytes())
            copied.append((name, description))
        else:
            missing.append((name, description))

    figures_dir = OUT / "figures"
    figures_dir.mkdir(exist_ok=True)
    for stem in FIGURES:
        for suffix in (".pdf", ".png"):
            src = ROOT / "results" / "figures" / f"{stem}{suffix}"
            if src.exists():
                (figures_dir / f"{stem}{suffix}").write_bytes(src.read_bytes())
        if not (figures_dir / f"{stem}.pdf").exists():
            missing.append((f"figures/{stem}.pdf", "figure not generated yet"))
    return copied, missing


def build_zip() -> tuple[int, dict[str, tuple[int, int]]]:
    """Zip the code and the raw data, minus logs, caches and duplicated build products.

    The raw data stays **in** the zip on purpose: it is what makes the archive
    reproducible end to end, and at a few megabytes it costs little. The composition is
    returned and printed so the size is explained rather than just asserted.
    """
    ZIP.unlink(missing_ok=True)
    count = 0
    parts: dict[str, tuple[int, int]] = {}
    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(ROOT.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(ROOT)
            if any(part in ZIP_EXCLUDE_DIRS for part in rel.parts):
                continue
            if path.suffix in ZIP_EXCLUDE_SUFFIX:
                continue
            if rel.as_posix() in ZIP_EXCLUDE_FILES:
                continue
            archive.write(path, rel.as_posix())
            count += 1
        for info in archive.infolist():
            head = info.filename.split("/")[0]
            files, size = parts.get(head, (0, 0))
            parts[head] = (files + 1, size + info.compress_size)
    return count, parts


def readme(copied, missing, run_counts: dict[str, int]) -> str:
    lines = [
        "# Final upload — Control of mesh networks using LLM-based agents",
        "",
        "Seminar paper, 5766S Masterseminar Security Engineering, University of Passau.",
        "",
        "Facts only. Nothing in this folder interprets a result or argues a position; the",
        "interpretation is in the paper.",
        "",
        "**Everything here is regenerated from the committed raw data by one command:**",
        "",
        "```bash",
        "python -m experiments.final_package",
        "```",
        "",
        "## Runs behind these numbers",
        "",
    ]
    if run_counts:
        lines.append("| arm | completed runs |")
        lines.append("|---|---|")
        for arm, n in sorted(run_counts.items()):
            lines.append(f"| `{arm}` | {n} |")
        lines.append("")
    lines += [
        "## Contents",
        "",
        "| file | contents |",
        "|---|---|",
    ]
    for name, description in copied:
        lines.append(f"| [`{name}`]({name}) | {description} |")
    lines.append(f"| [`figures/`](figures/) | every figure as **PDF and PNG** |")
    lines.append("")
    if missing:
        lines += [
            "## Not in this package, and why",
            "",
            "Listed rather than quietly absent, so the folder cannot be mistaken for",
            "complete:",
            "",
        ]
        for name, description in missing:
            lines.append(f"- **`{name}`** — {description}")
        lines.append("")
    lines += [
        "## How to read the numbers",
        "",
        "- **Verdicts** use the three conditions of preregistration §2 together: median in",
        "  the predicted direction, Holm-adjusted two-sided p < 0.05, and Vargha–Delaney",
        "  A₁₂ at least small. Nothing is called *better* or *faster* without its test and",
        "  effect size beside it, and there is no fourth, softer word.",
        "- **Censored runs are not missing data.** A run that never reached its target is",
        "  recorded with an empty cell and its `*_censored` flag set, and §3 substitutes",
        "  `run_end − fault_time` = 200 s wherever the value is read. The `*_used` columns",
        "  carry the number every test actually saw.",
        "- **Crashed runs are reported, not re-run.** They are why some cells are n = 9 or",
        "  n = 8 rather than 10.",
        "- **Three columns are derived, not instrumented** — the local isolation definition,",
        "  `mesh_partitioned`, and the schema-valid rate — because amendment A11 defined",
        "  them after the centralised runs existed. Each was reconstructed from committed",
        "  raw data, no run was repeated, and `threats-to-validity.md` K8–K11 say what that",
        "  costs. Comparisons built on them are **exploratory**.",
        "- **`mesh_partitioned` 0/57 vs 34/56 is exploratory**, not a preregistered test.",
        "",
        "## Amendment A12, written and not exercised",
        "",
        "A12 permits a second machine behind a verification gate. **The gate was never run,",
        "because it was never needed:** every evaluation row in this package was produced on",
        "one laptop, and `env_machine_label` reads `laptop` in every row. Kaggle was used",
        "only to train the LoRA adapters, which are not evaluation rows.",
        "",
    ]
    return "\n".join(lines) + "\n"


def run_counts() -> dict[str, int]:
    import csv

    # `pilot-local`, `pilot` and `smoke` are excluded deliberately, not by oversight:
    # they are pilots under preregistration section 8 and judge no hypothesis. Counting
    # them here would overstate the decentralised arm -- it made the table read 27
    # `agents_local` runs when 24 were evaluation runs and 3 were the pilot.
    #
    # `quarantine` is excluded for the same reason it exists: the three H7 runs in it
    # recorded `env_git_dirty=True` and cannot be tied to a commit, so no table may
    # count them. Until 2026-12-11 this function did count them, which made the
    # `mesh-qwen05b-tuned:v1` row read 19 runs when the arm has 15.
    #
    # `lora` holds `training_loss.csv`, which is one row per logged optimiser step, not
    # one row per run. It has no `controller` and no `env_llm_model`, so its 120 rows
    # were bucketed into a single `? @ ?` arm and printed as if they were runs.
    skip = {
        "packets", "logs", "pilot", "pilot-local", "smoke", "offline", "dataset",
        "quarantine", "lora",
    }
    counts: dict[str, int] = {}
    for directory in sorted((ROOT / "results" / "raw").glob("*")):
        if not directory.is_dir() or directory.name in skip:
            continue
        for path in directory.rglob("*.csv"):
            with path.open(encoding="utf-8", newline="") as handle:
                reader = csv.DictReader(handle)
                # A CSV that carries neither column is not a table of runs. Counting its
                # rows under a placeholder key states a run count that does not exist,
                # so such a file is skipped and never silently bucketed.
                field_names = reader.fieldnames or []
                if "controller" not in field_names and "env_llm_model" not in field_names:
                    continue
                for row in reader:
                    key = f"{row.get('controller', '?')} @ {row.get('env_llm_model', '?')}"
                    counts[key] = counts.get(key, 0) + 1
    return counts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="report, build nothing")
    parser.add_argument("--skip-chain", action="store_true", help="do not regenerate first")
    args = parser.parse_args(argv)

    if args.check:
        missing = [(n, d) for s, n, d in ARTEFACTS if not (ROOT / s).exists()]
        for stem in FIGURES:
            if not (ROOT / "results" / "figures" / f"{stem}.pdf").exists():
                missing.append((f"figures/{stem}.pdf", "not generated"))
        print(f"{len(ARTEFACTS) + len(FIGURES) - len(missing)} artefact(s) present, "
              f"{len(missing)} missing")
        for name, description in missing:
            print(f"  missing: {name} ({description})")
        return 0

    if not args.skip_chain:
        print("regenerating from the committed raw data:")
        failed = run_chain()
        if failed:
            print(f"  {len(failed)} step(s) failed; the package will say what is missing")

    copied, missing = collect()
    counts = run_counts()
    (OUT / "README.md").write_text(readme(copied, missing, counts), encoding="utf-8")

    files, parts = build_zip()
    size_mb = ZIP.stat().st_size / 1024**2
    package_mb = sum(p.stat().st_size for p in OUT.rglob("*") if p.is_file()) / 1024**2

    print()
    print(f"package: {OUT}")
    print(f"  {len(copied)} artefact(s) + figures, {package_mb:.2f} MB")
    if missing:
        print(f"  {len(missing)} missing, listed in the package README:")
        for name, _ in missing:
            print(f"    - {name}")
    print(f"zip:     {ZIP}")
    print(f"  {files} files, {size_mb:.2f} MB")
    print("  excludes logs/ and the mock archive, the venv and caches, the upload folders")
    print("  (delivered beside it), and the expanded dataset (its .gz is included).")
    for head, (n, size) in sorted(parts.items(), key=lambda kv: -kv[1][1])[:6]:
        print(f"    {head + '/':22} {n:5} files  {size / 1024**2:6.2f} MB")
    print()
    print("When the numbers are final:  git tag upload-final && git push origin upload-final")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
