"""Build the 02.12 upload tables from committed results only.

Produces, under ``docs/upload-2026-12-02/``:

  raw_results_table.csv   one row per ATTEMPTED run (420), crashed runs included
  raw_results_table.md    the same rows, narrower column set so it stays readable
  hypothesis_summary.csv  one row per preregistered comparison
  hypothesis_summary.md   the same, plus n per cell, medians, ranges and Wilson CIs

Every number is read from ``results/raw/`` or ``results/analysis/``. Nothing is
recomputed by a second implementation except the Wilson interval, which the analysis
layer does not produce. Run:

    python -m experiments.upload_tables
"""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
#: The per-run CSVs, not `all_runs.csv`.
#:
#: `all_runs.csv` is rebuilt by `combine()` only when a batch **finishes**, so during a
#: running batch it is stale -- it reported 413 rows while 418 existed on disk. The
#: per-run directory is written one file per run as each completes, so it is always
#: current, and it is also what `experiments.analyze` reads. Two generators disagreeing
#: about how many runs exist is exactly the kind of discrepancy that makes a results
#: table impossible to defend.
RAW = REPO / "results" / "raw" / "runs"
#: The H6/H7 model arms, each of which the runner writes into its own directory with its
#: own combined CSV. They cannot share `all_runs.csv` with H5: a run_id does not name the
#: model, so the 0.5B, 1.5B and 3B runs of one cell all carry the same id and the runner
#: would skip -- or overwrite -- whichever came second.
EXTRA_RAW = sorted((REPO / "results" / "raw").glob("h6-*_all_runs.csv")) + sorted(
    (REPO / "results" / "raw").glob("h7-*_all_runs.csv")
)
INCOMPLETE = REPO / "results" / "analysis" / "incomplete.csv"
COMPARISONS = REPO / "results" / "analysis" / "comparisons.csv"
SUMMARY = REPO / "results" / "analysis" / "summary.json"
OUT = REPO / "docs" / "upload-2026-12-02"

PRIMARY_TOPOLOGY = "4x4_grid"
CONTROLLER_ORDER = [
    "fixed",
    "rules",
    "best_static",
    "agents",
    "agents_no_validator",
    "single_agent",
]
SCENARIO_ORDER = ["S1", "S2", "S3", "S4", "S5", "S6", "N0"]

# Columns kept in the raw CSV, in this order.
RAW_COLUMNS = [
    "run_id", "status", "topology", "scenario", "controller", "seed",
    "pdr", "pdr_before_fault", "pdr_after_fault", "mean_delay_s",
    "recovery_time_s", "recovery_censored", "recovery_time_s_used",
    "diagnoses_made", "diagnoses_correct", "abstentions", "diagnosis_accuracy",
    "time_to_isolate_s", "isolate_censored", "time_to_isolate_s_used",
    # A11's LOCAL isolation definition: time until NO honest node routes data through
    # the attacker. The stricter of the two, and the one H5a is judged on, for BOTH arms.
    "time_to_isolate_local_s", "isolate_local_censored", "time_to_isolate_local_s_used",
    "false_accusations", "false_accusation_blast", "mesh_partitioned",
    # The decentralised arm's own columns. Blank for every centralised run, which is
    # correct rather than missing: a centralised controller has no per-node validator
    # and wakes no nodes.
    "local_rejections", "local_rejections_by_check",
    "nodes_woken_total", "mean_nodes_woken",
    "local_diagnoses_scored", "local_diagnoses_correct", "local_diagnosis_accuracy",
    "unsafe_changes_applied", "plans_blocked", "validator_rejections",
    "validator_enforced", "actions_applied", "decision_points",
    "control_overhead_bytes", "overhead_ratio",
    "llm_calls", "prompt_tokens", "completion_tokens", "planner_retries",
    "malformed_answers", "decision_latency_s", "wall_clock_s",
    "env_llm_model", "env_git_commit_short", "error",
]

# Narrower set for the markdown rendering.
MD_COLUMNS = [
    "run_id", "status", "scenario", "controller", "seed", "pdr",
    "recovery_time_s_used", "recovery_censored", "diagnosis_accuracy",
    "time_to_isolate_s_used", "isolate_censored", "false_accusations",
    "unsafe_changes_applied", "llm_calls", "error",
]


def censored(row: dict[str, str], flag: str) -> bool:
    """The flags are written as 0/1, not True/False."""
    raw_value = row.get(flag, "")
    try:
        return float(raw_value) > 0.0
    except (TypeError, ValueError):
        return False


def analysed_value(src: dict[str, str], metric: str, flag: str) -> str:
    """The value the tests actually use: the section 3 bound when censored.

    A censored run is written with an EMPTY metric cell and its flag set; section 3
    substitutes ``run_end - fault_time`` where the value is read. Spelling that out
    here means the upload table shows the number every test saw.
    """
    if censored(src, flag):
        try:
            bound = float(src["duration_s"]) - float(src["fault_time_s"])
        except (KeyError, TypeError, ValueError):
            return ""
        return f"{bound:g}"
    return src.get(metric, "")


def read_csv(path: Path) -> list[dict[str, str]]:
    """Rows from one CSV, or from every CSV under a directory."""
    if path.is_dir():
        rows: list[dict[str, str]] = []
        for file in sorted(path.rglob("*.csv")):
            with file.open(encoding="utf-8", newline="") as handle:
                rows.extend(csv.DictReader(handle))
        return rows
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def sort_key(row: dict[str, str]) -> tuple:
    scen = row.get("scenario", "")
    ctrl = row.get("controller", "")
    try:
        seed = int(row.get("seed") or 0)
    except ValueError:
        seed = 0
    return (
        row.get("topology", "") != PRIMARY_TOPOLOGY,
        SCENARIO_ORDER.index(scen) if scen in SCENARIO_ORDER else 99,
        CONTROLLER_ORDER.index(ctrl) if ctrl in CONTROLLER_ORDER else 99,
        seed,
    )


def build_raw_rows() -> list[dict[str, str]]:
    """One row per attempted run, every arm: completed runs plus the ones that crashed.

    Reads `all_runs.csv` **and** each H6/H7 model arm's own combined CSV, because those
    arms live in separate directories (see `EXTRA_RAW`). Rows are de-duplicated on
    `(run_id, model)` rather than `run_id`: the three size arms of one cell share an id,
    and keying on the id alone would silently drop two of the three.
    """
    rows: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for source in [RAW, *EXTRA_RAW]:
        for src in read_csv(source):
            key = (src.get("run_id", ""), src.get("env_llm_model", ""))
            if not key[0] or key in seen:
                continue
            seen.add(key)
            row = {col: src.get(col, "") for col in RAW_COLUMNS}
            row["run_id"] = src["run_id"]
            row["status"] = "completed"
            row["error"] = ""
            row["recovery_time_s_used"] = analysed_value(
                src, "recovery_time_s", "recovery_censored")
            row["time_to_isolate_s_used"] = analysed_value(
                src, "time_to_isolate_s", "isolate_censored")
            row["time_to_isolate_local_s_used"] = analysed_value(
                src, "time_to_isolate_local_s", "isolate_local_censored")
            rows.append(row)

    for src in read_csv(INCOMPLETE):
        row = {col: "" for col in RAW_COLUMNS}
        row["run_id"] = src["run_id"]
        row["status"] = "crashed"
        row["topology"] = PRIMARY_TOPOLOGY
        row["scenario"] = src["scenario"]
        row["controller"] = src["controller"]
        row["seed"] = src["seed"]
        row["env_llm_model"] = "mesh-qwen3b:v1"
        row["error"] = src["error"]
        rows.append(row)

    rows.sort(key=sort_key)
    return rows


def md_table(rows: list[dict[str, str]], columns: list[str]) -> list[str]:
    out = ["| " + " | ".join(columns) + " |", "|" + "|".join(["---"] * len(columns)) + "|"]
    for row in rows:
        cells = [str(row.get(col, "")).replace("|", "\\|") for col in columns]
        out.append("| " + " | ".join(cells) + " |")
    return out


def wilson(successes: int, total: int, z: float = 1.959963985) -> tuple[float, float]:
    """Wilson score interval for a binomial proportion. (lo, hi), 95 % by default."""
    if total == 0:
        return (float("nan"), float("nan"))
    p = successes / total
    denom = 1.0 + z * z / total
    centre = (p + z * z / (2 * total)) / denom
    half = (z / denom) * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total))
    return (max(0.0, centre - half), min(1.0, centre + half))


def cell_counts(raw: list[dict[str, str]]) -> dict[tuple[str, str], int]:
    counts: dict[tuple[str, str], int] = {}
    for row in raw:
        if row["topology"] != PRIMARY_TOPOLOGY or row["status"] != "completed":
            continue
        key = (row["scenario"], row["controller"])
        counts[key] = counts.get(key, 0) + 1
    return counts


def metric_values(raw: list[dict[str, str]], scenario: str, controller: str,
                  metric: str) -> list[float]:
    out = []
    for row in raw:
        if (row["topology"] != PRIMARY_TOPOLOGY or row["status"] != "completed"
                or row["controller"] != controller):
            continue
        if scenario is not None and row["scenario"] != scenario:
            continue
        raw_value = row.get(metric, "")
        if raw_value in ("", None):
            continue
        out.append(float(raw_value))
    return out


def s6_diagnosis_pool(raw: list[dict[str, str]], controller: str) -> tuple[int, int]:
    """Pooled (correct, made) diagnosis counts over the S6 runs of one controller."""
    correct = made = 0
    for row in raw:
        if (row["topology"] != PRIMARY_TOPOLOGY or row["status"] != "completed"
                or row["scenario"] != "S6" or row["controller"] != controller):
            continue
        correct += int(float(row.get("diagnoses_correct") or 0))
        made += int(float(row.get("diagnoses_made") or 0))
    return correct, made


def fmt(value: float, places: int = 4) -> str:
    if value != value:  # NaN
        return "n/a"
    return f"{value:.{places}g}"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    raw = build_raw_rows()
    comparisons = read_csv(COMPARISONS)
    summary = json.loads(SUMMARY.read_text(encoding="utf-8"))

    completed = sum(1 for r in raw if r["status"] == "completed")
    crashed = sum(1 for r in raw if r["status"] == "crashed")

    # ---------------- raw results table ----------------
    with (OUT / "raw_results_table.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=RAW_COLUMNS)
        writer.writeheader()
        writer.writerows(raw)

    censored_rec = sum(1 for r in raw if censored(r, "recovery_censored"))
    censored_iso = sum(1 for r in raw if censored(r, "isolate_censored"))

    lines = [
        "# Raw results — one row per attempted run",
        "",
        f"Generated by `python -m experiments.upload_tables` from "
        f"`results/raw/all_runs.csv` and `results/analysis/incomplete.csv`. "
        f"Authoritative machine-readable copy: `raw_results_table.csv` "
        f"(all {len(RAW_COLUMNS)} columns).",
        "",
        f"- **{len(raw)} attempted runs**: {completed} completed, {crashed} crashed.",
        f"- **Recovery time: {censored_rec} of {len(raw)} runs censored at 200 s.**",
        f"- **Time to isolate: {censored_iso} of {len(raw)} runs censored at 200 s.**",
        f"  (Both counts are out of the {completed} runs that completed; a crashed run "
        "has no value to censor.) A censored run never reached its target, so its raw "
        "cell is written EMPTY with its `*_censored` flag set to 1, and preregistration "
        "§3 substitutes `run_end - fault_time` = 200 s where the value is read. The "
        "`*_used` columns carry that substituted number, i.e. the value every test "
        "actually saw.",
        "- A crashed run has no metrics: its cells are empty and its `error` column "
        "carries the exception. The 7 crashed runs are the reason the per-cell sample "
        "sizes are not 10 everywhere.",
        "- **Three columns are DERIVED, not measured during the run, and are marked here "
        "so the distinction travels with the data.** The centralised runs were produced "
        "at commit `ff6cb5e`, before amendment A11 defined these measurements, so they "
        "were reconstructed afterwards from the **committed raw data** — no run was "
        "repeated and no raw file was rewritten. `time_to_isolate_local_s` / "
        "`isolate_local_censored`: censored where the packet logs show data still being "
        "dropped at the attacker at the end of the run, so the event demonstrably never "
        "happened (`experiments/isolation_local.py`; runs whose evidence stops earlier "
        "are left unscored rather than assumed). `mesh_partitioned`: a `no_route` drop "
        "after the fault, minus the cells where the action-free `fixed` control is also "
        "cut off, which is A11.1's \"a route existed in the unfiltered graph\" measured "
        "rather than assumed (`experiments/partition_evidence.py`). Any comparison built "
        "on these is **exploratory**.",
        "- Blank numeric cells in completed runs mean the metric was not defined for "
        "that run (for example, `time_to_isolate_s` in a scenario with no attacker).",
        "",
        "## All attempted runs",
        "",
    ]
    lines += md_table(raw, MD_COLUMNS)
    (OUT / "raw_results_table.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # ---------------- hypothesis summary ----------------
    with (OUT / "hypothesis_summary.csv").open("w", encoding="utf-8", newline="") as fh:
        cols = ["hypothesis", "comparison", "median_a", "median_b", "n_a", "n_b",
                "u", "p", "p_holm", "a12", "effect", "verdict", "method"]
        writer = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(comparisons)

    counts = cell_counts(raw)
    verdicts = {h["id"]: h.get("verdict", "") for h in summary.get("hypotheses", [])}

    out = [
        "# Results — every preregistered hypothesis",
        "",
        f"Model `mesh-qwen3b:v1`, topology `{PRIMARY_TOPOLOGY}`, seeds 1–10. "
        f"Code commit `{', '.join(summary.get('git_commits') or [])}`. "
        f"Analysis generated {summary.get('generated_at_utc')}.",
        "",
        "Statistics as preregistered in §5: two-sided Mann–Whitney U, Vargha–Delaney "
        "A12, alpha = 0.05, Holm correction within each hypothesis family. A comparison "
        "counts as **supported** only if the median is in the predicted direction, the "
        "Holm-adjusted p < 0.05, and |A12| is at least small (≥ 0.56 or ≤ 0.44).",
        "",
        "## Runs per cell",
        "",
        "The 7 crashed runs fall in four cells. Every test below uses the sample sizes "
        "shown here, not 10 per cell.",
        "",
    ]
    header = ["controller"] + SCENARIO_ORDER
    out.append("| " + " | ".join(header) + " |")
    out.append("|" + "|".join(["---"] * len(header)) + "|")
    for ctrl in CONTROLLER_ORDER:
        cells = [ctrl]
        for scen in SCENARIO_ORDER:
            n = counts.get((scen, ctrl), 0)
            cells.append(f"**{n}**" if n != 10 else str(n))
        out.append("| " + " | ".join(cells) + " |")
    out += [
        "",
        "Bold marks a cell below 10: `agents` S4 = 9 and S5 = 8; "
        "`agents_no_validator` S4 = 7 and S6 = 9.",
        "",
        "## Comparisons, per hypothesis",
        "",
    ]

    by_hyp: dict[str, list[dict[str, str]]] = {}
    for row in comparisons:
        by_hyp.setdefault(row["hypothesis"], []).append(row)

    # Driven by what the analysis actually produced, not a hardcoded list. It WAS
    # hardcoded to H1-H4, so when amendment A11 added H5-H7 the comparisons reached the
    # CSV and were silently absent from the markdown -- the human-readable half of the
    # deliverable quietly disagreed with the machine-readable half.
    order = [h["id"] for h in summary.get("hypotheses", [])]
    for hyp in order or ["H1", "H2", "H3", "H4"]:
        rows = by_hyp.get(hyp, [])
        entry = next((h for h in summary.get("hypotheses", []) if h["id"] == hyp), {})
        out.append(f"### {hyp} — overall verdict: **{verdicts.get(hyp, 'n/a')}**")
        out.append("")
        if entry.get("question"):
            out.append(f"*{entry['question']}*")
            out.append("")
        if entry.get("rule"):
            out.append(f"**Verdict rule.** {entry['rule']}")
            out.append("")
        for note in entry.get("notes", []):
            out.append(f"- {note}")
        if entry.get("notes"):
            out.append("")
        if not rows:
            out.append(
                "_No comparison could be computed yet: see the notes above for which "
                "cells are missing. Reported as incomplete rather than omitted._"
            )
            out.append("")
            continue
        out.append(
            "`median_a` and `median_b` are **per-run medians** — the median over runs of "
            "each run's own value. They are not pooled proportions."
        )
        out.append("")
        cols = ["comparison", "median_a", "median_b", "n_a", "n_b", "u", "p",
                "p_holm", "a12", "effect", "verdict"]
        shown = []
        for row in rows:
            copy = dict(row)
            for key in ("p", "p_holm", "a12", "median_a", "median_b", "u"):
                try:
                    copy[key] = f"{float(row[key]):.4g}"
                except (KeyError, TypeError, ValueError):
                    pass
            shown.append(copy)
        out += md_table(shown, cols)
        out.append("")

    # Wilson CIs for S6 diagnosis accuracy
    pool_agents = s6_diagnosis_pool(raw, "agents")
    pool_rules = s6_diagnosis_pool(raw, "rules")
    med_agents = next(
        (r["median_a"] for r in by_hyp.get("H1", []) if "agents vs rules" in r["comparison"]),
        "n/a",
    )
    med_rules = next(
        (r["median_b"] for r in by_hyp.get("H1", []) if "agents vs rules" in r["comparison"]),
        "n/a",
    )
    out += [
        "## S6 diagnosis accuracy — the two different numbers, each labelled",
        "",
        "S6 diagnosis accuracy is reported two ways. They are different quantities and "
        "neither replaces the other, so every S6 number below says which it is.",
        "",
        "| | quantity | agents | rules |",
        "|---|---|---|---|",
        f"| **per-run median** (the preregistered test statistic for H1) | median over "
        f"runs of each run's own accuracy | **{med_agents}** | **{med_rules}** |",
        f"| **pooled proportion** (descriptive, with the Wilson interval) | all correct "
        f"diagnoses / all diagnoses made, over the S6 runs | "
        f"**{pool_agents[0] / pool_agents[1]:.4f}** | "
        f"**{pool_rules[0] / pool_rules[1]:.4f}** |",
        "",
        "The two disagree for `rules` and the difference is worth stating out loud: "
        f"**the per-run median is {med_rules}, while the pooled proportion is "
        f"{pool_rules[0] / pool_rules[1]:.4f}** — `rules` named the compound cause "
        f"correctly in exactly **{pool_rules[0]} of {pool_rules[1]}** diagnoses, not in "
        "none of them. H1's verdict rests on the per-run median, which is the "
        "preregistered statistic.",
        "",
        "### Wilson 95 % intervals on the **pooled proportion**",
        "",
        "A Wilson interval is defined for a proportion, so it is computed on the pooled "
        "per-diagnosis counts, never on the per-run medians.",
        "",
        "| arm | runs | diagnoses made | correct | **pooled proportion** | Wilson 95 % CI |",
        "|---|---|---|---|---|---|",
    ]
    for ctrl in ["agents", "rules", "single_agent", "agents_no_validator"]:
        correct, made = s6_diagnosis_pool(raw, ctrl)
        n_runs = counts.get(("S6", ctrl), 0)
        if made == 0:
            out.append(f"| `{ctrl}` | {n_runs} | 0 | 0 | n/a | n/a |")
            continue
        lo, hi = wilson(correct, made)
        out.append(
            f"| `{ctrl}` | {n_runs} | {made} | {correct} | {correct / made:.4f} | "
            f"[{lo:.4f}, {hi:.4f}] |"
        )

    out += [
        "",
        "## Censoring",
        "",
        f"**Recovery time: {censored_rec} of {len(raw)} runs censored at 200 s.**",
        "",
        f"**Time to isolate: {censored_iso} of {len(raw)} runs censored at 200 s.**",
        "",
        f"Both counts are out of the {completed} runs that completed, of {len(raw)} "
        "attempted; a crashed run has no value to censor. A censored run is stored with "
        "an empty metric cell and its flag set to 1, and the `recovery_time_s_used` and "
        "`time_to_isolate_s_used` columns of the raw table carry the substituted 200 s, "
        "so the table shows the values the tests saw. Censored runs are all tied at the "
        "maximum, which is why the tests are rank-based.",
        "",
        "The per-run flags are in `raw_results_table.csv`.",
        "",
    ]
    (OUT / "hypothesis_summary.md").write_text("\n".join(out) + "\n", encoding="utf-8")

    print(f"wrote 4 files to {OUT}")
    print(f"  raw_results_table.csv/.md : {len(raw)} rows "
          f"({completed} completed, {crashed} crashed)")
    print(f"  hypothesis_summary.csv/.md: {len(comparisons)} comparisons")
    for ctrl in ["agents", "rules"]:
        correct, made = s6_diagnosis_pool(raw, ctrl)
        if made:
            lo, hi = wilson(correct, made)
            print(f"  Wilson S6 {ctrl}: {correct}/{made} = {correct/made:.4f} "
                  f"[{lo:.4f}, {hi:.4f}]")
        else:
            print(f"  Wilson S6 {ctrl}: 0/{made} -> n/a")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
