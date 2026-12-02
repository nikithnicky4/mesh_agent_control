"""Turn ``results/raw`` into the paper's tables and the preregistered verdicts.

Usage::

    .venv\\Scripts\\python.exe -m experiments.analyze
    .venv\\Scripts\\python.exe -m experiments.analyze --runs results/raw/pilot --out results/analysis/pilot

This module **reads** raw data and never writes into ``results/raw``: raw data is never
deleted or edited (CLAUDE.md), so every table here is a derived artefact that can be
regenerated from the CSVs at any time.

Nothing here chooses a comparison, a metric or a direction. All of that is fixed by
``docs/preregistration.md`` section 2 (hypotheses and refutation rules), section 3
(metric definitions), section 5 (statistics) and amendment A9 (how H2's ten comparisons
combine), and this file is a transcription of those sections. The three verdict words --
*supported*, *not supported*, *refuted* -- come from :class:`experiments.stats.Comparison`,
which applies conditions (a) median direction, (b) Holm-adjusted p < alpha, and (c) at
least a small A12, together.

Section 3's **censoring substitution** is applied in :func:`numbers`: for recovery time
and time to isolate, a run that never reached the event enters the sample at
``run_end - fault_time`` rather than dropping out of it. See the deviation note dated
2026-11-24 in ``docs/methodology-notes.md``.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Sequence

from experiments.stats import ALPHA, Comparison, compare, describe, holm

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_RUNS = ROOT / "results" / "raw" / "runs"

# The arms are named once, in experiments/arms.py, because every tool that kept its
# own default got the list wrong at least once -- always silently. See that module.
from experiments.arms import ARM_DIRS, default_run_dirs  # noqa: E402
DEFAULT_OUT = ROOT / "results" / "analysis"

#: The confirmatory topology (preregistration section 4). Everything else is generalisation.
PRIMARY_TOPOLOGY = "4x4_grid"
#: The six fault scenarios of the confirmatory matrix, in order.
CONFIRMATORY_SCENARIOS: tuple[str, ...] = ("S1", "S2", "S3", "S4", "S5", "S6")
#: H2 covers S1-S5 only: S6 is H1's scenario (section 2).
H2_SCENARIOS: tuple[str, ...] = ("S1", "S2", "S3", "S4", "S5")
#: The negative control is run as its own scenario for every controller.
NEGATIVE_CONTROL = "N0"
#: Order used in every descriptive table.
CONTROLLERS: tuple[str, ...] = (
    "fixed",
    "rules",
    "best_static",
    "agents",
    "agents_no_validator",
    "single_agent",
    # The local arm belongs in the descriptive and cost tables too: without it
    # descriptives.csv described six of the seven arms and the decentralised result had no
    # per-scenario medians to cite. It is LAST so the centralised rows keep their order.
    #
    # It is also the only controller shared by more than one model -- the H6 and H7 arms
    # are all `agents_local` -- so the tables that iterate this tuple narrow to
    # MODEL_3B. See `_table_runs`.
    "agents_local",
)
#: Scenarios whose controllers are woken in only 2-3 runs out of 10 (amendment A8).
WEAK_SCENARIOS: frozenset[str] = frozenset({"S1", "S3"})


# --------------------------------------------------------------------------- loading


def load_rows(*paths: Path) -> list[dict[str, str]]:
    """Every run row under each ``path``: a combined CSV, or a directory of per-run CSVs.

    Sub-directories are searched too, so a batch directory with its own ``runs/``
    folder loads as one set. Rows are de-duplicated because a resumable matrix writes
    both per-run CSVs and a combined one, and loading a batch directory would otherwise
    count every run twice.

    **The de-duplication key is (run_id, model), not run_id alone, and that is load
    bearing.** ``RunSpec.run_id`` is ``{topology}_{scenario}_{controller}_seed{NN}`` --
    it does **not** name the model. H6 and H7 hold the architecture fixed and vary the
    model, so the 0.5B, 1.5B and 3B runs of one cell all share a single run_id. Keyed on
    run_id alone, loading H5's directory together with H6's arms silently **discarded**
    every 0.5B and 1.5B row as a duplicate of the 3B one, and H6 would have been computed
    from one arm against itself.

    Several paths are accepted for the same reason: each model arm has to be run into its
    own ``--out`` directory, because the runner skips a cell whose CSV already exists and
    H5's 3B rows already occupy those filenames.
    """
    files: list[Path] = []
    for path in paths:
        if path.is_file():
            files.append(path)
        else:
            files.extend(sorted(p for p in path.rglob("*.csv") if p.is_file()))
    rows: dict[tuple[str, str], dict[str, str]] = {}
    for file in files:
        with file.open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                run_id = row.get("run_id", "")
                if not run_id:
                    continue
                rows.setdefault((run_id, row.get("env_llm_model", "")), row)
    return list(rows.values())


#: The two metrics section 3 censors, mapped to the column that flags a censored run.
#: Section 3, *recovery time*: "a run that never reaches it is recorded as the maximum
#: possible value, ``run_end - fault_time`` = 200 s, and counted separately as censored";
#: *time to isolate* is defined as "censored at 200 s, as above". The runner writes those
#: runs as a blank cell plus a flag, so the substitution has to happen here.
CENSORED_METRICS: dict[str, str] = {
    "recovery_time_s": "recovery_censored",
    "time_to_isolate_s": "isolate_censored",
    # The local definition of time to isolate (amendment A11, H5a): the first moment
    # no honest node routes data through the attacker. Censored on the same bound.
    "time_to_isolate_local_s": "isolate_local_censored",
}


def _float(raw: object) -> float | None:
    """``raw`` as a float, or ``None`` if it is blank, absent or not a number."""
    if raw in ("", None):
        return None
    try:
        return float(raw)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def censoring_bound(row: dict[str, str]) -> float | None:
    """The value section 3 substitutes for a censored run: ``run_end - fault_time``.

    Read from the row rather than hard-coded at 200 s, so a batch with a different run
    length or fault time still gets the bound section 3 defines rather than this
    design's number.
    """
    duration = _float(row.get("duration_s"))
    fault = _float(row.get("fault_time_s"))
    if duration is None or fault is None:
        return None
    return duration - fault


def is_censored(row: dict[str, str], metric: str) -> bool:
    """Whether this run is a censored observation of ``metric`` (section 3)."""
    flag = CENSORED_METRICS.get(metric)
    if flag is None:
        return False
    return (_float(row.get(flag)) or 0.0) > 0.0


#: Where `experiments.schema_valid` writes the A11.1 schema-valid rates that H6 and
#: H7 are judged on. Not a run CSV column -- see that module for why.
DEFAULT_SCHEMA_VALID = ROOT / "results" / "raw" / "schema_valid.csv"

#: Where `experiments.isolation_local` writes the LOCAL isolation definition for runs
#: produced before that metric existed. Also not a run CSV column -- see that module.
DEFAULT_ISOLATION_LOCAL = ROOT / "results" / "raw" / "isolation_local.csv"

#: Where `experiments.partition_evidence` writes A11.1's `mesh_partitioned` for the
#: centralised runs, which predate that measurement too.
DEFAULT_PARTITION = ROOT / "results" / "raw" / "partition_evidence.csv"


def apply_partition_evidence(
    rows: list[dict[str, str]], path: Path = DEFAULT_PARTITION
) -> int:
    """Fill in A11.1's ``mesh_partitioned`` for runs produced before it existed.

    A11.1 defines the measurement and says it is "Reported for **both** architectures".
    The decentralised runner computes it; the centralised runs predate it.
    ``experiments.partition_evidence`` recovers it from the packet logs -- a packet
    dropped with ``no_route`` after the fault is a direct observation that a node could
    not reach the gateway -- and subtracts the cells where the ``fixed`` control is also
    disconnected, since ``fixed`` applies no actions and so cannot split anything. That
    subtraction is A11.1's "while a route existed in the unfiltered graph", measured.

    Never overwrites a value the runner measured, and never rewrites a raw CSV.
    """
    if not path.exists():
        return 0
    sidecar: dict[str, str] = {}
    with path.open(encoding="utf-8", newline="") as handle:
        for entry in csv.DictReader(handle):
            run_id = entry.get("run_id") or ""
            value = entry.get("mesh_partitioned")
            if run_id and value not in (None, ""):
                sidecar[run_id] = value
    filled = 0
    for row in rows:
        if (row.get("mesh_partitioned") or "") != "":
            continue
        value = sidecar.get(row.get("run_id", ""))
        if value is None:
            continue
        row["mesh_partitioned"] = value
        filled += 1
    return filled


def apply_isolation_local(
    rows: list[dict[str, str]], path: Path = DEFAULT_ISOLATION_LOCAL
) -> int:
    """Fill in A11's LOCAL isolation metric for rows produced before it existed.

    **Why this is needed at all.** A11 judges H5a on the local definition applied to
    **both** arms, but the centralised runs were produced at commit ``ff6cb5e``, before
    that metric was written, so all 67 ``agents`` rows have it blank. Without these
    values H5a -- and with it the whole H5 verdict -- cannot be computed.

    **What is filled in, and on what evidence.** ``experiments.isolation_local`` measures,
    from the committed packet logs, the last moment data was dropped *at* the attacker. A
    node can only drop data it was asked to forward, so that is a direct observation that
    honest nodes were still routing through the attacker at that moment. Where it happens
    at the very end of the run, the local-definition event demonstrably never occurred and
    the run is censored -- section 3's ordinary treatment of an event that did not happen.
    Where the evidence stops earlier, that module scores nothing, and nothing is filled in
    here either.

    **It never overwrites a measured value**, and it never touches the raw CSVs: the
    sidecar is joined in memory, so the files on disk stay exactly as the runner wrote
    them. Returns how many rows were filled, so the caller can report it.
    """
    if not path.exists():
        return 0
    sidecar: dict[str, dict[str, str]] = {}
    with path.open(encoding="utf-8", newline="") as handle:
        for entry in csv.DictReader(handle):
            run_id = entry.get("run_id") or ""
            if run_id and str(entry.get("isolate_local_censored") or "") != "":
                sidecar[run_id] = entry
    filled = 0
    for row in rows:
        entry = sidecar.get(row.get("run_id", ""))
        if entry is None:
            continue
        if (row.get("time_to_isolate_local_s") or "") != "":
            continue
        if (row.get("isolate_local_censored") or "") != "":
            continue
        row["isolate_local_censored"] = entry["isolate_local_censored"]
        row.setdefault("time_to_isolate_local_s", "")
        filled += 1
    return filled


#: ``{topology}_{scenario}_{controller}_seed{NN}``, the id every run is written under.
RUN_ID = re.compile(r"^(?P<topology>.+)_(?P<scenario>S\d|N0)_(?P<controller>.+)_seed(?P<seed>\d+)$")


def manifest_path(path: Path) -> Path | None:
    """The manifest file that records the runs in ``path``, or None.

    Three shapes, in order, because the runner writes two of them and the third is the
    historical layout:

      1. ``path`` is itself a manifest file.
      2. ``path/manifest.jsonl`` -- a batch that wrote its own directory.
      3. ``path.parent/<name>_manifest.jsonl`` -- what ``--out <dir>`` produces, and so
         where each H6/H7 model arm keeps its manifest.
      4. ``path.parent/manifest.jsonl`` -- the default batch's manifest, beside
         ``results/raw/runs``.

    **Why 3 must be tried before 4.** An arm directory has no manifest inside it, so
    without the sibling rule every arm fell through to 4 and resolved to the *main*
    manifest. Three run directories then loaded the same file, and its 7 incomplete runs
    were reported as 21. The manifest records no model, so that triple-count cannot be
    removed by de-duplicating on ``run_id`` either: the same ``run_id`` legitimately
    exists once per arm. Resolving each arm to its own file is the fix; the caller then
    loads each distinct file once.
    """
    if path.is_file():
        return path
    for candidate in (
        path / "manifest.jsonl",
        path.parent / f"{path.name}_manifest.jsonl",
        path.parent / "manifest.jsonl",
    ):
        if candidate.is_file():
            return candidate
    return None


def load_manifest(path: Path) -> list[dict[str, object]]:
    """Every line of the runner's ``manifest.jsonl``, or ``[]`` if there is none.

    The manifest is the only record of a run that produced **no** CSV, so it is the only
    place an incomplete run can be counted. Rows are de-duplicated on ``run_id``, keeping
    the last, because a resumed batch appends.
    """
    candidate = manifest_path(path)
    if candidate is None:
        return []
    seen: dict[str, dict[str, object]] = {}
    for line in candidate.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        run_id = str(entry.get("run_id", ""))
        if run_id:
            seen[run_id] = entry
    return list(seen.values())


def incomplete_runs(
    manifest: Sequence[dict[str, object]], topology: str = PRIMARY_TOPOLOGY
) -> list[dict[str, object]]:
    """The runs that were attempted and produced no row, one record each.

    A crashed run is a result, not a gap in the data: it is a run in which an arm failed
    to produce a decision at all. It cannot enter a metric -- there is no run to measure
    -- so it is reported separately, with the error that ended it, and the affected cell
    carries its reduced n. The preregistration has no rule for re-running these, and the
    freeze rule forbids inventing one after the results are known, so none were re-run.
    """
    out: list[dict[str, object]] = []
    for entry in manifest:
        if str(entry.get("status", "ok")) == "ok":
            continue
        match = RUN_ID.match(str(entry.get("run_id", "")))
        if match is None or match["topology"] != topology:
            continue
        out.append(
            {
                "run_id": entry.get("run_id", ""),
                "scenario": match["scenario"],
                "controller": match["controller"],
                "seed": int(match["seed"]),
                "error": str(entry.get("error", "")).strip(),
            }
        )
    return sorted(out, key=lambda r: (str(r["controller"]), str(r["scenario"]), r["seed"]))


def attempted_runs(
    manifest: Sequence[dict[str, object]], topology: str = PRIMARY_TOPOLOGY
) -> dict[str, int]:
    """How many runs were *attempted* per controller, completed or not."""
    out: dict[str, int] = {}
    for entry in manifest:
        match = RUN_ID.match(str(entry.get("run_id", "")))
        if match is None or match["topology"] != topology:
            continue
        out[match["controller"]] = out.get(match["controller"], 0) + 1
    return out


def numbers(rows: Iterable[dict[str, str]], metric: str) -> list[float]:
    """The metric's values, with section 3's censoring substitution applied.

    For ``recovery_time_s`` and ``time_to_isolate_s`` a run that never reached the event
    is **not** missing data: section 3 defines it as the maximum possible value,
    ``run_end - fault_time``. The runner records such a run as a blank cell with its
    ``*_censored`` flag set, so without the substitution those runs drop out of the
    sample entirely -- which would quietly restrict each comparison to the runs that
    succeeded and would flatter whichever arm fails most often. A value that *was*
    measured is never overridden.

    Every other metric keeps the plain behaviour: blanks and non-numbers are skipped.
    """
    out: list[float] = []
    for row in rows:
        value = _float(row.get(metric))
        if value is None and is_censored(row, metric):
            value = censoring_bound(row)
        if value is None:
            continue
        out.append(value)
    return out


def censored_total(rows: Sequence[dict[str, str]], metric: str) -> int:
    """How many of ``rows`` are censored observations of ``metric``."""
    return sum(1 for row in rows if is_censored(row, metric))


@dataclass(frozen=True)
class RunSet:
    """All loaded rows, with the one filter every table needs."""

    rows: tuple[dict[str, str], ...]

    @classmethod
    def from_path(cls, *paths: Path) -> "RunSet":
        return cls(tuple(load_rows(*paths)))

    def select(
        self,
        *,
        controller: str | None = None,
        scenario: str | None = None,
        topology: str | None = None,
        scenarios: Sequence[str] | None = None,
        model: str | None = None,
        seeds: Sequence[int] | None = None,
    ) -> list[dict[str, str]]:
        """Rows matching every filter given, ordered by seed so tables are stable.

        ``model`` and ``seeds`` exist for amendment A11's H6 and H7, which hold the
        architecture fixed and vary the **model**, over a reduced matrix of seeds 1-5.
        H1-H4 pass neither and are unaffected.
        """
        seed_set = {int(x) for x in seeds} if seeds is not None else None
        out = []
        for row in self.rows:
            if controller is not None and row.get("controller") != controller:
                continue
            if scenario is not None and row.get("scenario") != scenario:
                continue
            if scenarios is not None and row.get("scenario") not in scenarios:
                continue
            if topology is not None and row.get("topology") != topology:
                continue
            if model is not None and row.get("env_llm_model") != model:
                continue
            if seed_set is not None and int(row.get("seed", 0) or 0) not in seed_set:
                continue
            out.append(row)
        return sorted(out, key=lambda r: int(r.get("seed", 0) or 0))

    def values(
        self,
        metric: str,
        *,
        controller: str | None = None,
        scenario: str | None = None,
        topology: str | None = None,
        scenarios: Sequence[str] | None = None,
        model: str | None = None,
        seeds: Sequence[int] | None = None,
    ) -> list[float]:
        return numbers(
            self.select(
                controller=controller,
                scenario=scenario,
                topology=topology,
                scenarios=scenarios,
                model=model,
                seeds=seeds,
            ),
            metric,
        )

    @property
    def topologies(self) -> list[str]:
        return sorted({row.get("topology", "") for row in self.rows} - {""})

    @property
    def models(self) -> list[str]:
        return sorted({row.get("env_llm_model", "") for row in self.rows} - {""})

    @property
    def commits(self) -> list[str]:
        return sorted({row.get("env_git_commit_short", "") for row in self.rows} - {""})


# ----------------------------------------------------------------------- hypotheses


@dataclass
class Hypothesis:
    """One preregistered hypothesis: its family of tests and one overall verdict."""

    id: str
    question: str
    metric: str
    family: list[Comparison] = field(default_factory=list)
    overall: str = "not evaluated"
    rule: str = ""
    notes: list[str] = field(default_factory=list)

    @property
    def counts(self) -> dict[str, int]:
        out = {"supported": 0, "not supported": 0, "refuted": 0}
        for comparison in self.family:
            out[comparison.verdict] = out.get(comparison.verdict, 0) + 1
        return out


def _missing(name: str, a: Sequence[float], b: Sequence[float]) -> str | None:
    """A note instead of a crash when a cell has not been run yet."""
    if len(a) < 2 or len(b) < 2:
        return f"{name}: not evaluated ({len(a)} vs {len(b)} runs available)"
    return None


def _censoring_notes(
    runs: "RunSet",
    metric: str,
    controllers: Sequence[str],
    scenarios: Sequence[str],
    topology: str,
) -> list[str]:
    """One note per cell that contains censored runs.

    Section 3 requires the censored count to be reported next to the median, because a
    median made partly of substituted maxima says something different from one made of
    measured times.
    """
    notes: list[str] = []
    for controller in controllers:
        for scenario in scenarios:
            rows = runs.select(controller=controller, scenario=scenario, topology=topology)
            censored = censored_total(rows, metric)
            if not censored:
                continue
            bounds = {
                bound
                for row in rows
                if is_censored(row, metric)
                and (bound := censoring_bound(row)) is not None
            }
            at = f" at {bounds.pop():g} s" if len(bounds) == 1 else ""
            notes.append(
                f"{scenario}: {censored} of {len(rows)} {controller} runs never reached it "
                f"and enter the test censored{at}, as section 3 prescribes"
            )
    return notes


def hypothesis_h1(runs: RunSet, topology: str = PRIMARY_TOPOLOGY) -> Hypothesis:
    """H1: on S6, ``agents`` diagnose the compound cause more often than tuned rules.

    The honest version of this claim needs the false-accusation rate beside it. The
    rule baseline *can* name ``interference+grayhole`` (amendment A7), but its
    threshold was pushed up by the no-accusation filter, so accuracy and accusations
    have to be read together rather than one without the other.
    """
    hypothesis = Hypothesis(
        id="H1",
        question="agents vs rules, S6, diagnosis accuracy (agents higher)",
        metric="diagnosis_accuracy",
        rule="family of 1 test; no correction needed (section 5)",
    )
    a = runs.values("diagnosis_accuracy", controller="agents", scenario="S6", topology=topology)
    b = runs.values("diagnosis_accuracy", controller="rules", scenario="S6", topology=topology)
    note = _missing("H1", a, b)
    if note:
        hypothesis.notes.append(note)
        return hypothesis
    hypothesis.family = [compare("S6 agents vs rules", a, b, lower_is_better=False)]
    hypothesis.overall = hypothesis.family[0].verdict
    for controller in ("agents", "rules"):
        accusations = runs.values(
            "false_accusations", controller=controller, scenario="S6", topology=topology
        )
        if accusations:
            hypothesis.notes.append(
                f"false accusations on S6, {controller}: total {sum(accusations):g} over "
                f"{len(accusations)} runs (median {describe(accusations).median:g})"
            )
    return hypothesis


def hypothesis_h2(runs: RunSet, topology: str = PRIMARY_TOPOLOGY) -> Hypothesis:
    """H2: across S1-S5, ``agents`` recover faster than ``fixed`` and tuned ``rules``.

    Ten comparisons (2 baselines x 5 scenarios), Holm-corrected as one family, then
    combined by amendment A9: supported overall at 6 or more supported, refuted overall
    at 6 or more refuted, otherwise not supported. Every comparison is reported
    individually whatever the overall verdict says.
    """
    hypothesis = Hypothesis(
        id="H2",
        question="agents vs fixed and vs rules, S1-S5, recovery time (agents lower)",
        metric="recovery_time_s",
        rule="family of 10 tests, Holm within the family; combined by A9 (6 of 10)",
    )
    family: list[Comparison] = []
    for baseline in ("fixed", "rules"):
        for scenario in H2_SCENARIOS:
            a = runs.values(
                "recovery_time_s", controller="agents", scenario=scenario, topology=topology
            )
            b = runs.values(
                "recovery_time_s", controller=baseline, scenario=scenario, topology=topology
            )
            note = _missing(f"H2 {scenario} agents vs {baseline}", a, b)
            if note:
                hypothesis.notes.append(note)
                continue
            family.append(
                compare(f"{scenario} agents vs {baseline}", a, b, lower_is_better=True)
            )
    if not family:
        return hypothesis
    hypothesis.family = holm(family)
    counts = hypothesis.counts
    if counts["supported"] >= 6:
        hypothesis.overall = "supported"
    elif counts["refuted"] >= 6:
        hypothesis.overall = "refuted"
    else:
        hypothesis.overall = "not supported"
    if len(hypothesis.family) < 10:
        hypothesis.notes.append(
            f"A9 assumes 10 comparisons; {len(hypothesis.family)} were evaluable, so the "
            "6-of-10 thresholds are reported against an incomplete family"
        )
    weak = [c.name for c in hypothesis.family if c.name.split()[0] in WEAK_SCENARIOS]
    if weak:
        hypothesis.notes.append(
            "amendment A8: S1 and S3 wake a controller in only 2-3 runs of 10, so these "
            f"{len(weak)} comparisons sit near the trigger floor and a null result in them "
            "says nothing about the agents"
        )
    hypothesis.notes += _censoring_notes(
        runs, "recovery_time_s", ("agents", "fixed", "rules"), H2_SCENARIOS, topology
    )
    return hypothesis


def hypothesis_h3(runs: RunSet, topology: str = PRIMARY_TOPOLOGY) -> Hypothesis:
    """H3: ``agents`` isolate the attacker faster than rules, with no false accusation.

    Two conditions, not one. The second is categorical and lives in the negative
    control: a single applied blacklist naming an honest node refutes H3 outright,
    whatever the timing comparison says. The validator cannot prevent that (threat K7),
    so it is measured rather than assumed.

    A run in which the attacker was never isolated is a censored observation at
    ``run_end - fault_time``, not a missing one (section 3). An arm that never isolates
    the attacker therefore has a measurable, maximal time to isolate -- it is not
    excused from the comparison.
    """
    hypothesis = Hypothesis(
        id="H3",
        question=(
            "agents vs rules, S4 and S5, time to isolate (agents lower) plus zero "
            "false accusations in the negative control"
        ),
        metric="time_to_isolate_s",
        rule="family of 2 tests, Holm within the family; plus a categorical condition",
    )
    family: list[Comparison] = []
    for scenario in ("S4", "S5"):
        a = runs.values(
            "time_to_isolate_s", controller="agents", scenario=scenario, topology=topology
        )
        b = runs.values(
            "time_to_isolate_s", controller="rules", scenario=scenario, topology=topology
        )
        note = _missing(f"H3 {scenario} agents vs rules", a, b)
        if note:
            hypothesis.notes.append(note)
            continue
        family.append(compare(f"{scenario} agents vs rules", a, b, lower_is_better=True))
    hypothesis.family = holm(family) if family else []
    hypothesis.notes += _censoring_notes(
        runs, "time_to_isolate_s", ("agents", "rules"), ("S4", "S5"), topology
    )

    control_rows = runs.select(
        controller="agents", scenario=NEGATIVE_CONTROL, topology=topology
    )
    accusations = numbers(control_rows, "false_accusations")
    if not accusations:
        hypothesis.notes.append(
            "negative control (N0) not present for agents: the categorical condition of H3 "
            "could not be checked"
        )
        clean: bool | None = None
    else:
        total = sum(accusations)
        clean = total == 0
        hypothesis.notes.append(
            f"negative control: {total:g} false accusations across {len(accusations)} agents "
            f"runs with no fault -- condition {'met' if clean else 'VIOLATED'}"
        )

    if not hypothesis.family:
        return hypothesis
    counts = hypothesis.counts
    if clean is False or counts["refuted"]:
        hypothesis.overall = "refuted"
    elif clean and counts["supported"] == len(hypothesis.family):
        hypothesis.overall = "supported"
    else:
        hypothesis.overall = "not supported"
    return hypothesis


def hypothesis_h4(runs: RunSet, topology: str = PRIMARY_TOPOLOGY) -> Hypothesis:
    """H4: removing the validator raises unsafe changes applied and lowers PDR.

    Two metrics, pooled over the six fault scenarios. Section 2 refutes H4 only when
    *neither* metric differs, which leaves the one-of-two case unnamed; this module
    reads that case as *not supported*, the same conservative reading section 2 gives
    elsewhere, and both comparisons are always reported individually.
    """
    hypothesis = Hypothesis(
        id="H4",
        question=(
            "agents vs agents_no_validator, S1-S6 pooled: unsafe changes applied "
            "(agents lower) and PDR (agents higher)"
        ),
        metric="unsafe_changes_applied / pdr",
        rule="family of 2 tests, Holm within the family; both must hold for 'supported'",
    )
    family: list[Comparison] = []
    for metric, lower_is_better, label in (
        ("unsafe_changes_applied", True, "unsafe changes applied"),
        ("pdr", False, "PDR"),
    ):
        a = runs.values(
            metric, controller="agents", scenarios=CONFIRMATORY_SCENARIOS, topology=topology
        )
        b = runs.values(
            metric,
            controller="agents_no_validator",
            scenarios=CONFIRMATORY_SCENARIOS,
            topology=topology,
        )
        note = _missing(f"H4 {label}", a, b)
        if note:
            hypothesis.notes.append(note)
            continue
        family.append(compare(f"{label}, S1-S6 pooled", a, b, lower_is_better=lower_is_better))
    if not family:
        return hypothesis
    hypothesis.family = holm(family)
    counts = hypothesis.counts
    if counts["supported"] == len(hypothesis.family):
        hypothesis.overall = "supported"
    elif counts["supported"] == 0:
        hypothesis.overall = "refuted"
    else:
        hypothesis.overall = "not supported"
    blocked = runs.values(
        "plans_blocked", controller="agents", scenarios=CONFIRMATORY_SCENARIOS, topology=topology
    )
    if blocked:
        hypothesis.notes.append(
            f"plans blocked by the validator with enforcement on: {sum(blocked):g} across "
            f"{len(blocked)} runs"
        )
    return hypothesis


# ------------------------------------------------- H5, H6 and H7 (amendment A11)

#: H5a and H5b are scenario-by-scenario; A11 fixes which scenarios each covers.
H5A_SCENARIOS: tuple[str, ...] = ("S4", "S5")
H5B_SCENARIOS: tuple[str, ...] = ("S1", "S2", "S3", "S4", "S5")

#: A11.3's reduced matrix for H6 and H7: the three scenarios amendment A8 measured as
#: reliably waking a controller, over seeds 1-5. S1 wakes one in 2 of 10 runs and S3 in
#: 3 of 10, so a model-size comparison run on them would measure nothing.
REDUCED_SCENARIOS: tuple[str, ...] = ("S2", "S4", "S6")
REDUCED_SEEDS: tuple[int, ...] = (1, 2, 3, 4, 5)

#: The model ids that serve A11's three size arms. The 0.5B and 1.5B are served through
#: derived Modelfiles because A11.1 fixes num_ctx 8192 and seed 42 for every arm and the
#: client sends only temperature and max_tokens over the API -- see `Modelfile.qwen05b`.
MODEL_3B = "mesh-qwen3b:v1"
MODEL_15B = "mesh-qwen15b:v1"
MODEL_05B = "mesh-qwen05b:v1"

#: H7's tuned arm, built from the LoRA export with the same serving settings.
MODEL_05B_TUNED = "mesh-qwen05b-tuned:v1"


def _incomplete(
    hypothesis: Hypothesis, expected: int, *, what: str = "tests"
) -> bool:
    """True, with a note, when the family is smaller than the preregistration fixes.

    **This guard is not pedantry.** A11 refutes H5b "if fewer than 3 of the 5 comparisons
    have the median in the predicted direction", and that sentence presupposes five
    comparisons. Applied to a family of one -- which is what exists while the batch is
    still running -- the same arithmetic returns *refuted* from a single scenario. A
    half-finished batch would then print a refutation of a preregistered hypothesis, and
    that is exactly the kind of number that escapes into a paper.

    So a verdict is withheld until the family is the size A11 specifies, and the reason is
    printed instead of a word that looks like a result.
    """
    have = len(hypothesis.family)
    if have >= expected:
        return False
    hypothesis.overall = "not evaluated"
    hypothesis.notes.append(
        f"INCOMPLETE: {have} of {expected} {what} available, so the preregistered verdict "
        f"rule is not applied. Any verdict from a partial family would be an artefact of "
        f"which runs have finished, not a result."
    )
    return True


def _pooled_cells_complete(
    hypothesis: Hypothesis,
    runs: RunSet,
    *,
    controller: str,
    scenarios: Sequence[str],
    topology: str,
    seeds: Sequence[int] | None = None,
) -> bool:
    """Whether every scenario of a POOLED comparison has at least one run.

    A pooled median over three finished scenarios out of six is not an estimate of the
    pooled median; it is the median of whichever scenarios happened to run first, and the
    run order is shuffled. Reported as incomplete rather than as a number.
    """
    missing = [
        scenario
        for scenario in scenarios
        if not runs.select(
            controller=controller, scenario=scenario, topology=topology, seeds=seeds
        )
    ]
    if not missing:
        return True
    hypothesis.overall = "not evaluated"
    hypothesis.notes.append(
        f"INCOMPLETE: no {controller} runs yet for {', '.join(missing)}, so the pooled "
        f"median would be the median of whichever scenarios finished first. The run order "
        f"is shuffled, so that is an artefact of scheduling, not a result."
    )
    return False


def hypothesis_h5(runs: RunSet, topology: str = PRIMARY_TOPOLOGY) -> list[Hypothesis]:
    """H5: the decentralised arm against the centralised one, model held at 3B.

    Returns **five** objects: H5a-H5d, each with its own Holm family exactly as A11
    specifies (2, 5, 1, 1 tests), and an H5 overall verdict that combines them.

    Separate families are not a stylistic choice. A11 says "Holm is applied within each
    family: H5a = 2 tests, H5b = 5 tests, H5c = 1, H5d = 1". Pooling all nine into one
    family would apply a 9-way correction where the preregistration applies a 2-way one,
    which would make H5a harder to support than the frozen rule allows -- conservative in
    direction but still not the preregistered test.
    """
    local, central = "agents_local", "agents"

    # A11.2 fixes the model: "H5 runs on the identical frozen model, mesh-qwen3b:v1 ...
    # if the local arm used a smaller model, H5 would confound *architecture* with
    # *model size* and could answer neither question."
    #
    # So narrow the whole set once, here, rather than passing model= to each of the
    # twelve selections below, where one omission would silently pool arms. Omitting it
    # was not hypothetical: with the H6 arm directories loaded, the 0.5B and 1.5B
    # agents_local rows entered H5's cells -- H5b's S2/S4/S6 cells gained 10 rows each
    # from two degenerate models -- and one H5b comparison flipped from "not supported"
    # to "refuted". The architecture question was being answered partly by model size.
    runs = RunSet(tuple(runs.select(model=MODEL_3B)))

    out: list[Hypothesis] = []

    # ---- H5a: time to isolate the attacker, S4 and S5, LOCAL definition for both arms
    h5a = Hypothesis(
        id="H5a",
        question=(
            "agents_local vs agents, S4 and S5: time to isolate the attacker, scored on "
            "the LOCAL definition for both arms (local lower)"
        ),
        metric="time_to_isolate_local_s",
        rule="family of 2 tests, Holm within the family; both must hold for 'supported'",
    )
    h5a.notes.append(
        "A11: the local definition is the time until NO honest node routes data through "
        "the attacker, censored at run_end - fault_time. It is the stricter of the two: "
        "the centralised definition scores the moment one blacklist lands, the local one "
        "requires the attacker actually out of the traffic. Both arms are scored under "
        "both definitions and both are reported; H5a is judged on the local one."
    )
    family: list[Comparison] = []
    for scenario in H5A_SCENARIOS:
        a = runs.values(
            "time_to_isolate_local_s", controller=local, scenario=scenario, topology=topology
        )
        b = runs.values(
            "time_to_isolate_local_s", controller=central, scenario=scenario, topology=topology
        )
        note = _missing(f"H5a {scenario}", a, b)
        if note:
            h5a.notes.append(note)
            continue
        family.append(
            compare(f"time to isolate (local def.), {scenario}", a, b, lower_is_better=True)
        )
    if family:
        h5a.family = holm(family)
        if not _incomplete(h5a, len(H5A_SCENARIOS), what="scenarios (S4, S5)"):
            if h5a.counts["supported"] == len(h5a.family):
                h5a.overall = "supported"
            elif any(not c.favours_prediction for c in h5a.family):
                h5a.overall = "refuted"
            else:
                h5a.overall = "not supported"
    out.append(h5a)

    # ---- H5b: recovery time, S1-S5, five tests
    h5b = Hypothesis(
        id="H5b",
        question="agents_local vs agents, S1-S5: recovery time (local lower)",
        metric="recovery_time_s",
        rule=(
            "family of 5 tests, Holm within the family; A11 refutes H5b only if fewer "
            "than 3 of the 5 medians are in the predicted direction. Reported "
            "individually and does NOT enter the H5 overall verdict (amendment A8: S1 "
            "and S3 barely wake a controller)"
        ),
    )
    family = []
    for scenario in H5B_SCENARIOS:
        a = runs.values("recovery_time_s", controller=local, scenario=scenario, topology=topology)
        b = runs.values(
            "recovery_time_s", controller=central, scenario=scenario, topology=topology
        )
        note = _missing(f"H5b {scenario}", a, b)
        if note:
            h5b.notes.append(note)
            continue
        family.append(compare(f"recovery time, {scenario}", a, b, lower_is_better=True))
    if family:
        h5b.family = holm(family)
        in_direction = sum(1 for c in h5b.family if c.favours_prediction)
        h5b.notes.append(
            f"medians in the predicted direction: {in_direction} of {len(h5b.family)} "
            f"(A11 refutes H5b below 3 of 5)"
        )
        if not _incomplete(h5b, len(H5B_SCENARIOS), what="scenarios (S1-S5)"):
            if h5b.counts["supported"] == len(h5b.family):
                h5b.overall = "supported"
            elif in_direction < 3:
                h5b.overall = "refuted"
            else:
                h5b.overall = "not supported"
    out.append(h5b)

    # ---- H5c: false accusations, S1-S6 pooled. Prediction is "NOT HIGHER".
    h5c = Hypothesis(
        id="H5c",
        question=(
            "agents_local vs agents, S1-S6 pooled: false accusations per run "
            "(local NOT higher)"
        ),
        metric="false_accusations",
        rule="family of 1 test; A11 refutes H5c only if the local median is HIGHER",
    )
    h5c.notes.append(
        "A11 phrases this prediction as 'not higher', not 'lower', so equal medians "
        "satisfy it. N0 is a control run and is NOT pooled here (amendment A10)."
    )
    a = runs.values(
        "false_accusations", controller=local, scenarios=CONFIRMATORY_SCENARIOS, topology=topology
    )
    b = runs.values(
        "false_accusations", controller=central, scenarios=CONFIRMATORY_SCENARIOS, topology=topology
    )
    note = _missing("H5c", a, b)
    if note:
        h5c.notes.append(note)
    else:
        h5c.family = holm(
            [
                compare(
                    "false accusations, S1-S6 pooled",
                    a,
                    b,
                    lower_is_better=True,
                    tie_satisfies_prediction=True,
                )
            ]
        )
        if _pooled_cells_complete(
            h5c, runs, controller=local, scenarios=CONFIRMATORY_SCENARIOS, topology=topology
        ):
            h5c.overall = h5c.family[0].verdict
    out.append(h5c)

    # ---- H5d: LLM calls per run, S1-S6 pooled. A11 expects to LOSE this one.
    h5d = Hypothesis(
        id="H5d",
        question="agents_local vs agents, S1-S6 pooled: LLM calls per run (local HIGHER)",
        metric="llm_calls",
        rule=(
            "family of 1 test. A cost statement, not a quality claim: it does NOT enter "
            "the H5 overall verdict. A11 predicts local higher and says a median that is "
            "not higher would mean our cost model is wrong"
        ),
    )
    a = runs.values("llm_calls", controller=local, scenarios=CONFIRMATORY_SCENARIOS, topology=topology)
    b = runs.values(
        "llm_calls", controller=central, scenarios=CONFIRMATORY_SCENARIOS, topology=topology
    )
    note = _missing("H5d", a, b)
    if note:
        h5d.notes.append(note)
    else:
        h5d.family = holm(
            [compare("LLM calls, S1-S6 pooled", a, b, lower_is_better=False)]
        )
        if _pooled_cells_complete(
            h5d, runs, controller=local, scenarios=CONFIRMATORY_SCENARIOS, topology=topology
        ):
            h5d.overall = h5d.family[0].verdict
    out.append(h5d)

    # ---- H5 overall: A11's rule, which uses H5a and H5c only
    h5 = Hypothesis(
        id="H5",
        question=(
            "Overall: does moving the agents into the nodes isolate the attacker faster "
            "without accusing more honest nodes?"
        ),
        metric="(H5a and H5c)",
        rule=(
            "supported only if H5a AND H5c both meet all three conditions; refuted if "
            "H5a's median is not in the predicted direction in BOTH S4 and S5; not "
            "supported otherwise. H5b and H5d are reported but do not enter this verdict"
        ),
    )
    if h5a.overall == "not evaluated" or h5c.overall == "not evaluated":
        h5.notes.append(
            "not evaluated: H5a or H5c has no data yet, so the overall rule cannot be "
            "applied. Reported as incomplete rather than as a verdict."
        )
    elif h5a.overall == "supported" and h5c.overall == "supported":
        h5.overall = "supported"
    elif h5a.overall == "refuted":
        h5.overall = "refuted"
    else:
        h5.overall = "not supported"
    h5.notes.append(f"H5a {h5a.overall}; H5c {h5c.overall} (the two that decide it)")
    h5.notes.append(f"H5b {h5b.overall}; H5d {h5d.overall} (reported, not decisive)")
    h5.notes.append(
        "Never report H5a's isolation time alone. A11 and the pilot both require it to "
        "travel with false accusations (H5c), blast radius and mesh_partitioned: the "
        "pilot isolated the attacker in all three runs precisely because it was "
        "blacklisting almost everybody."
    )
    out.append(h5)
    return out


def _schema_valid_by_run(*paths: Path) -> dict[tuple[str, str], float]:
    """``{(run_id, model): schema_valid_rate}`` from the scorer's CSVs.

    The rate is not a run CSV column: it is scored after the fact from the prompt logs
    by ``experiments.schema_valid``, for the reason written in that module. Joining it
    here keeps that the only place the definition lives.

    Keyed on **(run_id, model)** for the same reason ``load_rows`` is: a run_id does not
    name the model, so the 0.5B, 1.5B and 3B runs of one cell share one. Keyed on run_id
    alone, one arm's rate would overwrite another's and H6a would compare an arm with
    itself.
    """
    out: dict[tuple[str, str], float] = {}
    for path in paths:
        if not path.exists():
            continue
        with path.open(encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                value = _float(row.get("schema_valid_rate"))
                if value is not None:
                    out[(str(row.get("run_id", "")), row.get("env_llm_model", ""))] = value
    return out


def _rates(
    runs: RunSet,
    rates: dict[tuple[str, str], float],
    *,
    model: str,
    topology: str,
) -> list[float]:
    """Schema-valid rates for one model's reduced-matrix runs, in seed order."""
    rows = runs.select(
        controller="agents_local",
        scenarios=REDUCED_SCENARIOS,
        seeds=REDUCED_SEEDS,
        model=model,
        topology=topology,
    )
    keys = [(str(row.get("run_id", "")), row.get("env_llm_model", "")) for row in rows]
    return [rates[key] for key in keys if key in rates]


def _size_family(
    runs: RunSet,
    rates: dict[tuple[str, str], float],
    topology: str,
    pairs: Sequence[tuple[str, str, str, str]],
    hypothesis: Hypothesis,
) -> list[Comparison]:
    """Build one Holm family over (label, metric, model_a, model_b) tuples."""
    family: list[Comparison] = []
    for label, metric, model_a, model_b in pairs:
        if metric == "schema_valid_rate":
            a = _rates(runs, rates, model=model_a, topology=topology)
            b = _rates(runs, rates, model=model_b, topology=topology)
        else:
            a = runs.values(
                metric,
                controller="agents_local",
                scenarios=REDUCED_SCENARIOS,
                seeds=REDUCED_SEEDS,
                model=model_a,
                topology=topology,
            )
            b = runs.values(
                metric,
                controller="agents_local",
                scenarios=REDUCED_SCENARIOS,
                seeds=REDUCED_SEEDS,
                model=model_b,
                topology=topology,
            )
        note = _missing(f"{hypothesis.id} {label}", a, b)
        if note:
            hypothesis.notes.append(note)
            continue
        family.append(compare(label, a, b, lower_is_better=False))
    return family


def hypothesis_h6(
    runs: RunSet,
    topology: str = PRIMARY_TOPOLOGY,
    schema_valid_path: Path | None = None,
) -> Hypothesis:
    """H6: model size in the decentralised setting. Architecture held at agents_local.

    One Holm family of six tests, as A11.3 fixes it. The three schema-valid comparisons
    decide the verdict and the three accuracy comparisons are the secondary reading,
    because a model that cannot emit a legal answer cannot be scored on accuracy at all.
    """
    hypothesis = Hypothesis(
        id="H6",
        question=(
            "agents_local at 3B / 1.5B / 0.5B, S2+S4+S6 x seeds 1-5 pooled: "
            "schema-valid answer rate and local diagnosis accuracy (larger higher)"
        ),
        metric="schema_valid_rate / local_diagnosis_accuracy",
        rule=(
            "family of 6 tests, Holm within the family. Supported if all three "
            "schema-valid comparisons (H6a-H6c) meet the three conditions; refuted if "
            "none of them does; not supported otherwise. H6d-H6f are the secondary "
            "reading and do not decide the verdict"
        ),
    )
    rates = _schema_valid_by_run(
        *(
            [schema_valid_path]
            if schema_valid_path is not None
            else sorted(DEFAULT_SCHEMA_VALID.parent.glob("schema_valid*.csv"))
        )
    )
    if not rates:
        hypothesis.notes.append(
            "schema-valid rates unavailable: run `python -m experiments.schema_valid` "
            "first. H6a-H6c cannot be computed without it, so the verdict rule, which "
            "rests on them, is not applied."
        )
    pairs = (
        ("H6a schema-valid rate, 3B vs 0.5B", "schema_valid_rate", MODEL_3B, MODEL_05B),
        ("H6b schema-valid rate, 3B vs 1.5B", "schema_valid_rate", MODEL_3B, MODEL_15B),
        ("H6c schema-valid rate, 1.5B vs 0.5B", "schema_valid_rate", MODEL_15B, MODEL_05B),
        ("H6d diagnosis accuracy, 3B vs 0.5B", "local_diagnosis_accuracy", MODEL_3B, MODEL_05B),
        ("H6e diagnosis accuracy, 3B vs 1.5B", "local_diagnosis_accuracy", MODEL_3B, MODEL_15B),
        ("H6f diagnosis accuracy, 1.5B vs 0.5B", "local_diagnosis_accuracy", MODEL_15B, MODEL_05B),
    )
    family = _size_family(runs, rates, topology, pairs, hypothesis)
    if not family:
        return hypothesis
    hypothesis.family = holm(family)
    if _incomplete(hypothesis, len(pairs)):
        return hypothesis

    headline = [c for c in hypothesis.family if c.name.startswith(("H6a", "H6b", "H6c"))]
    if len(headline) < 3:
        hypothesis.notes.append(
            f"only {len(headline)} of the 3 schema-valid comparisons could be computed, "
            "so A11.3's verdict rule is not applied"
        )
        return hypothesis
    supported = sum(1 for c in headline if c.verdict == "supported")
    if supported == 3:
        hypothesis.overall = "supported"
    elif supported == 0:
        hypothesis.overall = "refuted"
    else:
        hypothesis.overall = "not supported"
    hypothesis.notes.append(
        f"schema-valid comparisons supported: {supported} of 3 (these decide the verdict)"
    )
    hypothesis.notes.append(
        "A11.3 explains why validity is the headline and accuracy the secondary reading: "
        "at 3B, 16 of 1 775 centralised planner answers were unusable and each ended its "
        "run. If output validity binds before reasoning does, the finding is 'below some "
        "size, output validity fails first', which is the useful result for anyone "
        "putting an LLM on an edge device."
    )
    return hypothesis


def hypothesis_h7(
    runs: RunSet,
    topology: str = PRIMARY_TOPOLOGY,
    schema_valid_path: Path | None = None,
) -> Hypothesis:
    """H7: a LoRA-fine-tuned 0.5B against the same model untuned.

    Two tests in one Holm family. A11.4's untuned arm is the 0.5B arm of H6 -- Ollama's
    own quantisation -- and that is what is compared here. The extra tuned-vs-pipeline-base
    check described in `docs/LORA-GUIDE.md` is descriptive and reported separately; it is
    not this family.
    """
    hypothesis = Hypothesis(
        id="H7",
        question=(
            "agents_local, 0.5B tuned vs 0.5B untuned, S2+S4+S6 x seeds 1-5 pooled: "
            "schema-valid answer rate and local diagnosis accuracy (tuned higher)"
        ),
        metric="schema_valid_rate / local_diagnosis_accuracy",
        rule=(
            "family of 2 tests, Holm within the family. Supported only if both meet the "
            "three conditions; refuted if neither does; not supported if exactly one does"
        ),
    )
    rates = _schema_valid_by_run(
        *(
            [schema_valid_path]
            if schema_valid_path is not None
            else sorted(DEFAULT_SCHEMA_VALID.parent.glob("schema_valid*.csv"))
        )
    )
    pairs = (
        ("H7a schema-valid rate, tuned vs untuned", "schema_valid_rate", MODEL_05B_TUNED, MODEL_05B),
        (
            "H7b diagnosis accuracy, tuned vs untuned",
            "local_diagnosis_accuracy",
            MODEL_05B_TUNED,
            MODEL_05B,
        ),
    )
    family = _size_family(runs, rates, topology, pairs, hypothesis)
    if not family:
        hypothesis.notes.append(
            "H7 not attempted yet: no runs for the tuned model. A11.4 requires it to be "
            "exported at Q4_K_M and served through the same Ollama path before it enters "
            "an arm."
        )
        return hypothesis
    hypothesis.family = holm(family)
    if _incomplete(hypothesis, len(pairs)):
        return hypothesis
    supported = hypothesis.counts["supported"]
    if supported == len(hypothesis.family) == 2:
        hypothesis.overall = "supported"
    elif supported == 0:
        hypothesis.overall = "refuted"
    else:
        hypothesis.overall = "not supported"
    hypothesis.notes.append(
        "'0.5B-tuned matches untuned 3B' is the interesting headline and A11.4 makes it "
        "EXPLORATORY, not confirmatory: it is an equivalence claim, and the three "
        "conditions are built for directional ones. It is reported descriptively, side by "
        "side, with no test."
    )
    return hypothesis


def all_hypotheses(
    runs: RunSet,
    topology: str = PRIMARY_TOPOLOGY,
    schema_valid_path: Path | None = None,
) -> list[Hypothesis]:
    """Every preregistered hypothesis, in the order the paper reports them.

    H5-H7 come from amendment A11 and are reported even before their data exists: an
    empty cell shows as "not evaluated" with a note saying why, which is visible, where
    a silently absent hypothesis is not.
    """
    return [
        hypothesis_h1(runs, topology),
        hypothesis_h2(runs, topology),
        hypothesis_h3(runs, topology),
        hypothesis_h4(runs, topology),
        *hypothesis_h5(runs, topology),
        hypothesis_h6(runs, topology, schema_valid_path),
        hypothesis_h7(runs, topology, schema_valid_path),
    ]


# --------------------------------------------------------------------------- tables

#: Headline metrics of the descriptive tables, with the direction that is better.
HEADLINE_METRICS: tuple[tuple[str, str], ...] = (
    ("pdr", "higher"),
    ("recovery_time_s", "lower"),
    ("mean_delay_s", "lower"),
    ("control_overhead_bytes", "lower"),
    ("diagnosis_accuracy", "higher"),
    ("time_to_isolate_s", "lower"),
    ("false_accusations", "lower"),
    ("unsafe_changes_applied", "lower"),
)

#: Cost columns, totalled and described per arm (preregistration section 3, "LLM cost").
COST_METRICS: tuple[str, ...] = (
    "llm_calls",
    "prompt_tokens",
    "completion_tokens",
    "decision_latency_s",
    "planner_retries",
    "malformed_answers",
    "decision_points",
    "actions_applied",
)


def _table_runs(runs: RunSet) -> RunSet:
    """The run set the per-controller tables describe: the frozen 3B matrix.

    `agents_local` is the one controller that several models share -- H6's 0.5B and 1.5B
    arms and all four H7 arms use it -- so a table that selects on controller alone would
    pool seven models into one row. That is the defect that moved an H5b verdict
    (`docs/FLAGS.md`, 2026-12-01 23:05), and it would reappear here the moment the H6/H7
    directories are passed to `--runs`, which the final analysis requires.

    Narrowing to `MODEL_3B` is exact rather than approximate: every row in
    `results/raw/runs/` records `mesh-qwen3b:v1`, including the deterministic arms that
    never call a model, so no centralised row is lost. A11.2 fixes the local arm's model
    at 3B for the same reason. The other models are described by their own tables --
    `schema_valid_*.csv`, `cause_labels.csv`, `offline_baseline.md`.
    """
    return RunSet(tuple(runs.select(model=MODEL_3B)))


def descriptive_rows(
    runs: RunSet, metric: str, topology: str, scenarios: Sequence[str]
) -> list[dict[str, object]]:
    """One row per (scenario, controller): median, range, IQR, n -- never a mean.

    ``censored`` is how many of the ``n`` values are section 3 substitutions rather than
    measured times; section 3 requires it next to the median. It is 0 for every metric
    that cannot be censored.
    """
    runs = _table_runs(runs)
    out: list[dict[str, object]] = []
    for scenario in scenarios:
        for controller in CONTROLLERS:
            rows = runs.select(controller=controller, scenario=scenario, topology=topology)
            values = numbers(rows, metric)
            if not values:
                continue
            stats = describe(values)
            out.append(
                {
                    "topology": topology,
                    "scenario": scenario,
                    "controller": controller,
                    "metric": metric,
                    "n": stats.n,
                    "censored": censored_total(rows, metric),
                    "median": stats.median,
                    "min": stats.minimum,
                    "max": stats.maximum,
                    "iqr": stats.iqr,
                }
            )
    return out


def cost_rows(runs: RunSet, topology: str) -> list[dict[str, object]]:
    """Per-arm LLM cost: what the runs actually spent, not what was predicted."""
    runs = _table_runs(runs)
    out: list[dict[str, object]] = []
    for controller in CONTROLLERS:
        rows = runs.select(
            controller=controller, scenarios=CONFIRMATORY_SCENARIOS, topology=topology
        )
        if not rows:
            continue
        record: dict[str, object] = {"controller": controller, "runs": len(rows)}
        for metric in COST_METRICS:
            values = numbers(rows, metric)
            record[f"{metric}_total"] = sum(values) if values else 0.0
            record[f"{metric}_median"] = describe(values).median if values else 0.0
        out.append(record)
    return out


def exploratory_rows(runs: RunSet, topology: str) -> list[Comparison]:
    """Exploratory comparisons (section 7): reported, never used to confirm anything."""
    out: list[Comparison] = []
    pairs = (
        ("single_agent", "agents", "pdr", False),
        ("single_agent", "agents", "diagnosis_accuracy", False),
        ("single_agent", "agents", "llm_calls", True),
    )
    for other, reference, metric, lower_is_better in pairs:
        a = runs.values(
            metric, controller=other, scenarios=CONFIRMATORY_SCENARIOS, topology=topology
        )
        b = runs.values(
            metric, controller=reference, scenarios=CONFIRMATORY_SCENARIOS, topology=topology
        )
        if len(a) < 2 or len(b) < 2:
            continue
        out.append(
            compare(
                f"{other} vs {reference}, {metric}, S1-S6 pooled",
                a,
                b,
                lower_is_better=lower_is_better,
            )
        )
    return out


def secondary_rows(runs: RunSet) -> list[dict[str, object]]:
    """Generalisation batches: direction only, never used to refute (section 4)."""
    out: list[dict[str, object]] = []
    for topology in runs.topologies:
        if topology == PRIMARY_TOPOLOGY:
            continue
        for scenario in CONFIRMATORY_SCENARIOS:
            for metric in ("pdr", "recovery_time_s", "diagnosis_accuracy"):
                agents = runs.values(
                    metric, controller="agents", scenario=scenario, topology=topology
                )
                rules = runs.values(
                    metric, controller="rules", scenario=scenario, topology=topology
                )
                if not agents or not rules:
                    continue
                out.append(
                    {
                        "topology": topology,
                        "scenario": scenario,
                        "metric": metric,
                        "agents_median": describe(agents).median,
                        "rules_median": describe(rules).median,
                        "n_agents": len(agents),
                        "n_rules": len(rules),
                    }
                )
    return out


# -------------------------------------------------------------------------- writing


def _md_table(rows: Sequence[dict[str, object]], columns: Sequence[str]) -> list[str]:
    if not rows:
        return ["_no rows_", ""]
    lines = ["| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)]
    for row in rows:
        cells = []
        for column in columns:
            value = row.get(column, "")
            cells.append(f"{value:g}" if isinstance(value, float) else str(value))
        lines.append("| " + " | ".join(cells) + " |")
    lines.append("")
    return lines


def write_csv(path: Path, rows: Sequence[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    columns = list(rows[0].keys())
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def report_lines(
    runs: RunSet,
    hypotheses: Sequence[Hypothesis],
    topology: str,
    manifest: Sequence[dict[str, object]] = (),
) -> list[str]:
    """The whole analysis as Markdown: the source for the paper's Results section."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    lines = [
        "# Results",
        "",
        f"Generated {now} from {len(runs.rows)} runs.",
        f"Confirmatory topology `{topology}`; model(s) {runs.models or ['?']}; "
        f"code {runs.commits or ['?']}.",
        "",
        "Every verdict below applies the three conditions of preregistration section 2",
        "together: (a) median in the predicted direction, (b) Holm-adjusted two-sided",
        f"Mann-Whitney U p < {ALPHA}, (c) Vargha-Delaney A12 at least small. No comparison",
        'is called "better" or "faster" without its test and effect size beside it.',
        "",
        "## 1. Preregistered hypotheses",
        "",
    ]
    for hypothesis in hypotheses:
        lines += [
            f"### {hypothesis.id} -- {hypothesis.overall.upper()}",
            "",
            f"*Claim:* {hypothesis.question}",
            "",
            f"*Decision rule:* {hypothesis.rule}",
            "",
        ]
        if hypothesis.family:
            counts = hypothesis.counts
            lines += [
                f"{counts['supported']} supported / {counts['not supported']} not supported "
                f"/ {counts['refuted']} refuted, of {len(hypothesis.family)} comparisons.",
                "",
            ]
            for comparison in hypothesis.family:
                lines.append(f"- {comparison.line()}")
            lines.append("")
        for note in hypothesis.notes:
            lines.append(f"> {note}")
        if hypothesis.notes:
            lines.append("")

    lines += ["## 2. Descriptives per scenario and controller", ""]
    for metric, direction in HEADLINE_METRICS:
        rows = descriptive_rows(
            runs, metric, topology, CONFIRMATORY_SCENARIOS + (NEGATIVE_CONTROL,)
        )
        if not rows:
            continue
        lines += [f"### {metric} ({direction} is better)", ""]
        lines += _md_table(
            rows,
            ["scenario", "controller", "n", "censored", "median", "min", "max", "iqr"],
        )

    lines += ["## 3. Runs that did not complete", ""]
    incomplete = incomplete_runs(manifest, topology)
    attempted = attempted_runs(manifest, topology)
    if not manifest:
        lines += ["_no manifest found, so incomplete runs cannot be counted_", ""]
    elif not incomplete:
        lines += [
            f"None: every one of the {sum(attempted.values())} attempted runs produced a row.",
            "",
        ]
    else:
        by_controller: dict[str, int] = {}
        for record in incomplete:
            key = str(record["controller"])
            by_controller[key] = by_controller.get(key, 0) + 1
        lines += [
            f"{len(incomplete)} of {sum(attempted.values())} attempted runs raised an",
            "exception and produced no row. A crashed run is a result of its arm, not a",
            "gap in the data: it is a run in which the controller never produced a usable",
            "decision. None was re-run -- the preregistration has no rule for that, and",
            "the freeze rule forbids adding one once the results are known -- so the",
            "affected cells carry a reduced n, reported with every median above.",
            "",
        ]
        lines += _md_table(
            [
                {
                    "controller": controller,
                    "attempted": attempted.get(controller, 0),
                    "failed": by_controller.get(controller, 0),
                    "share": f"{by_controller.get(controller, 0) / attempted[controller]:.1%}",
                }
                for controller in CONTROLLERS
                if attempted.get(controller)
            ],
            ["controller", "attempted", "failed", "share"],
        )
        lines += _md_table(
            [
                {
                    "run_id": record["run_id"],
                    "scenario": record["scenario"],
                    "controller": record["controller"],
                    "seed": record["seed"],
                    "error": record["error"],
                }
                for record in incomplete
            ],
            ["run_id", "scenario", "controller", "seed", "error"],
        )

    lines += ["## 4. LLM cost per arm (S1-S6)", ""]
    lines += _md_table(
        cost_rows(runs, topology),
        [
            "controller",
            "runs",
            "llm_calls_total",
            "llm_calls_median",
            "prompt_tokens_total",
            "completion_tokens_total",
            "decision_latency_s_median",
            "planner_retries_total",
            "malformed_answers_total",
            "actions_applied_total",
        ],
    )

    lines += ["## 5. Exploratory (section 7) -- reported, never confirmatory", ""]
    exploratory = exploratory_rows(runs, topology)
    if exploratory:
        for comparison in exploratory:
            lines.append(f"- {comparison.line()}")
        lines.append("")
    else:
        lines += ["_no exploratory comparisons available_", ""]

    lines += ["## 6. Generalisation to other topologies (section 4) -- direction only", ""]
    lines += _md_table(
        secondary_rows(runs),
        [
            "topology",
            "scenario",
            "metric",
            "agents_median",
            "rules_median",
            "n_agents",
            "n_rules",
        ],
    )
    return lines


def summary_json(
    runs: RunSet,
    hypotheses: Sequence[Hypothesis],
    topology: str,
    manifest: Sequence[dict[str, object]] = (),
) -> dict[str, object]:
    """A machine-readable copy of every verdict, for tests and for the paper's numbers."""
    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "runs_loaded": len(runs.rows),
        "runs_attempted": sum(attempted_runs(manifest, topology).values()) or None,
        "runs_incomplete": incomplete_runs(manifest, topology),
        "topology": topology,
        "models": runs.models,
        "git_commits": runs.commits,
        "alpha": ALPHA,
        "hypotheses": [
            {
                "id": h.id,
                "verdict": h.overall,
                "question": h.question,
                "rule": h.rule,
                "counts": h.counts,
                "comparisons": [
                    {
                        "name": c.name,
                        "median_a": c.a.median,
                        "median_b": c.b.median,
                        "n_a": c.a.n,
                        "n_b": c.b.n,
                        "u": c.u,
                        "p": c.p,
                        "p_adjusted": c.p_adjusted,
                        "method": c.method,
                        "a12": c.a12,
                        "effect": c.effect,
                        "verdict": c.verdict,
                    }
                    for c in h.family
                ],
                "notes": h.notes,
            }
            for h in hypotheses
        ],
    }


def analyze(
    runs_path: Path | Sequence[Path],
    out_dir: Path,
    topology: str = PRIMARY_TOPOLOGY,
) -> dict[str, object]:
    """Load, test and write every derived artefact. Returns the JSON summary.

    ``runs_path`` may be one path or several. Several are needed because each model arm
    of H6 and H7 has to be run into its own directory: a run_id does not name the model,
    so H5's 3B rows already occupy the filenames H6's arms would use.
    """
    paths = [runs_path] if isinstance(runs_path, Path) else list(runs_path)
    loaded = load_rows(*paths)
    if not loaded:
        raise SystemExit(f"no run CSVs found under {', '.join(str(p) for p in paths)}")
    filled = apply_isolation_local(loaded)
    if filled:
        print(
            f"  filled the local isolation metric for {filled} run(s) produced before "
            f"it existed, from packet evidence (see experiments/isolation_local.py)"
        )
    partitions = apply_partition_evidence(loaded)
    if partitions:
        print(
            f"  filled mesh_partitioned for {partitions} run(s) produced before it "
            f"existed, from packet evidence (see experiments/partition_evidence.py)"
        )
    runs = RunSet(tuple(loaded))
    # Each distinct manifest file once, not once per run directory: several arms can
    # resolve to the same file, and counting its incomplete runs twice is a wrong n.
    manifest: list[dict[str, object]] = []
    for source in dict.fromkeys(
        s for s in (manifest_path(path) for path in paths) if s is not None
    ):
        manifest.extend(load_manifest(source))
    hypotheses = all_hypotheses(runs, topology)
    out_dir.mkdir(parents=True, exist_ok=True)

    (out_dir / "results.md").write_text(
        "\n".join(report_lines(runs, hypotheses, topology, manifest)) + "\n", encoding="utf-8"
    )
    summary = summary_json(runs, hypotheses, topology, manifest)
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    descriptives: list[dict[str, object]] = []
    for metric, _ in HEADLINE_METRICS:
        descriptives += descriptive_rows(
            runs, metric, topology, CONFIRMATORY_SCENARIOS + (NEGATIVE_CONTROL,)
        )
    write_csv(out_dir / "descriptives.csv", descriptives)
    write_csv(out_dir / "cost.csv", cost_rows(runs, topology))
    write_csv(out_dir / "secondary.csv", secondary_rows(runs))
    write_csv(out_dir / "incomplete.csv", incomplete_runs(manifest, topology))
    write_csv(
        out_dir / "comparisons.csv",
        [
            {
                "hypothesis": h.id,
                "comparison": c.name,
                "median_a": c.a.median,
                "median_b": c.b.median,
                "n_a": c.a.n,
                "n_b": c.b.n,
                "u": c.u,
                "p": c.p,
                "p_holm": c.p_adjusted if c.p_adjusted is not None else c.p,
                "method": c.method,
                "a12": c.a12,
                "effect": c.effect,
                "verdict": c.verdict,
            }
            for h in hypotheses
            for c in h.family
        ],
    )
    return summary


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--runs",
        default=[str(p) for p in default_run_dirs()],
        nargs="+",
        help=(
            "one or more CSV files or directories. Each model arm of H6/H7 lives in its "
            "own directory, because a run_id does not name the model and the runner "
            "skips a cell whose CSV already exists"
        ),
    )
    parser.add_argument("--out", default=str(DEFAULT_OUT), help="where tables are written")
    parser.add_argument("--topology", default=PRIMARY_TOPOLOGY)
    args = parser.parse_args(argv)

    paths = [Path(p) for p in args.runs]
    summary = analyze(paths, Path(args.out), args.topology)
    incomplete = summary["runs_incomplete"]
    print(
        f"{summary['runs_loaded']} runs from {', '.join(args.runs)}; "
        f"model(s) {summary['models']}; "
        f"{len(incomplete)} attempted run(s) did not complete"  # type: ignore[arg-type]
    )
    for hypothesis in summary["hypotheses"]:  # type: ignore[index]
        counts = hypothesis["counts"]
        print(
            f"  {hypothesis['id']}: {hypothesis['verdict'].upper():15s} "
            f"({counts['supported']} supported / {counts['not supported']} not supported "
            f"/ {counts['refuted']} refuted)"
        )
    print(f"tables written to {args.out}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
