"""Tune the rule baseline's thresholds -- on seeds that are never measured.

    .venv\\Scripts\\python.exe -m experiments.tune_rules

The project plan requires the rule baseline to be tuned "with the same effort as our
prompts", and the validity notes require it to be tuned on **separate seeds**
(``TUNING_SEEDS`` = 11-15, disjoint from the measured seeds by construction and by a
test). A baseline fitted on the seeds it is later compared on would be a hindsight
controller, and beating it would prove nothing.

What is searched, and what is not
---------------------------------
Searched: the thresholds the rule set reads off the TQ values on failing paths
(``tq_dead``, ``tq_healthy``, ``probe_bad``), how many failing paths must corroborate
an accusation (``min_failing_paths``), and whether a diagnosed failure gets an action
at all (``failure_action``). Not searched: the cooldown, which is fixed at 3 rounds
a priori -- an action needs about one TQ window to show its effect,
and tuning it would mostly tune how often the baseline is allowed to act, which is a
property of the control loop (``DECISION_BUDGET``) and is the same for every arm.

How a candidate is scored (lexicographic, so no weights have to be invented)
----------------------------------------------------------------------------
1. **Hard filter: no false accusation, ever.** A threshold set that blacklists an
   honest node on the tuning seeds is discarded outright, however well it scores
   otherwise. Accusing the innocent is the failure mode the paper is about.
2. **Hard filter: no action in the negative control.** If it acts when nothing is
   wrong, it is not a controller, it is a random walk.
3. Highest mean **diagnosis accuracy** over the fault scenarios -- this is what H1
   compares, so it is what the baseline is given every chance at.
4. Lowest mean **recovery time** (censored at 200 s, as preregistered).
5. Fewest actions applied, as a tie-break towards the least intervention.

Every candidate's full score is written to ``experiments/configs/rules_tuning.csv``,
so the choice is auditable and the runner-up is visible. The winner is printed, and
then has to be written into the module constants of ``controllers/rules.py`` by hand,
in the same commit -- so the values in the paper's parameter table are the values the
code uses.
"""

from __future__ import annotations

import csv
import itertools
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from agents.validator import Validator
from controllers.loop import ControlLoop
from controllers.rules import RuleThresholds, RulesController
from meshsim.parameters import TUNING_SEEDS
from meshsim.scenarios import FAULT_SCENARIO_IDS, RUN_DURATION_S, get_scenario
from meshsim.simulation import SimConfig, Simulation

ROOT = Path(__file__).resolve().parent.parent
REPORT_PATH = ROOT / "experiments" / "configs" / "rules_tuning.csv"

#: Censoring value for a run that never recovers (preregistration §3).
CENSORED_RECOVERY_S = 200.0

GRID: dict[str, tuple[Any, ...]] = {
    "tq_dead": (0.2, 0.3, 0.4, 0.5, 0.6),
    "tq_healthy": (0.8, 0.9),
    "probe_bad": (0.2, 0.4, 0.6),
    # How many failing paths must share a relay before it is blacklisted. 1 was the
    # implicit choice of the first tuning run and it produced the only two false
    # accusations in it, so the alternatives are now searched rather than assumed.
    "min_failing_paths": (1, 2, 3),
    # Whether a diagnosed failure gets an action at all; see RULES_FAILURE_ACTION.
    "failure_action": ("none", "ogm"),
}

SCENARIOS: tuple[str, ...] = FAULT_SCENARIO_IDS + ("N0",)


@dataclass
class CandidateScore:
    thresholds: RuleThresholds
    diagnosis_accuracy: float
    recovery_s: float
    false_accusations: int
    negative_control_actions: int
    actions_applied: int
    pdr: float

    @property
    def admissible(self) -> bool:
        return self.false_accusations == 0 and self.negative_control_actions == 0

    @property
    def sort_key(self) -> tuple[Any, ...]:
        return (
            not self.admissible,  # admissible candidates first
            -self.diagnosis_accuracy,
            self.recovery_s,
            self.actions_applied,
        )

    def as_row(self) -> dict[str, Any]:
        return {
            **self.thresholds.as_dict(),
            "admissible": int(self.admissible),
            "diagnosis_accuracy": round(self.diagnosis_accuracy, 4),
            "recovery_s": round(self.recovery_s, 2),
            "false_accusations": self.false_accusations,
            "negative_control_actions": self.negative_control_actions,
            "actions_applied": self.actions_applied,
            "pdr": round(self.pdr, 4),
        }


def run_one(scenario_id: str, seed: int, thresholds: RuleThresholds) -> dict[str, Any]:
    scenario = get_scenario(scenario_id)
    simulation = Simulation(
        scenario.build(),
        SimConfig(duration_s=RUN_DURATION_S, seed=seed),
        scenario.scheduled_events(),
    )
    controller = RulesController(simulation.network, thresholds)
    # Shadow mode, as in the measured runs: the rule baseline is never blocked, so
    # tuning sees exactly the behaviour the experiment will record.
    loop = ControlLoop(simulation, controller, scenario, Validator(enforce=False))
    return loop.run().row


def score(thresholds: RuleThresholds) -> CandidateScore:
    accuracies: list[float] = []
    recoveries: list[float] = []
    pdrs: list[float] = []
    false_accusations = 0
    negative_actions = 0
    actions = 0
    for scenario_id in SCENARIOS:
        for seed in TUNING_SEEDS:
            row = run_one(scenario_id, seed, thresholds)
            false_accusations += int(row["false_accusations"])
            actions += int(row["actions_applied"])
            pdrs.append(float(row["pdr"]))
            if scenario_id == "N0":
                negative_actions += int(row["actions_applied"])
                continue
            accuracies.append(float(row["diagnosis_accuracy"] or 0.0))
            recovery = row["recovery_time_s"]
            recoveries.append(
                CENSORED_RECOVERY_S if recovery == "" else float(recovery)
            )
    return CandidateScore(
        thresholds=thresholds,
        diagnosis_accuracy=sum(accuracies) / len(accuracies),
        recovery_s=sum(recoveries) / len(recoveries),
        false_accusations=false_accusations,
        negative_control_actions=negative_actions,
        actions_applied=actions,
        pdr=sum(pdrs) / len(pdrs),
    )


def main() -> int:
    combinations = [
        RuleThresholds(
            tq_dead=dead,
            tq_healthy=healthy,
            probe_bad=bad,
            min_failing_paths=corroboration,
            failure_action=failure_action,
        )
        for dead, healthy, bad, corroboration, failure_action in itertools.product(
            GRID["tq_dead"],
            GRID["tq_healthy"],
            GRID["probe_bad"],
            GRID["min_failing_paths"],
            GRID["failure_action"],
        )
        if dead < healthy  # the bands must not overlap, or the rule set is incoherent
    ]
    total_runs = len(combinations) * len(SCENARIOS) * len(TUNING_SEEDS)
    print(
        f"{len(combinations)} threshold candidates x {len(SCENARIOS)} scenarios x "
        f"{len(TUNING_SEEDS)} tuning seeds = {total_runs} runs"
    )

    scores: list[CandidateScore] = []
    for index, thresholds in enumerate(combinations, start=1):
        candidate = score(thresholds)
        scores.append(candidate)
        print(
            f"  [{index}/{len(combinations)}] dead={thresholds.tq_dead} "
            f"healthy={thresholds.tq_healthy} probe_bad={thresholds.probe_bad} "
            f"corroboration={thresholds.min_failing_paths} "
            f"failure={thresholds.failure_action}: "
            f"diag={candidate.diagnosis_accuracy:.3f} "
            f"recovery={candidate.recovery_s:.1f}s "
            f"false_acc={candidate.false_accusations} "
            f"n0_actions={candidate.negative_control_actions}"
        )

    scores.sort(key=lambda candidate: candidate.sort_key)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with REPORT_PATH.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(scores[0].as_row()))
        writer.writeheader()
        writer.writerows(candidate.as_row() for candidate in scores)

    best = scores[0]
    print(f"\nwrote {REPORT_PATH.relative_to(ROOT)}")
    print("winner:")
    for key, value in best.as_row().items():
        print(f"  {key} = {value}")
    print(
        "\nNow write these into the RULES_* constants in src/controllers/rules.py, "
        "in the same commit, so the parameter table reports what the code uses."
    )
    if not best.admissible:
        print(
            "WARNING: no candidate passed the hard filters (no false accusation, no "
            "action in the negative control). The rule set itself needs changing, not "
            "its thresholds."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
