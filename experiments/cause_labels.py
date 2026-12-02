"""What `cause` did each model actually emit? The distribution, per arm.

    python -m experiments.cause_labels
    python -m experiments.cause_labels --logs logs/llm results/raw/logs/h6-05b/llm

**Why this exists.** H6's secondary panel shows local diagnosis accuracy rising as the
model gets *smaller* -- 0.5B 0.61, 1.5B 0.02, 3B 0.00 -- and read naively that says the
0.5B diagnoses best. It does not. Each arm emits a near-constant `cause`, so its accuracy
is the rate at which that one constant happens to match the per-node oracle in the
scenario mix, and the mix is fixed (S2+S4+S6). The 0.5B answers "interference" to
everything; S2 and S6 are the scenarios where the oracle labels most nodes that way, so a
model that has learned nothing scores well, while the 3B's constant "blackhole" is right
only on the attacker node in S4.

That is a real result about small models -- they collapse to a single label -- but it is
the *opposite* of the one the bar chart suggests, so the distribution is computed here,
committed, and cited on the figure. Nothing is excluded and no metric is redefined: the
accuracy numbers stand exactly as preregistered. This only says what produced them.

The share of the most common label is the number to read. At 1.0 the arm is a constant
and its accuracy carries no information about diagnosis at all.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DEFAULT = ROOT / "results" / "analysis" / "cause_labels.csv"

#: Every directory of per-run prompt logs: the main batch, then each H6/H7 arm's own.
# Derived from experiments/arms.py rather than listed here: this tuple was written
# before H7 existed and never learned about its four arms, so `cause_labels` quietly
# described five of the seven models.
from experiments.arms import default_log_dirs  # noqa: E402

DEFAULT_LOG_DIRS = tuple(default_log_dirs())

RUN_GLOB = "4x4_grid_*_agents_local_seed*.jsonl"

#: The `cause` field as written, before any parsing. A model that emits malformed JSON
#: still names a cause, and leaving those out would flatter the arm that fails to parse.
CAUSE = re.compile(r'"cause"\s*:\s*"([^"]*)"')


def counts_by_model(log_dirs=DEFAULT_LOG_DIRS, glob: str = RUN_GLOB):
    """``{model: Counter(cause)}`` over every real-backend answer in those directories."""
    out: dict[str, Counter[str]] = {}
    for directory in log_dirs:
        for path in sorted(Path(directory).glob(glob)):
            for line in path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if record.get("backend") == "mock":
                    continue  # the mock pilot is never a reported result
                model = str(record.get("model", "")) or "(unrecorded)"
                found = CAUSE.search(str(record.get("response", "")))
                out.setdefault(model, Counter())[found.group(1) if found else "(none)"] += 1
    return out


def rows(by_model) -> list[dict[str, object]]:
    out = []
    for model in sorted(by_model):
        counter = by_model[model]
        total = sum(counter.values())
        top, top_n = counter.most_common(1)[0]
        for cause, n in counter.most_common():
            out.append(
                {
                    "model": model,
                    "cause": cause,
                    "n": n,
                    "share": round(n / total, 4) if total else 0.0,
                    "answers": total,
                    "distinct_causes": len(counter),
                    "modal_cause": top,
                    "modal_share": round(top_n / total, 4) if total else 0.0,
                }
            )
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--logs", nargs="+", default=[str(p) for p in DEFAULT_LOG_DIRS])
    parser.add_argument("--out", default=str(OUT_DEFAULT))
    args = parser.parse_args(argv)

    by_model = counts_by_model([Path(p) for p in args.logs])
    if not by_model:
        print("no prompt logs found")
        return 1
    table = rows(by_model)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(table[0]))
        writer.writeheader()
        writer.writerows(table)

    for model in sorted(by_model):
        counter = by_model[model]
        total = sum(counter.values())
        parts = ", ".join(f"{c} {n / total:.0%}" for c, n in counter.most_common())
        print(f"{model:20} {total:5} answers, {len(counter)} distinct cause(s): {parts}")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
