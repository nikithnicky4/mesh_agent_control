"""The experiment runner: one command produces every row in ``results/raw``.
    .venv\\Scripts\\python.exe -m experiments.run --all
    .venv\\Scripts\\python.exe -m experiments.run --controllers fixed,rules --seeds 1-3
    .venv\\Scripts\\python.exe -m experiments.run --pilot
Four properties the experiment protocol requires of it:
**Resumable.** Each run writes its own one-row CSV named after the run, and a run
whose file already exists is skipped. Free LLM tiers have daily caps, so the 360-run
matrix has to survive being interrupted and continued the next day -- and raw data is
never rewritten, only added (project plan: never delete raw data).
**Randomised order.** The run list is shuffled with a recorded seed
(``RUN_ORDER_SEED``), so a slow drift in the machine's state -- thermal throttling, a
provider getting slower during the day -- cannot land entirely on one controller and
look like a result. The order actually used is written to the manifest.
**Self-describing.** Every row carries the environment record: commit hash, library
versions, CPU, and the model id. A row that cannot say what produced it cannot be
defended.
**Honest about failure.** A run that raises is recorded in the manifest as failed,
with the exception text, and the others continue. A missing row is visible in the
analysis; a silently swallowed one is not.
"""
from __future__ import annotations
import argparse
import csv
import json
import random
import time
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from dotenv import load_dotenv
from agents.llm_client import LLM_LOG_DIR
from agents.validator import Validator
from controllers.loop import ControlLoop
from controllers.registry import OFFLINE_CONTROLLERS, PRIMARY_CONTROLLERS, build_controller, spec
from meshsim.parameters import PRIMARY_SEEDS, RUN_ORDER_SEED
from meshsim.scenarios import (
    FAULT_SCENARIO_IDS,
    RUN_DURATION_S,
    Scenario,
    TOPOLOGIES,
    scenario_on,
)
from meshsim.simulation import SimConfig, Simulation
from experiments.environment import environment_record, flat_record
ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "results" / "raw" / "runs"
LOG_DIR = ROOT / "logs" / "runs"
MANIFEST_PATH = ROOT / "results" / "raw" / "manifest.jsonl"
COMBINED_PATH = ROOT / "results" / "raw" / "all_runs.csv"
#: The scenarios of the confirmatory matrix plus the negative control, which is a
#: control run (preregistration §6) and must be produced for every controller too.
DEFAULT_SCENARIOS: tuple[str, ...] = FAULT_SCENARIO_IDS + ("N0",)
@dataclass(frozen=True)
class RunSpec:
    """One cell of the run matrix: ``(topology, scenario, controller, seed)``.
    ``topology`` is a name from :data:`meshsim.scenarios.TOPOLOGIES`, not a pair of
    grid dimensions, because the secondary runs of §4 include a random layout that has
    no rows and no columns -- and because the fault has to be re-aimed at whichever
    node plays the same role in the new mesh (``scenario_on``), which a bare
    ``rows x cols`` could not express.
    """
    scenario_id: str
    controller: str
    seed: int
    topology: str = "4x4_grid"
    duration_s: float = RUN_DURATION_S
    @property
    def run_id(self) -> str:
        return (
            f"{self.topology}_{self.scenario_id}_{self.controller}"
            f"_seed{self.seed:02d}"
        )
    def csv_path(self, directory: Path) -> Path:
        return directory / f"{self.run_id}.csv"
def build_matrix(
    *,
    scenarios: tuple[str, ...],
    controllers: tuple[str, ...],
    seeds: tuple[int, ...],
    topology: str = "4x4_grid",
    duration_s: float = RUN_DURATION_S,
) -> list[RunSpec]:
    """Every cell of the matrix, then shuffled with the recorded order seed."""
    matrix = [
        RunSpec(scenario_id, controller, seed, topology, duration_s)
        for scenario_id in scenarios
        for controller in controllers
        for seed in seeds
    ]
    random.Random(RUN_ORDER_SEED).shuffle(matrix)
    return matrix
def execute(
    run: RunSpec,
    *,
    write_packets: bool = False,
    log_dir: Path = LOG_DIR,
    llm_log_dir: Path = LLM_LOG_DIR,
    packets_dir: Path | None = None,
) -> dict[str, Any]:
    """Run one cell and return its results row, plus its decision log on disk."""
    scenario: Scenario = scenario_on(run.scenario_id, run.topology)
    network = scenario.build()
    simulation = Simulation(
        network,
        SimConfig(duration_s=run.duration_s, seed=run.seed),
        scenario.scheduled_events(),
    )
    # Built before the controller: the two-agent arms are handed this very instance,
    # so the planner's retry is judged by the rule that will judge the final plan.
    validator = Validator(enforce=spec(run.controller).enforces_validator)
    controller = build_controller(
        run.controller,
        simulation=simulation,
        scenario=scenario,
        validator=validator,
        # The prompt log is named after the *run*, not the cell: without this every
        # seed of one cell would append to the same file and a diagnosis could no
        # longer be traced back to the run it came from.
        **(
            {"run_id": run.run_id, "llm_log_dir": llm_log_dir}
            if spec(run.controller).uses_llm
            else {}
        ),
    )
    loop = ControlLoop(simulation, controller, scenario, validator)
    started = time.perf_counter()
    result = loop.run()
    wall_clock_s = time.perf_counter() - started
    row = dict(result.row)
    row["run_id"] = run.run_id
    row["topology"] = run.topology
    row["wall_clock_s"] = round(wall_clock_s, 3)
    row.update(flat_record())
    log_dir.mkdir(parents=True, exist_ok=True)
    (log_dir / f"{run.run_id}.json").write_text(
        json.dumps(
            {
                "run_id": run.run_id,
                "scenario": run.scenario_id,
                "controller": run.controller,
                "seed": run.seed,
                "row": row,
                "decisions": [entry.to_dict() for entry in result.log],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    if write_packets:
        destination = packets_dir or (RAW_DIR.parent / "packets")
        result.simulation.metrics.write_packet_csv(
            destination / f"{run.run_id}_packets.csv"
        )
    return row
def write_row(path: Path, row: dict[str, Any]) -> None:
    """One run, one file: the unit of resumability."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(row))
        writer.writeheader()
        writer.writerow(row)
def append_manifest(entry: dict[str, Any], path: Path = MANIFEST_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry) + "\n")
def combine(directory: Path = RAW_DIR, destination: Path = COMBINED_PATH) -> Path | None:
    """Concatenate every per-run CSV into one table for the analysis.
    Regenerated from the per-run files every time, so it is a *view* of the raw data
    and never the only copy of it. Columns are the union over all rows, because an
    older row may predate a column that was added later.
    """
    files = sorted(directory.glob("*.csv"))
    if not files:
        return None
    rows: list[dict[str, str]] = []
    for path in files:
        with path.open(encoding="utf-8") as handle:
            rows.extend(csv.DictReader(handle))
    fieldnames: list[str] = []
    for row in rows:
        for key in row:
            if key not in fieldnames:
                fieldnames.append(key)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, restval="")
        writer.writeheader()
        writer.writerows(rows)
    return destination
def parse_seeds(text: str) -> tuple[int, ...]:
    """``1-10``, ``1,2,3`` or a mix of both."""
    seeds: list[int] = []
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            start, end = part.split("-", 1)
            seeds.extend(range(int(start), int(end) + 1))
        else:
            seeds.append(int(part))
    return tuple(dict.fromkeys(seeds))
def main(argv: list[str] | None = None) -> int:
    # Load .env here, in the entry point, and never in library code: a stray .env
    # must not be able to point the test suite at a real provider.
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--all", action="store_true", help="the full confirmatory matrix")
    parser.add_argument(
        "--pilot",
        action="store_true",
        help="preregistration §8: 2 scenarios x 3 seeds x a short run",
    )
    parser.add_argument("--scenarios", default=",".join(DEFAULT_SCENARIOS))
    parser.add_argument(
        "--controllers",
        default=",".join(OFFLINE_CONTROLLERS),
        help="comma-separated; the default is the three that need no LLM",
    )
    parser.add_argument("--seeds", default=",".join(str(s) for s in PRIMARY_SEEDS))
    parser.add_argument(
        "--topology",
        default="4x4_grid",
        help="one of: " + ", ".join(sorted(TOPOLOGIES)),
    )
    parser.add_argument("--duration", type=float, default=RUN_DURATION_S)
    parser.add_argument("--out", default=str(RAW_DIR))
    parser.add_argument("--packets", action="store_true", help="also write per-packet CSVs")
    parser.add_argument("--force", action="store_true", help="re-run runs that already exist")
    parser.add_argument("--dry-run", action="store_true", help="list the runs and stop")
    parser.add_argument("--limit", type=int, default=0, help="run at most N cells")
    args = parser.parse_args(argv)
    if args.all:
        controllers = PRIMARY_CONTROLLERS
        scenarios = DEFAULT_SCENARIOS
        seeds = PRIMARY_SEEDS
        duration = RUN_DURATION_S
    elif args.pilot:
        controllers = tuple(args.controllers.split(","))
        scenarios = ("S4", "S2")
        seeds = (1, 2, 3)
        duration = 150.0
    else:
        controllers = tuple(part for part in args.controllers.split(",") if part)
        scenarios = tuple(part for part in args.scenarios.split(",") if part)
        seeds = parse_seeds(args.seeds)
        duration = args.duration
    # Every artefact of a run lands next to its output directory, so a smoke test
    # with --out pointing elsewhere cannot write into results/raw or logs/.
    #
    # The names carry the batch (the output directory's own name), because two batches
    # under one parent -- ``pilot/runs`` and ``pilot/d5``, say -- would otherwise share
    # one ``logs/`` directory, one manifest and one combined table, and the second
    # batch would silently overwrite the first batch's per-run logs. The resumable
    # runner protects the per-run CSVs by skipping them; nothing protected the logs.
    # "Never delete raw data" has to hold without the operator having to remember it.
    directory = Path(args.out)
    default_out = directory.resolve() == RAW_DIR.resolve()
    batch = directory.name
    log_dir = LOG_DIR if default_out else directory.parent / "logs" / batch
    # The prompt log is appended to, and a run id repeats across batches, so a batch
    # writing into the default directory would add its rows to whatever an earlier
    # batch of the same cells left there -- mock and real answers in one file.
    llm_log_dir = LLM_LOG_DIR if default_out else directory.parent / "logs" / batch / "llm"
    manifest_path = (
        MANIFEST_PATH if default_out else directory.parent / f"{batch}_manifest.jsonl"
    )
    combined_path = (
        COMBINED_PATH if default_out else directory.parent / f"{batch}_all_runs.csv"
    )
    matrix = build_matrix(
        scenarios=scenarios,
        controllers=controllers,
        seeds=seeds,
        topology=args.topology,
        duration_s=duration,
    )
    if args.limit:
        matrix = matrix[: args.limit]
    print(
        f"{len(matrix)} runs: {len(scenarios)} scenarios x {len(controllers)} "
        f"controllers x {len(seeds)} seeds, order seed {RUN_ORDER_SEED}"
    )
    if args.dry_run:
        for run in matrix:
            marker = "skip" if run.csv_path(directory).exists() else "run "
            print(f"  [{marker}] {run.run_id}")
        return 0
    environment = environment_record()
    if environment["git"]["git_dirty"]:
        print(
            "WARNING: the working tree has uncommitted changes, so these runs cannot "
            "be reproduced from the commit hash alone (env_git_dirty=True in every row)."
        )
    done = failed = skipped = 0
    started_all = time.perf_counter()
    for index, run in enumerate(matrix, start=1):
        path = run.csv_path(directory)
        if path.exists() and not args.force:
            skipped += 1
            continue
        try:
            row = execute(
                run,
                write_packets=args.packets,
                log_dir=log_dir,
                llm_log_dir=llm_log_dir,
                packets_dir=directory.parent / "packets",
            )
        except Exception as error:  # noqa: BLE001 - one bad cell must not stop the matrix
            failed += 1
            append_manifest(
                {
                    "run_id": run.run_id,
                    "status": "failed",
                    "error": f"{type(error).__name__}: {error}",
                    "traceback": traceback.format_exc(limit=5),
                },
                manifest_path,
            )
            print(f"  [{index}/{len(matrix)}] FAILED {run.run_id}: {error}")
            continue
        write_row(path, row)
        append_manifest(
            {
                "run_id": run.run_id,
                "status": "ok",
                "order_index": index,
                "scenario": run.scenario_id,
                "controller": run.controller,
                "seed": run.seed,
                "pdr": row.get("pdr"),
                "recovery_time_s": row.get("recovery_time_s"),
                "git_commit": row.get("env_git_commit"),
                "recorded_at_utc": row.get("env_recorded_at_utc"),
            },
            manifest_path,
        )
        done += 1
        print(
            f"  [{index}/{len(matrix)}] {run.run_id}: pdr={row.get('pdr')} "
            f"recovery={row.get('recovery_time_s')!r} "
            f"diag={row.get('diagnosis_accuracy')!r} "
            f"applied={row.get('actions_applied')}"
        )
    combined = combine(directory, combined_path)
    elapsed = time.perf_counter() - started_all
    print(
        f"{done} run, {skipped} already present, {failed} failed, in {elapsed:.1f}s"
        + (f"; combined -> {combined}" if combined else "")
    )
    return 1 if failed else 0
if __name__ == "__main__":
    raise SystemExit(main())
