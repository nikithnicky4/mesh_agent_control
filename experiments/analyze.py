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
)
#: Scenarios whose controllers are woken in only 2-3 runs out of 10 (amendment A8).
WEAK_SCENARIOS: frozenset[str] = frozenset({"S1", "S3"})


# --------------------------------------------------------------------------- loading


def load_rows(path: Path) -> list[dict[str, str]]:
    """Every run row under ``path``: one combined CSV, or a directory of per-run CSVs.

    Sub-directories are searched too, so a batch directory with its own ``runs/``
    folder loads as one set. Rows are de-duplicated on ``run_id``, because a resumable
    matrix writes both per-run CSVs and a combined one and loading a batch directory
    would otherwise count every run twice.
    """
    if path.is_file():
        files = [path]
    else:
        files = sorted(p for p in path.rglob("*.csv") if p.is_file())
    rows: dict[str, dict[str, str]] = {}
    for file in files:
        with file.open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                run_id = row.get("run_id", "")
                if not run_id:
                    continue
                rows.setdefault(run_id, row)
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


#: ``{topology}_{scenario}_{controller}_seed{NN}``, the id every run is written under.
RUN_ID = re.compile(r"^(?P<topology>.+)_(?P<scenario>S\d|N0)_(?P<controller>.+)_seed(?P<seed>\d+)$")


def load_manifest(path: Path) -> list[dict[str, object]]:
    """Every line of the runner's ``manifest.jsonl``, or ``[]`` if there is none.

    The manifest is the only record of a run that produced **no** CSV, so it is the only
    place an incomplete run can be counted. Rows are de-duplicated on ``run_id``, keeping
    the last, because a resumed batch appends.
    """
    if path.is_file():
        candidate = path
    else:
        candidate = path / "manifest.jsonl"
        if not candidate.is_file():
            candidate = path.parent / "manifest.jsonl"
    if not candidate.is_file():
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
    def from_path(cls, path: Path) -> "RunSet":
        return cls(tuple(load_rows(path)))

    def select(
        self,
        *,
        controller: str | None = None,
        scenario: str | None = None,
        topology: str | None = None,
        scenarios: Sequence[str] | None = None,
    ) -> list[dict[str, str]]:
        """Rows matching every filter given, ordered by seed so tables are stable."""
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
    ) -> list[float]:
        return numbers(
            self.select(
                controller=controller,
                scenario=scenario,
                topology=topology,
                scenarios=scenarios,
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


def all_hypotheses(runs: RunSet, topology: str = PRIMARY_TOPOLOGY) -> list[Hypothesis]:
    return [
        hypothesis_h1(runs, topology),
        hypothesis_h2(runs, topology),
        hypothesis_h3(runs, topology),
        hypothesis_h4(runs, topology),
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


def descriptive_rows(
    runs: RunSet, metric: str, topology: str, scenarios: Sequence[str]
) -> list[dict[str, object]]:
    """One row per (scenario, controller): median, range, IQR, n -- never a mean.

    ``censored`` is how many of the ``n`` values are section 3 substitutions rather than
    measured times; section 3 requires it next to the median. It is 0 for every metric
    that cannot be censored.
    """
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
    runs_path: Path, out_dir: Path, topology: str = PRIMARY_TOPOLOGY
) -> dict[str, object]:
    """Load, test and write every derived artefact. Returns the JSON summary."""
    runs = RunSet.from_path(runs_path)
    if not runs.rows:
        raise SystemExit(f"no run CSVs found under {runs_path}")
    manifest = load_manifest(runs_path)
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
    parser.add_argument("--runs", default=str(DEFAULT_RUNS), help="CSV file or directory")
    parser.add_argument("--out", default=str(DEFAULT_OUT), help="where tables are written")
    parser.add_argument("--topology", default=PRIMARY_TOPOLOGY)
    args = parser.parse_args(argv)

    summary = analyze(Path(args.runs), Path(args.out), args.topology)
    incomplete = summary["runs_incomplete"]
    print(
        f"{summary['runs_loaded']} runs from {args.runs}; model(s) {summary['models']}; "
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
