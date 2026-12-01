"""Score one model on the frozen offline subset, without running the simulator.

    python -m experiments.offline_eval --model mesh-qwen05b:v1
    python -m experiments.offline_eval --model mesh-qwen3b:v1 --limit 20   # a smoke check

**What this measures, and what it does not.** It asks a model the *same* prompt the local
agent is given at run time -- the dataset rows carry the verbatim `system` and `user`
strings -- and compares its answer to the per-node oracle's. That isolates the model from
the control loop: no waking, no validator, no routing. It is the **descriptive baseline
table** A11.4 refers to, it is **exploratory**, and no hypothesis is judged on it. H6 and H7
are judged on simulation runs, not on this.

**Every model is scored on the same 300 rows**, named in
`results/dataset/offline_subset_v1.json`, which was frozen and committed before any model
was evaluated. Per-model subsets would make the columns incomparable.

**Four things are scored per row**, because they fail in different places and collapsing
them would hide which:

| score | meaning |
|---|---|
| `schema_valid` | A11.1's four clauses, via the **same scorer** the simulation runs use |
| `cause_correct` | the cause matches the oracle's |
| `kind_correct` | the action kind matches the oracle's |
| `exact_correct` | cause **and** kind **and** target all match |

A model can be schema-valid and useless -- the 3B was, on 198 of 198 pilot calls -- so the
validity column is reported beside the accuracy columns rather than instead of them.

**Resumable.** Each row's result is appended as it is scored, and a rerun skips rows already
present for that model. A 300-row pass can be interrupted and continued, which matters on a
laptop that is also running experiments.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

DATASET = ROOT / "results" / "dataset" / "dataset_v1.jsonl"
SUBSET = ROOT / "results" / "dataset" / "offline_subset_v1.json"
OUT_DIR = ROOT / "results" / "raw" / "offline"

COLUMNS = [
    "model", "row_id", "cause_truth", "kind_truth", "target_truth",
    "cause_said", "kind_said", "target_said",
    "schema_valid", "invalid_reason",
    "cause_correct", "kind_correct", "exact_correct",
    "prompt_tokens", "completion_tokens", "latency_s", "error",
]


def load_subset_rows() -> list[dict[str, Any]]:
    """The frozen subset's rows, in the frozen order."""
    from experiments.offline_subset import row_id

    frozen = json.loads(SUBSET.read_text(encoding="utf-8"))
    wanted = list(frozen["row_ids"])

    stats = json.loads((DATASET.parent / "dataset_v1_stats.json").read_text(encoding="utf-8"))
    if stats["sha256"] != frozen["dataset_sha256"]:
        raise SystemExit(
            "the frozen subset was drawn from a different dataset; refusing to evaluate"
        )

    by_id = {}
    for line in DATASET.read_text(encoding="utf-8").splitlines():
        if not line:
            continue
        row = json.loads(line)
        if row["split"] != "test":
            continue
        by_id[row_id(row)] = row

    missing = [rid for rid in wanted if rid not in by_id]
    if missing:
        raise SystemExit(f"{len(missing)} frozen row id(s) are not in the dataset: {missing[:3]}")
    return [by_id[rid] for rid in wanted]


def already_done(path: Path, model: str) -> set[str]:
    if not path.exists():
        return set()
    done = set()
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if row.get("model") == model:
                done.add(row.get("row_id", ""))
    return done


def score_row(row: dict[str, Any], text: str) -> dict[str, Any]:
    """Compare one answer with the oracle's, using the project's own parser and scorer."""
    from agents.llm_client import parse_json_object

    from experiments.schema_valid import score_answer

    truth = row["answer"]
    truth_action = truth.get("action") or {}
    reason = score_answer(text)

    parsed, _ = parse_json_object(text)
    parsed = parsed if isinstance(parsed, dict) else {}
    said_action = parsed.get("action") if isinstance(parsed.get("action"), dict) else {}

    cause_said = parsed.get("cause")
    kind_said = said_action.get("kind")
    target_said = said_action.get("target")

    cause_ok = cause_said == truth.get("cause")
    kind_ok = kind_said == truth_action.get("kind")
    # `no_action` carries no meaningful target, so an exact match ignores it there.
    target_ok = kind_said in (None, "no_action") or target_said == truth_action.get("target")

    return {
        "cause_truth": truth.get("cause", ""),
        "kind_truth": truth_action.get("kind", ""),
        "target_truth": truth_action.get("target", ""),
        "cause_said": cause_said if cause_said is not None else "",
        "kind_said": kind_said if kind_said is not None else "",
        "target_said": target_said if target_said is not None else "",
        "schema_valid": int(reason is None),
        "invalid_reason": reason or "",
        "cause_correct": int(bool(cause_ok)),
        "kind_correct": int(bool(kind_ok)),
        "exact_correct": int(bool(cause_ok and kind_ok and target_ok)),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", required=True, help="the Ollama model id to score")
    parser.add_argument("--limit", type=int, default=0, help="score at most N rows")
    parser.add_argument("--out", default=str(OUT_DIR / "offline_eval.csv"))
    args = parser.parse_args(argv)

    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    # The model under test wins over .env, the same way the runner's arms do.
    os.environ["LLM_MODEL"] = args.model

    from agents.llm_client import build_llm_client

    rows = load_subset_rows()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)

    from experiments.offline_subset import row_id

    done = already_done(out, args.model)
    todo = [r for r in rows if row_id(r) not in done]
    if args.limit:
        todo = todo[: args.limit]

    print(f"{args.model}: {len(rows)} in the frozen subset, {len(done)} already scored, "
          f"{len(todo)} to do")
    if not todo:
        return 0

    client = build_llm_client()
    fresh = not out.exists()
    started = time.perf_counter()
    with out.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        if fresh:
            writer.writeheader()
        for index, row in enumerate(todo, start=1):
            response = client.complete(row["system"], row["user"])
            record = {"model": args.model, "row_id": row_id(row)}
            record.update(score_row(row, response.text or ""))
            record.update(
                prompt_tokens=response.prompt_tokens,
                completion_tokens=response.completion_tokens,
                latency_s=round(response.latency_s, 3),
                error=response.error,
            )
            writer.writerow(record)
            handle.flush()  # resumable even if the process is killed
            if index % 25 == 0 or index == len(todo):
                elapsed = time.perf_counter() - started
                print(
                    f"  [{index}/{len(todo)}] {elapsed / index:.1f}s/row, "
                    f"~{(len(todo) - index) * elapsed / index / 60:.0f} min left"
                )
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
