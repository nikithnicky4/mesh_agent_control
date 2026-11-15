"""Grid-search the best *static* configuration per scenario -- the hindsight ceiling.

    .venv\\Scripts\\python.exe -m experiments.tune_best_static

For each scenario, every configuration in the grid is run on the tuning seeds and the
one with the highest mean PDR wins. The winners go to
``experiments/configs/best_static.json``, which ``controllers.best_static`` loads; the
whole search, every cell of it, goes to ``experiments/configs/best_static_search.csv``
so the paper can say what the runner-up was and by how much.

Why this baseline is run on the tuning seeds and not the measured ones
---------------------------------------------------------------------
``best_static`` is a hindsight bound in one respect only: it is **told the scenario**.
It is not given the seeds it will be measured on. Fitting it on the measured seeds
would make it an upper bound on *those particular runs* -- unbeatable by construction
and meaningless as a reference. Fitted on separate seeds it answers the question the
paper actually asks: how well could a well-chosen fixed configuration have done on
this kind of fault?

Expected outcome, stated before looking (so the result can contradict it)
------------------------------------------------------------------------
* S1/S2: a shorter OGM interval should help (faster detection, the overhead is not
  charged to PDR), and on S2 channel 6 escapes the interference zone entirely.
* S4/S5: no static configuration can stop a node from discarding forwarded data, so
  every configuration should land near ``fixed``. If one does much better, something
  in the attack model is leaking and the result must be investigated, not reported.
* 15 dBm should lose everywhere: at 80 m spacing it drops the range below the spacing
  and breaks the grid. Including it in the grid is how the paper can say that.
"""

from __future__ import annotations

import csv
import itertools
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from agents.validator import Validator
from controllers.best_static import SEARCH_GRID, BestStaticController
from controllers.loop import ControlLoop
from meshsim.parameters import TUNING_SEEDS
from meshsim.scenarios import FAULT_SCENARIO_IDS, RUN_DURATION_S, get_scenario
from meshsim.simulation import SimConfig, Simulation

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "experiments" / "configs" / "best_static.json"
SEARCH_PATH = ROOT / "experiments" / "configs" / "best_static_search.csv"
CENSORED_RECOVERY_S = 200.0

SCENARIOS: tuple[str, ...] = FAULT_SCENARIO_IDS + ("N0",)


def run_one(scenario_id: str, seed: int, config: dict[str, float | int]) -> dict[str, Any]:
    scenario = get_scenario(scenario_id)
    simulation = Simulation(
        scenario.build(),
        SimConfig(duration_s=RUN_DURATION_S, seed=seed),
        scenario.scheduled_events(),
    )
    controller = BestStaticController(scenario_id, config=config)
    loop = ControlLoop(simulation, controller, scenario, Validator(enforce=False))
    return loop.run().row


def evaluate(scenario_id: str, config: dict[str, float | int]) -> dict[str, Any]:
    pdrs: list[float] = []
    recoveries: list[float] = []
    unsafe = 0
    blocked = 0
    for seed in TUNING_SEEDS:
        row = run_one(scenario_id, seed, config)
        pdrs.append(float(row["pdr"]))
        recovery = row["recovery_time_s"]
        recoveries.append(CENSORED_RECOVERY_S if recovery == "" else float(recovery))
        unsafe += int(row["unsafe_changes_applied"])
        blocked += int(row["plans_blocked"])
    return {
        "scenario": scenario_id,
        **config,
        "pdr": round(sum(pdrs) / len(pdrs), 4),
        "recovery_s": round(sum(recoveries) / len(recoveries), 2),
        "unsafe_changes_applied": unsafe,
        "plans_blocked": blocked,
        "seeds": len(TUNING_SEEDS),
    }


def main() -> int:
    grid = [
        dict(zip(SEARCH_GRID, values))
        for values in itertools.product(*SEARCH_GRID.values())
    ]
    print(
        f"{len(grid)} configurations x {len(SCENARIOS)} scenarios x "
        f"{len(TUNING_SEEDS)} tuning seeds = {len(grid) * len(SCENARIOS) * len(TUNING_SEEDS)} runs"
    )

    results: list[dict[str, Any]] = []
    best: dict[str, dict[str, Any]] = {}
    for scenario_id in SCENARIOS:
        scenario_results = []
        for index, config in enumerate(grid, start=1):
            outcome = evaluate(scenario_id, config)
            scenario_results.append(outcome)
            results.append(outcome)
            print(
                f"  {scenario_id} [{index}/{len(grid)}] {config}: "
                f"pdr={outcome['pdr']:.4f} recovery={outcome['recovery_s']:.1f}s"
            )
        # Highest PDR wins; ties go to the lower recovery time, then to the longer
        # OGM interval (the cheaper configuration), so the choice is deterministic.
        scenario_results.sort(
            key=lambda row: (-row["pdr"], row["recovery_s"], -row["ogm_interval_s"])
        )
        winner = scenario_results[0]
        best[scenario_id] = {
            "ogm_interval_s": winner["ogm_interval_s"],
            "tx_power_dbm": winner["tx_power_dbm"],
            "channel": winner["channel"],
            "pdr_on_tuning_seeds": winner["pdr"],
            "recovery_s_on_tuning_seeds": winner["recovery_s"],
            "runner_up_pdr": scenario_results[1]["pdr"] if len(scenario_results) > 1 else None,
        }
        print(f"  -> {scenario_id} winner: {best[scenario_id]}")

    SEARCH_PATH.parent.mkdir(parents=True, exist_ok=True)
    with SEARCH_PATH.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)

    CONFIG_PATH.write_text(
        json.dumps(
            {
                "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "tuning_seeds": list(TUNING_SEEDS),
                "grid": {key: list(values) for key, values in SEARCH_GRID.items()},
                "note": (
                    "Hindsight upper bound: the controller is told the scenario. Fitted "
                    "on the tuning seeds only, never on the measured seeds."
                ),
                "best": best,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"\nwrote {CONFIG_PATH.relative_to(ROOT)} and {SEARCH_PATH.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
