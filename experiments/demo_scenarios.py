"""Day-2 figure: PDR over time for each scenario on the 16-node grid.

Run it with:

    .venv\\Scripts\\python.exe -m experiments.demo_scenarios

Produces, from one seed:

* ``results/raw/day2_scenarios_summary.csv`` -- one row per scenario
* ``results/figures/day2_scenarios.png``     -- a panel per scenario against the no-fault run

No controller is involved: every panel shows what the mesh does on its own. That is the
baseline the controllers will later have to beat, and it is why the figure is worth having
before any controller exists.
"""

from __future__ import annotations

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from meshsim.scenarios import (  # noqa: E402
    FAULT_SCENARIO_IDS,
    FAULT_TIME_S,
    RUN_DURATION_S,
    get_scenario,
)
from meshsim.simulation import SimConfig, Simulation  # noqa: E402

BUCKET_S = 5.0
SEED = 1

REPO_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = REPO_ROOT / "results" / "raw"
FIGURE_DIR = REPO_ROOT / "results" / "figures"


def run(scenario_id: str, seed: int = SEED):
    scenario = get_scenario(scenario_id)
    simulation = Simulation(
        scenario.build(),
        SimConfig(duration_s=RUN_DURATION_S, seed=seed, metrics_bucket_s=BUCKET_S),
        scenario.scheduled_events(),
    )
    return scenario, simulation.run()


def main() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    FIGURE_DIR.mkdir(parents=True, exist_ok=True)

    _, baseline = run("N0")
    baseline_series = baseline.metrics.pdr_series(BUCKET_S)

    rows = []
    figure, axes_grid = plt.subplots(2, 2, figsize=(11.0, 6.4), sharex=True, sharey=True)

    for axes, scenario_id in zip(axes_grid.flat, FAULT_SCENARIO_IDS):
        scenario, result = run(scenario_id)
        metrics = result.metrics
        recovery = metrics.recovery_time_s(FAULT_TIME_S)

        rows.append(
            {
                "scenario": scenario.id,
                "name": scenario.name,
                "cause_label": scenario.cause_label,
                "seed": SEED,
                "topology": "grid_4x4",
                **metrics.summary(fault_time_s=FAULT_TIME_S),
                "drop_reasons": ";".join(
                    f"{reason}={count}" for reason, count in sorted(metrics.drop_reasons().items())
                ),
            }
        )

        axes.plot(
            [t for t, _ in baseline_series],
            [p for _, p in baseline_series],
            color="#9bb7d4",
            linestyle="--",
            linewidth=1.2,
            label="no fault",
        )
        series = metrics.pdr_series(BUCKET_S)
        axes.plot(
            [t for t, _ in series],
            [p for _, p in series],
            color="#b4503c",
            linewidth=1.6,
            label=scenario.name,
        )
        axes.axvline(FAULT_TIME_S, color="#888888", linewidth=0.9, linestyle=":")
        recovery_text = "never recovers" if recovery is None else f"recovers after {recovery:.0f} s"
        axes.set_title(
            f"{scenario.id}  {scenario.name} — {recovery_text}", fontsize=10, loc="left"
        )
        axes.set_ylim(-0.05, 1.1)
        axes.grid(True, alpha=0.25, linewidth=0.6)
        axes.legend(loc="lower left", frameon=False, fontsize=8)

    for axes in axes_grid[-1]:
        axes.set_xlabel("simulated time (s)")
    for axes in axes_grid[:, 0]:
        axes.set_ylabel(f"PDR ({BUCKET_S:.0f} s buckets)")

    figure.suptitle(
        "16-node grid, fault at t=100 s, no controller: what the mesh does on its own",
        fontsize=11,
    )
    figure.tight_layout()
    figure_path = FIGURE_DIR / "day2_scenarios.png"
    figure.savefig(figure_path, dpi=150)
    plt.close(figure)

    summary_path = RAW_DIR / "day2_scenarios_summary.csv"
    with summary_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    for row in rows:
        recovery = row["recovery_time_s"]
        recovery_text = "never" if recovery == "" else f"{float(recovery):.0f} s"
        print(
            f"{row['scenario']} {row['name']:<14} pdr={row['pdr']:.3f} "
            f"before={row['pdr_before_fault']:.3f} after={row['pdr_after_fault']:.3f} "
            f"recovery={recovery_text:>6}  {row['drop_reasons']}"
        )
    print(f"\nwrote {summary_path.relative_to(REPO_ROOT)}")
    print(f"wrote {figure_path.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
