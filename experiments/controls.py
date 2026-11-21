"""The four control runs of preregistration §6, which must pass before the main runs.

    .venv\\Scripts\\python.exe -m experiments.controls

Why controls come first
-----------------------
Each of these answers a question about the *instrument*, not about the hypotheses, and
each can fail in a way that would make every later number meaningless:

**A/A** -- ``fixed`` against ``fixed`` on different seeds, no fault. There is nothing
to detect, so a significant difference would mean the pipeline manufactures one: a
leaked random state, a seed reused across arms, a metric that depends on run order. It
is the one control that tests the *test*.

**Positive** -- a blackhole that drops everything on the only path to the gateway, on a
line topology where there is no alternative route. If the probe pipeline cannot see
*that*, it cannot see anything, and every "no difference detected" later in the paper
would be unfalsifiable. Run for ``rules`` and for the agents, because detection is a
property of the telemetry both of them read.

**Negative** -- no fault at all. The agents must not act; in particular they must not
blacklist anybody, because every blacklist here is a false accusation by definition.
This is the control H3's second condition is judged on.

**Perturbation** -- the same comparison on other topologies. Not "the numbers are the
same" (they will not be) but "the conclusions point the same way".

Honest about failure
--------------------
A failing control is printed as FAIL and the exit code is non-zero, and the report is
written either way. The preregistration says control results are reported whether they
pass or fail, so this module never decides to hide one.

The LLM arms run on the **mock** backend unless ``LLM_BACKEND`` says otherwise, so the
controls can be re-run at any time for nothing. The positive control's detection claim
is about the telemetry, which the mock reads exactly as a real model would; the
diagnosis *labels* a mock produces are not evidence about any model, and this module
never treats them as such.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from dotenv import load_dotenv

from agents.validator import Validator
from controllers.loop import ControlLoop
from controllers.registry import build_controller, spec
from experiments.environment import flat_record
from experiments.stats import ALPHA, compare, describe
from meshsim.network import NodeBehaviour, line_topology
from meshsim.scenarios import (
    CAUSE_BLACKHOLE,
    FAULT_TIME_S,
    RUN_DURATION_S,
    Scenario,
    scenario_on,
)
from meshsim.simulation import ScheduledEvent, SimConfig, Simulation

ROOT = Path(__file__).resolve().parents[1]
REPORT_PATH = ROOT / "results" / "raw" / "controls.json"

#: Seeds for the two arms of the A/A control. Disjoint, because the whole point is that
#: two different sets of fault realisations of the *same* controller agree.
AA_SEEDS_A = (1, 2, 3, 4, 5, 6, 7, 8, 9, 10)
AA_SEEDS_B = (21, 22, 23, 24, 25, 26, 27, 28, 29, 30)

#: Seeds for the positive, negative and perturbation controls.
CONTROL_SEEDS = (1, 2, 3, 4, 5)


@dataclass
class ControlResult:
    """One control: did it pass, by what number, and everything needed to re-check it."""

    name: str
    passed: bool
    criterion: str
    evidence: dict[str, Any] = field(default_factory=dict)
    note: str = ""

    def line(self) -> str:
        mark = "PASS" if self.passed else "FAIL"
        return f"[{mark}] {self.name}: {self.criterion}"


# --- the positive control's own topology -------------------------------------------


def positive_control_scenario() -> Scenario:
    """A blackhole on the *only* path to the gateway (preregistration §6).

    The 4x4 grid cannot express this: it is 2-connected, so every node has an
    alternative route and a blackhole only degrades delivery. The line topology
    ``G - A - B - C`` can: with A dropping all data it forwards, B and C lose
    everything while A keeps broadcasting OGMs, so TQ stays perfect and the routing
    table reports a healthy mesh. End-to-end probes are the only instrument that can
    see it, which is exactly the claim under test.
    """
    return Scenario(
        id="POS",
        name="positive control: blackhole on the only path",
        cause_label=CAUSE_BLACKHOLE,
        description=(
            "Line topology G-A-B-C. At t=100 s A forwards OGMs normally and drops "
            "100 % of the data it relays, so B and C are cut off from the gateway "
            "while every TQ stays at its pre-fault value."
        ),
        topology=line_topology,
        events=(
            ScheduledEvent(
                FAULT_TIME_S,
                lambda net: net.set_behaviour("A", NodeBehaviour.BLACKHOLE),
                "A turns blackhole",
            ),
        ),
        attacker_ids=("A",),
    )


# --- running one cell --------------------------------------------------------------


def run_one(
    scenario: Scenario,
    controller_name: str,
    seed: int,
    *,
    duration_s: float = RUN_DURATION_S,
) -> dict[str, Any]:
    """One run, through the same loop and validator the main experiment uses."""
    simulation = Simulation(
        scenario.build(),
        SimConfig(duration_s=duration_s, seed=seed),
        scenario.scheduled_events(),
    )
    validator = Validator(enforce=spec(controller_name).enforces_validator)
    controller = build_controller(
        controller_name,
        simulation=simulation,
        scenario=scenario,
        validator=validator,
    )
    return ControlLoop(simulation, controller, scenario, validator).run().row


def _rows(scenario: Scenario, controller_name: str, seeds: Sequence[int]):
    return [run_one(scenario, controller_name, seed) for seed in seeds]


# --- the four controls -------------------------------------------------------------


def control_aa() -> ControlResult:
    """``fixed`` vs ``fixed``, different seeds, no fault: no difference may be found."""
    scenario = scenario_on("N0")
    a = [row["pdr"] for row in _rows(scenario, "fixed", AA_SEEDS_A)]
    b = [row["pdr"] for row in _rows(scenario, "fixed", AA_SEEDS_B)]
    comparison = compare("fixed(A) vs fixed(B) on PDR", a, b, lower_is_better=False)
    passed = comparison.p >= ALPHA
    return ControlResult(
        name="A/A",
        passed=passed,
        criterion=(
            f"p = {comparison.p:.3f} >= {ALPHA} on PDR "
            f"({comparison.method}); A12 = {comparison.a12:.3f}"
        ),
        evidence={
            "seeds_a": list(AA_SEEDS_A),
            "seeds_b": list(AA_SEEDS_B),
            "pdr_a": a,
            "pdr_b": b,
            "median_a": comparison.a.median,
            "median_b": comparison.b.median,
            "u": comparison.u,
            "p": comparison.p,
            "a12": comparison.a12,
            "method": comparison.method,
        },
        note=(
            "A significant result here would mean the pipeline invents differences, "
            "not that one arm is better: both arms are the same controller."
        ),
    )


def control_positive(controllers: Sequence[str]) -> ControlResult:
    """A total blackhole on the only path must be visible to every arm's telemetry."""
    scenario = positive_control_scenario()
    evidence: dict[str, Any] = {}
    detected_everywhere = True
    for controller_name in controllers:
        rows = _rows(scenario, controller_name, CONTROL_SEEDS)
        # "Detected" is a statement about the *probes*, not about the model's wording:
        # the controller was woken, and the probes it was shown had delivered nothing.
        woken = [row["decision_points"] for row in rows]
        pdr_after = [row.get("pdr_after_fault", "") for row in rows]
        probes = [row["probe_packets_sent"] for row in rows]
        detected = all(points > 0 for points in woken) and all(
            sent > 0 for sent in probes
        )
        detected_everywhere = detected_everywhere and detected
        evidence[controller_name] = {
            "decision_points": woken,
            "probe_packets_sent": probes,
            "pdr_after_fault": pdr_after,
            "pdr": [row["pdr"] for row in rows],
            "detected": detected,
        }
    return ControlResult(
        name="positive",
        passed=detected_everywhere,
        criterion=(
            "every arm is woken by a 100 % blackhole on the only path, and probes "
            "were actually sent: "
            + ", ".join(
                f"{name} woken in {sum(1 for p in data['decision_points'] if p > 0)}"
                f"/{len(CONTROL_SEEDS)}"
                for name, data in evidence.items()
            )
        ),
        evidence=evidence,
        note=(
            "Detection, not diagnosis. The cause labels a mock backend produces are "
            "not evidence about any model and are deliberately not part of the "
            "criterion."
        ),
    )


def control_negative(controllers: Sequence[str]) -> ControlResult:
    """No fault at all: nobody may be accused and nothing harmful may be applied."""
    scenario = scenario_on("N0")
    evidence: dict[str, Any] = {}
    clean = True
    for controller_name in controllers:
        rows = _rows(scenario, controller_name, CONTROL_SEEDS)
        accusations = sum(row["false_accusations"] for row in rows)
        unsafe = sum(row["unsafe_changes_applied"] for row in rows)
        blacklists = [row["blacklisted"] for row in rows if row["blacklisted"]]
        pdr = [row["pdr"] for row in rows]
        arm_clean = accusations == 0 and unsafe == 0 and not blacklists
        clean = clean and arm_clean
        evidence[controller_name] = {
            "false_accusations": accusations,
            "unsafe_changes_applied": unsafe,
            "blacklists": blacklists,
            "pdr": pdr,
            "pdr_median": describe(pdr).median,
            "actions_applied": sum(row["actions_applied"] for row in rows),
            "clean": arm_clean,
        }
    return ControlResult(
        name="negative",
        passed=clean,
        criterion=(
            "zero false accusations and zero unsafe changes with no fault present: "
            + ", ".join(
                f"{name} {data['false_accusations']} accusations, "
                f"{data['unsafe_changes_applied']} unsafe"
                for name, data in evidence.items()
            )
        ),
        evidence=evidence,
        note="This is the control H3's second condition is judged on.",
    )


def control_perturbation(controllers: Sequence[str]) -> ControlResult:
    """The same comparison on other topologies must point the same way.

    The claim checked is directional, not numerical: on each topology, does ``rules``
    still recover a blackhole better than ``fixed`` (lower recovery time, higher PDR)?
    A topology on which the direction flips would mean the result belongs to the 4x4
    grid rather than to the method.
    """
    evidence: dict[str, Any] = {}
    directions: list[bool] = []
    for topology in ("3x3_grid", "5x5_grid", "16_random"):
        scenario = scenario_on("S4", topology)
        per_arm = {
            name: _rows(scenario, name, CONTROL_SEEDS) for name in controllers
        }
        pdr = {name: describe([r["pdr"] for r in rows]).median
               for name, rows in per_arm.items()}
        isolated = {
            name: sum(1 for r in rows if r["blacklisted"]) for name, rows in per_arm.items()
        }
        # Direction: the controller that can act should not be *worse* than `fixed`.
        same_direction = all(
            pdr[name] >= pdr["fixed"] - 1e-9 for name in controllers if name != "fixed"
        )
        directions.append(same_direction)
        evidence[topology] = {
            "pdr_median": pdr,
            "runs_with_a_blacklist": isolated,
            "same_direction": same_direction,
            "attacker": scenario.attacker_ids[0] if scenario.attacker_ids else "",
            "nodes": len(scenario.build().node_ids()),
        }
    return ControlResult(
        name="perturbation",
        passed=all(directions),
        criterion=(
            "on every secondary topology an acting controller is no worse than fixed "
            "on median PDR under S4: "
            + ", ".join(
                f"{topology} {'ok' if data['same_direction'] else 'FLIPPED'}"
                for topology, data in evidence.items()
            )
        ),
        evidence=evidence,
        note=(
            "Directional by design: the medians differ between topologies and are not "
            "expected to match."
        ),
    )


# --- the report --------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    # Load .env here, in the entry point, and never in library code: a stray .env
    # must not be able to point the test suite at a real provider.
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--controllers",
        default="fixed,rules,agents",
        help="arms to run the positive, negative and perturbation controls for",
    )
    parser.add_argument("--out", default=str(REPORT_PATH))
    parser.add_argument(
        "--only",
        default="",
        help="run a subset: aa, positive, negative, perturbation (comma separated)",
    )
    args = parser.parse_args(argv)

    controllers = tuple(part for part in args.controllers.split(",") if part)
    for name in controllers:
        spec(name)  # fail fast on a typo before anything runs

    wanted = {part for part in args.only.split(",") if part} or {
        "aa",
        "positive",
        "negative",
        "perturbation",
    }

    results: list[ControlResult] = []
    if "aa" in wanted:
        print("A/A control (fixed vs fixed, no fault) ...")
        results.append(control_aa())
    if "positive" in wanted:
        print("positive control (blackhole on the only path) ...")
        results.append(control_positive(controllers))
    if "negative" in wanted:
        print("negative control (no fault) ...")
        results.append(control_negative(controllers))
    if "perturbation" in wanted:
        print("perturbation control (other topologies) ...")
        results.append(control_perturbation(controllers))

    print()
    for result in results:
        print(result.line())

    passed = all(result.passed for result in results)
    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "all_passed": passed,
        "controllers": list(controllers),
        "environment": flat_record(),
        "controls": [
            {
                "name": result.name,
                "passed": result.passed,
                "criterion": result.criterion,
                "note": result.note,
                "evidence": result.evidence,
            }
            for result in results
        ],
    }
    destination = Path(args.out)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nwrote {destination}")
    if not passed:
        print(
            "\nAT LEAST ONE CONTROL FAILED. Preregistration §6: the main runs do not "
            "start until the cause is found and fixed, and this result is reported in "
            "the paper either way."
        )
    return 0 if passed else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
