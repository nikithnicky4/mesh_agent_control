"""What each validator refused, broken down by check, for both architectures.

    python -m experiments.refusals                 # writes results/raw/refusals_by_check.csv

**Why this is reconstructed rather than read off a column.** The run CSVs record the local
arm's breakdown (``local_rejections_by_check``) but only *totals* for the centralised arm
(``plans_blocked``, ``validator_rejections``). The per-check detail for the centralised arm
was never written to a column -- but it is in the committed run logs, where every decision
carries its validator verdict including a ``violations`` list. So the figure the brief asks
for is recoverable exactly, from data that is already committed, with no re-running.

**The two arms do not share a check list, and the output must not pretend they do.** The
centralised validator can ask "does the mesh stay connected" because it sees the whole
mesh; the local one structurally cannot, and checks only "do I keep a route" (decentralised
plan 4.5). Putting the two side by side is a comparison of *vocabularies*, not of one
metric split in two, and every table and caption built from this says so.

**One refusal can violate several checks.** The per-check numbers therefore sum to more
than the number of refused decisions, and both figures are reported: the total is the
number of plans stopped, the breakdown is the number of reasons.
"""

from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_RUN_LOGS = ROOT / "logs" / "runs"
DEFAULT_RUNS = ROOT / "results" / "raw" / "runs"
DEFAULT_OUT = ROOT / "results" / "raw" / "refusals_by_check.csv"

#: The scenarios of the confirmatory matrix. N0 is a control and is not pooled (A10).
CONFIRMATORY = ("S1", "S2", "S3", "S4", "S5", "S6")


def centralised_by_check(
    log_dir: Path = DEFAULT_RUN_LOGS, *, controller: str = "agents"
) -> tuple[Counter, int, int]:
    """``(checks, refused_decisions, runs)`` for the centralised arm, from the run logs.

    A decision counts as refused when its verdict is not ``approved``. Each name in that
    verdict's ``violations`` list is counted once, so a plan stopped by two checks adds
    one to each.
    """
    checks: Counter = Counter()
    refused = 0
    runs = 0
    if not log_dir.exists():
        return checks, refused, runs
    for path in sorted(log_dir.glob("*.json")):
        try:
            record: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            continue
        if record.get("controller") != controller:
            continue
        if record.get("scenario") not in CONFIRMATORY:
            continue
        runs += 1
        for decision in record.get("decisions") or []:
            verdict = decision.get("verdict") or {}
            if verdict.get("approved", True):
                continue
            refused += 1
            for name in verdict.get("violations") or []:
                checks[name if isinstance(name, str) else json.dumps(name)] += 1
    return checks, refused, runs


def local_by_check(
    runs_dir: Path = DEFAULT_RUNS, *, controller: str = "agents_local"
) -> tuple[Counter, int, int]:
    """``(checks, refused_actions, runs)`` for the local arm, from the run CSVs.

    The local arm refuses one *action* at a time rather than a whole plan, so its total
    is actions refused where the centralised total is plans blocked. Named differently in
    every caption for that reason.
    """
    checks: Counter = Counter()
    refused = 0
    runs = 0
    if not runs_dir.exists():
        return checks, refused, runs
    for path in sorted(runs_dir.rglob("*.csv")):
        with path.open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                if row.get("controller") != controller:
                    continue
                if row.get("scenario") not in CONFIRMATORY:
                    continue
                runs += 1
                try:
                    refused += int(float(row.get("local_rejections") or 0))
                except ValueError:
                    pass
                for part in (row.get("local_rejections_by_check") or "").split("|"):
                    name, _, value = part.partition("=")
                    if not name.strip() or not value:
                        continue
                    try:
                        checks[name.strip()] += int(float(value))
                    except ValueError:
                        continue
    return checks, refused, runs


def build_rows() -> list[dict[str, Any]]:
    central_checks, central_refused, central_runs = centralised_by_check()
    local_checks, local_refused, local_runs = local_by_check()
    rows: list[dict[str, Any]] = []
    for arm, checks, refused, runs, unit in (
        ("agents", central_checks, central_refused, central_runs, "plans blocked"),
        ("agents_local", local_checks, local_refused, local_runs, "actions refused"),
    ):
        for name, count in checks.most_common():
            rows.append(
                {
                    "arm": arm,
                    "check": name,
                    "violations": count,
                    "refusals_total": refused,
                    "refusal_unit": unit,
                    "runs": runs,
                }
            )
    return rows


def main() -> int:
    rows = build_rows()
    if not rows:
        print("no refusal data found")
        return 1
    DEFAULT_OUT.parent.mkdir(parents=True, exist_ok=True)
    with DEFAULT_OUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["arm", "check", "violations", "refusals_total", "refusal_unit", "runs"],
        )
        writer.writeheader()
        writer.writerows(rows)
    for arm in ("agents", "agents_local"):
        mine = [r for r in rows if r["arm"] == arm]
        if not mine:
            print(f"{arm}: no data yet")
            continue
        total = mine[0]["refusals_total"]
        unit = mine[0]["refusal_unit"]
        print(f"{arm}: {total} {unit} over {mine[0]['runs']} runs")
        print("  " + ", ".join(f"{r['check']}={r['violations']}" for r in mine))
    print(
        "\nNote: one refusal can violate several checks, so the breakdown sums to more\n"
        "than the total. The two arms do not share a check list -- the local validator\n"
        "cannot ask whether the whole mesh stays connected."
    )
    print(f"wrote {DEFAULT_OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
