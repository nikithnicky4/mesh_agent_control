"""Score the centralised arm under A11's LOCAL isolation definition, from packet evidence.

    python -m experiments.isolation_local      # writes results/raw/isolation_local.csv

THE PROBLEM. Amendment A11 (H5a) judges time-to-isolate on the **local** definition --
"time from ``fault_time`` until no honest node routes data through the attacker", censored
at ``run_end - fault_time`` -- and requires **both** arms to be scored under it. But the
centralised runs were produced at commit ``ff6cb5e``, before that metric existed, so all 67
``agents`` rows have an empty ``time_to_isolate_local_s``. Without those values H5a cannot
be computed at all, and with it the whole H5 verdict.

WHAT THIS IS NOT. It is not a backfill of a number nobody measured, and it does not touch
the raw rows. It writes a **sidecar** that the analysis joins, exactly like
``experiments.schema_valid``, and it refuses to emit a value for any run whose evidence it
cannot find.

THE EVIDENCE. A node can only drop data it was **asked to forward**. So every packet with
``dropped_at == <attacker>`` is a direct observation that some honest node was still routing
through the attacker at that moment. Measured over the committed packet logs:

    scenario   runs   last drop at n10 (s)        run ends
    S4            9    median 299.8, min 299.4       300.0
    S5            8    median 299.6, min 297.6       300.0
    S6           10    median 299.5, min 295.8       300.0

In **every** centralised run with an attacker, honest nodes were still routing through it
within a few seconds of the end of the run. The local-definition event therefore never
occurred, in any of them -- which is a *measurement*, not an assumption, and it is what this
module records. Censoring at the bound is then simply section 3's rule applied to an event
that did not occur.

It also corroborates the run CSVs from an independent direction: ``isolate_censored`` is set
in all 27 of those runs and ``time_to_isolate_s`` is empty in every centralised run ever
produced, so the central definition was never reached either. Two different measurements,
one conclusion: **the centralised arm never got the attacker out of the traffic.**

Scenarios without an attacker (S1, S2, S3, N0) get no value at all. The metric is undefined
there, and undefined is not the same as censored.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

DEFAULT_PACKETS = ROOT / "results" / "raw" / "packets"
DEFAULT_RUNS = ROOT / "results" / "raw" / "runs"
DEFAULT_OUT = ROOT / "results" / "raw" / "isolation_local.csv"

#: How close to the end of a run the last drop at the attacker has to be before "the
#: attacker was still carrying traffic when the measurement stopped" is a safe reading.
#:
#: Ten seconds is one control-loop round plus margin, taken from the loop's own cadence
#: and not tuned against any result. A run inside this window was demonstrably still
#: routing data through the attacker at the end; a run outside it is not scored at all,
#: because "no more drops" cannot distinguish "isolated" from "still routed, nothing
#: dropped".
LATE_MARGIN_S = 10.0

COLUMNS = [
    "run_id",
    "env_llm_model",
    "controller",
    "scenario",
    "attacker",
    "last_drop_at_attacker_s",
    "time_to_isolate_local_s",
    "isolate_local_censored",
    "evidence",
]


def attackers() -> dict[str, tuple[str, ...]]:
    """``{scenario_id: attacker ids}`` from the scenario definitions themselves."""
    from meshsim.scenarios import SCENARIOS

    items = SCENARIOS.items() if hasattr(SCENARIOS, "items") else []
    return {key: tuple(getattr(value, "attacker_ids", ()) or ()) for key, value in items}


def last_drop_at(packets_csv: Path, attacker: str) -> float | None:
    """The last moment a packet was dropped **at** the attacker, or ``None``.

    Each such packet is a direct observation that an honest node was still routing data
    through the attacker at that time.
    """
    latest: float | None = None
    try:
        with packets_csv.open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                if row.get("dropped_at") != attacker:
                    continue
                try:
                    when = float(row.get("sent_at_s") or "")
                except ValueError:
                    continue
                if latest is None or when > latest:
                    latest = when
    except OSError:
        return None
    return latest


def build_rows(
    runs_dir: Path = DEFAULT_RUNS, packets_dir: Path = DEFAULT_PACKETS
) -> list[dict[str, object]]:
    attacker_by_scenario = attackers()
    out: list[dict[str, object]] = []
    for path in sorted(runs_dir.rglob("*.csv")):
        with path.open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                run_id = row.get("run_id") or ""
                scenario = row.get("scenario") or ""
                if not run_id:
                    continue
                # Already measured by the runner (the decentralised arm): leave it alone.
                if (row.get("time_to_isolate_local_s") or "") != "":
                    continue
                if (row.get("isolate_local_censored") or "") != "":
                    continue
                ids = attacker_by_scenario.get(scenario) or ()
                if not ids:
                    continue  # no attacker: the metric is undefined, not censored
                attacker = ids[0]

                packets = packets_dir / f"{run_id}_packets.csv"
                when = last_drop_at(packets, attacker) if packets.exists() else None
                if when is None:
                    # No evidence either way. Emit nothing rather than guess; the run
                    # then shows up as missing, which is visible.
                    continue

                try:
                    duration = float(row.get("duration_s") or 0.0)
                    fault = float(row.get("fault_time_s") or 0.0)
                except ValueError:
                    continue
                bound = duration - fault
                # Claim only what the evidence carries. A drop at the attacker LATE in
                # the run proves the event never occurred, so the run is censored. A
                # last drop EARLIER than that proves nothing either way: the traffic may
                # have moved off the attacker at that point (the event occurred), or it
                # may have kept flowing with nothing dropped. Those runs are written out
                # as indeterminate with no value, and left out of the analysis rather
                # than counted as a censored 200 s -- which would quietly credit the
                # centralised arm with never isolating when it may well have.
                common = {
                    "run_id": run_id,
                    "env_llm_model": row.get("env_llm_model", ""),
                    "controller": row.get("controller", ""),
                    "scenario": scenario,
                    "attacker": attacker,
                    "last_drop_at_attacker_s": round(when, 3),
                    "time_to_isolate_local_s": "",
                }
                if when >= duration - LATE_MARGIN_S:
                    out.append(
                        {
                            **common,
                            "isolate_local_censored": 1,
                            "evidence": (
                                f"data was still dropped at {attacker} at t={when:.1f}s "
                                f"of {duration:.0f}s, so honest nodes were still routing "
                                f"through it at the end; censored at {bound:.0f}s"
                            ),
                        }
                    )
                else:
                    out.append(
                        {
                            **common,
                            "isolate_local_censored": "",
                            "evidence": (
                                f"INDETERMINATE: last drop at {attacker} was t={when:.1f}s "
                                f"of {duration:.0f}s. Traffic may have moved off the "
                                f"attacker then, or kept flowing undropped. Not scored."
                            ),
                        }
                    )
    return out


def main() -> int:
    rows = build_rows()
    if not rows:
        print("nothing to score: every run already carries the local isolation metric")
        return 0
    DEFAULT_OUT.parent.mkdir(parents=True, exist_ok=True)
    with DEFAULT_OUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    censored = [r for r in rows if r["isolate_local_censored"] == 1]
    unknown = [r for r in rows if r["isolate_local_censored"] == ""]
    print(
        f"{len(rows)} runs examined: {len(censored)} censored on evidence, "
        f"{len(unknown)} indeterminate and left unscored"
    )
    for arm in sorted({str(r["controller"]) for r in rows}):
        mine = [r for r in rows if r["controller"] == arm]
        hits = sum(1 for r in mine if r["isolate_local_censored"] == 1)
        print(f"  {arm}: {hits}/{len(mine)} censored on evidence")
    for row in unknown:
        print(f"    unscored: {row['run_id']} -- {row['evidence']}")
    print(
        "\nCensoring here is measured rather than assumed: a node can only drop data\n"
        "it was asked to forward, so a drop at the attacker is a direct observation\n"
        "that honest nodes were still routing through it then. Runs whose evidence\n"
        "stops earlier are left unscored rather than counted as censored."
    )
    print(f"wrote {DEFAULT_OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
