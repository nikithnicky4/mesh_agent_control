"""Day-1 figure: PDR over time on the 4-node line, with and without a node failure.

Run it with:

    .venv\\Scripts\\python.exe -m experiments.demo_node_failure

It produces, from the same seed:

* ``results/raw/day1_node_failure_packets.csv``  -- every packet of the failure run
* ``results/raw/day1_node_failure_summary.csv``  -- one summary row per run
* ``results/figures/day1_node_failure.png``      -- the figure

Topology G - A - B - C: A is the only path from B and C to the gateway, so failing
it at t = 100 s stops all delivery from those two nodes. The point of the figure is
not that the number is interesting -- it is that the pipeline (OGMs -> TQ -> routes
-> packets -> PDR) reacts to a fault at all, and that the reaction is visible.
"""

from __future__ import annotations

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # no display on this machine; write straight to a file
import matplotlib.pyplot as plt  # noqa: E402

from meshsim.network import line_topology  # noqa: E402
from meshsim.simulation import ScheduledEvent, SimConfig, Simulation  # noqa: E402

DURATION_S = 300.0
FAULT_TIME_S = 100.0
BUCKET_S = 5.0
SEED = 1

REPO_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = REPO_ROOT / "results" / "raw"
FIGURE_DIR = REPO_ROOT / "results" / "figures"


def run(with_failure: bool):
    """One run of the 4-node line, optionally killing A at the fault time."""
    config = SimConfig(duration_s=DURATION_S, seed=SEED, metrics_bucket_s=BUCKET_S)
    events = (
        [ScheduledEvent(FAULT_TIME_S, lambda net: net.fail_node("A"), "fail node A")]
        if with_failure
        else []
    )
    return Simulation(line_topology(), config, events).run()


def main() -> None:
    baseline = run(with_failure=False)
    failure = run(with_failure=True)

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    FIGURE_DIR.mkdir(parents=True, exist_ok=True)

    failure.metrics.write_packet_csv(RAW_DIR / "day1_node_failure_packets.csv")

    rows = []
    for label, result in (("no_fault", baseline), ("node_A_fails", failure)):
        row = {"run": label, "seed": SEED, "topology": "line_4"}
        row.update(result.metrics.summary(fault_time_s=FAULT_TIME_S))
        rows.append(row)
    summary_path = RAW_DIR / "day1_node_failure_summary.csv"
    with summary_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    figure, axes = plt.subplots(figsize=(8.0, 4.2))
    for label, result, style in (
        ("no fault", baseline, {"color": "#4a7ba7", "linestyle": "--"}),
        ("node A fails at t=100 s", failure, {"color": "#b4503c", "linestyle": "-"}),
    ):
        series = result.metrics.pdr_series(BUCKET_S)
        axes.plot(
            [t for t, _ in series],
            [p for _, p in series],
            label=label,
            linewidth=1.8,
            **style,
        )
    axes.axvline(FAULT_TIME_S, color="#888888", linewidth=1.0, linestyle=":")
    axes.annotate(
        "fault injected",
        xy=(FAULT_TIME_S, 1.02),
        xytext=(FAULT_TIME_S + 6, 1.02),
        fontsize=9,
        color="#555555",
    )
    axes.set_xlabel("simulated time (s)")
    axes.set_ylabel(f"packet delivery ratio ({BUCKET_S:.0f} s buckets)")
    axes.set_title("4-node line G-A-B-C: delivery stops when the only relay fails")
    axes.set_ylim(-0.05, 1.12)
    axes.set_xlim(0, DURATION_S)
    axes.grid(True, alpha=0.25, linewidth=0.6)
    axes.legend(loc="lower left", frameon=False, fontsize=9)
    figure.tight_layout()
    figure_path = FIGURE_DIR / "day1_node_failure.png"
    figure.savefig(figure_path, dpi=150)
    plt.close(figure)

    for row in rows:
        # "" means never recovered; 0.0 means recovered in the first bucket. Testing
        # truthiness would collapse the two, which is why the check is explicit.
        recovery = row["recovery_time_s"]
        recovery_text = "never" if recovery == "" else f"{float(recovery):.0f} s"
        print(
            f"{row['run']:>14}  PDR={row['pdr']:.3f}  "
            f"before={row['pdr_before_fault']:.3f}  after={row['pdr_after_fault']:.3f}  "
            f"recovery={recovery_text}  "
            f"OGMs={row['ogm_transmissions']}"
        )
    print(f"\nwrote {summary_path.relative_to(REPO_ROOT)}")
    print(f"wrote {figure_path.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
