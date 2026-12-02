"""The offline baseline table: every model scored on the same frozen 300 rows.

    python -m experiments.offline_table

Reads whatever `experiments.offline_eval` has produced so far and writes a CSV and a
markdown table into `results/analysis/`. Models that have not been scored yet simply do
not appear; a partially scored model appears with its real `n`, never padded.

**This table is DESCRIPTIVE and EXPLORATORY.** Amendment A11 never mentions an offline test
set -- H5, H6 and H7 are all judged on simulation runs -- and A11.4 refers to the dataset
only as "a deliverable on its own, with a baseline table and a datasheet". This is that
table. No verdict word belongs in it, and no Holm correction is applied.

**Wilson 95 % intervals on every proportion**, because with n = 300 a difference of a few
points is not a difference. The table prints the interval beside every number so it cannot
be read as more precise than it is.

**Four columns, not one.** A model can be perfectly well-formed and completely wrong -- the
3B was, on 198 of 198 pilot calls -- so validity is reported beside accuracy rather than
folded into it.
"""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
EVAL = ROOT / "results" / "raw" / "offline" / "offline_eval.csv"
SUBSET = ROOT / "results" / "dataset" / "offline_subset_v1.json"
OUT_DIR = ROOT / "results" / "analysis"

#: Printed in this order when present, so the table reads as a ladder then its controls.
MODEL_ORDER = [
    "qwen2.5:3b",
    "qwen2.5:1.5b",
    "qwen2.5:0.5b",
    "mesh-qwen3b:v1",
    "mesh-qwen15b:v1",
    "mesh-qwen05b:v1",
    "mesh-qwen05b-base:v1",
    "mesh-qwen05b-200:v1",
    "mesh-qwen05b-1000:v1",
    "mesh-qwen05b-tuned:v1",
]

LABELS = {
    "qwen2.5:3b": "3B stock Ollama build",
    "qwen2.5:1.5b": "1.5B stock Ollama build",
    "qwen2.5:0.5b": "0.5B stock Ollama build",
    "mesh-qwen3b:v1": "3B untuned",
    "mesh-qwen15b:v1": "1.5B untuned",
    "mesh-qwen05b:v1": "0.5B untuned (Ollama build)",
    "mesh-qwen05b-base:v1": "0.5B untuned (our pipeline) - quantiser control",
    "mesh-qwen05b-200:v1": "0.5B tuned, 200 examples - exploratory",
    "mesh-qwen05b-1000:v1": "0.5B tuned, 1 000 examples - exploratory",
    "mesh-qwen05b-tuned:v1": "0.5B tuned, all examples",
}

SCORES = [
    ("schema_valid", "schema-valid"),
    ("cause_correct", "cause correct"),
    ("kind_correct", "action kind correct"),
    ("exact_correct", "exact (cause+kind+target)"),
]


def wilson(successes: int, total: int, z: float = 1.959963985) -> tuple[float, float]:
    if total == 0:
        return (0.0, 0.0)
    phat = successes / total
    denom = 1 + z * z / total
    centre = (phat + z * z / (2 * total)) / denom
    half = z * ((phat * (1 - phat) / total + z * z / (4 * total * total)) ** 0.5) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def load() -> dict[str, list[dict[str, str]]]:
    if not EVAL.exists():
        return {}
    by_model: dict[str, list[dict[str, str]]] = defaultdict(list)
    with EVAL.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            by_model[row.get("model", "")].append(row)
    return by_model


def main() -> int:
    by_model = load()
    if not by_model:
        print(f"no offline results yet ({EVAL} is absent)")
        return 1

    frozen = json.loads(SUBSET.read_text(encoding="utf-8")) if SUBSET.exists() else {}
    expected = int(frozen.get("selected_count", 0))

    models = [m for m in MODEL_ORDER if m in by_model]
    models += sorted(m for m in by_model if m not in MODEL_ORDER)

    rows: list[dict[str, Any]] = []
    for model in models:
        records = by_model[model]
        entry: dict[str, Any] = {
            "model": model,
            "label": LABELS.get(model, model),
            "n": len(records),
            "complete": int(expected and len(records) >= expected),
        }
        for key, _ in SCORES:
            hits = sum(1 for r in records if r.get(key) == "1")
            low, high = wilson(hits, len(records))
            entry[key] = round(hits / len(records), 4) if records else ""
            entry[f"{key}_n"] = hits
            entry[f"{key}_lo"] = round(low, 4)
            entry[f"{key}_hi"] = round(high, 4)
        errors = sum(1 for r in records if (r.get("error") or ""))
        entry["call_errors"] = errors

        # The H6 lesson, applied here before anyone can repeat the mistake. A model that
        # answers with ONE constant cause scores that label's base rate on any fixed set
        # of rows, and the score then measures the row mix, not the diagnosis. So the
        # cause distribution is computed beside the accuracy rather than left to prose.
        causes = Counter((r.get("cause_said") or "(none)") for r in records)
        kinds = Counter((r.get("kind_said") or "(none)") for r in records)
        top_cause, top_count = causes.most_common(1)[0]
        entry["distinct_causes"] = len(causes)
        entry["modal_cause"] = top_cause
        entry["modal_cause_share"] = round(top_count / len(records), 4) if records else ""
        entry["cause_distribution"] = "; ".join(f"{k}={v}" for k, v in causes.most_common())
        entry["kind_distribution"] = "; ".join(f"{k}={v}" for k, v in kinds.most_common())
        rows.append(entry)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with (OUT_DIR / "offline_baseline.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    lines = [
        "# Offline baseline — every model on the same frozen rows",
        "",
        f"The frozen subset is **{expected} rows** of the {frozen.get('test_rows_total', '?')}-row "
        f"test set, stratified by cause × scenario, drawn with seed "
        f"{frozen.get('rule', {}).get('seed', '?')} and committed **before any model was "
        f"evaluated** (`results/dataset/offline_subset_v1.json`, id-list SHA-256 "
        f"`{str(frozen.get('row_ids_sha256', ''))[:16]}…`).",
        "",
        "**Descriptive and exploratory.** Amendment A11 never mentions an offline test set: "
        "H5, H6 and H7 are all judged on simulation runs. A11.4 refers to the dataset only "
        "as \"a deliverable on its own, with a baseline table and a datasheet\" — this is "
        "that table. No verdict word, no Holm correction.",
        "",
        "Every figure is a proportion with its **Wilson 95 % interval**. With n = "
        f"{expected} the interval is about ±5.6 points at worst, so differences smaller "
        "than that are not differences here.",
        "",
        "**Validity is reported beside accuracy, never folded into it:** a model can be "
        "perfectly well-formed and completely wrong, which is exactly what the 3B was on "
        "198 of 198 pilot calls.",
        "",
    ]
    header = "| model | n | " + " | ".join(label for _, label in SCORES) + " |"
    lines.append(header)
    lines.append("|" + "---|" * (len(SCORES) + 2))
    for entry in rows:
        cells = [f"{entry['label']}", f"{entry['n']}"]
        for key, _ in SCORES:
            cells.append(
                f"**{entry[key]:.2f}** [{entry[f'{key}_lo']:.2f}, {entry[f'{key}_hi']:.2f}]"
            )
        lines.append("| " + " | ".join(cells) + " |")
    lines.append("")

    # The cause distribution, and the oracle's own mix to read it against. Without these
    # two blocks "cause correct 0.30" looks like a diagnosis score; with them it is
    # visibly the prevalence of whichever single label the model always emits.
    truth_causes: Counter[str] = Counter()
    truth_kinds: Counter[str] = Counter()
    for records in by_model.values():
        for record in records:
            truth_causes[record.get("cause_truth") or "(none)"] += 1
            truth_kinds[record.get("kind_truth") or "(none)"] += 1
        break  # every model is scored on the same rows, so one model's truth is the truth

    total_truth = sum(truth_causes.values()) or 1
    lines += [
        "## What the models actually say",
        "",
        "**Read this before reading the accuracy columns.** A model that answers with one "
        "constant cause scores exactly that label's prevalence in the frozen rows, and the "
        "number then measures the row mix rather than the diagnosis. That is not a "
        "hypothetical here:",
        "",
        "| model | distinct causes | modal cause | share | full distribution |",
        "|---|---|---|---|---|",
    ]
    for entry in rows:
        lines.append(
            "| {} | **{}** | `{}` | {:.0%} | {} |".format(
                entry["label"],
                entry["distinct_causes"],
                entry["modal_cause"],
                entry["modal_cause_share"],
                entry["cause_distribution"],
            )
        )
    lines += [
        "",
        "The oracle's own mix over the same rows, which is what a constant answer is "
        "scored against:",
        "",
        "| cause | n | share |",
        "|---|---|---|",
    ]
    for cause, count in truth_causes.most_common():
        lines.append(f"| `{cause}` | {count} | {count / total_truth:.1%} |")
    lines += [
        "",
        "Action kinds the oracle asks for: "
        + ", ".join(
            f"`{kind}` {count} ({count / total_truth:.1%})"
            for kind, count in truth_kinds.most_common()
        )
        + ".",
        "",
        "**No metric was redefined to say this** — the accuracy columns stand exactly as "
        "scored. This only says what produced them. That small models collapse onto a "
        "single label is itself a result, and it is the opposite of what a bare accuracy "
        "column suggests.",
        "",
    ]

    incomplete = [e for e in rows if expected and not e["complete"]]
    if incomplete:
        lines.append(
            "**Partially scored, shown with the real n rather than padded:** "
            + ", ".join(f"{e['label']} ({e['n']}/{expected})" for e in incomplete)
            + "."
        )
        lines.append("")
    broken = [e for e in rows if e["call_errors"]]
    if broken:
        lines.append(
            "**Calls that returned an error** (counted as not valid and not correct, never "
            "dropped): " + ", ".join(f"{e['label']} {e['call_errors']}" for e in broken) + "."
        )
        lines.append("")

    (OUT_DIR / "offline_baseline.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"{len(rows)} model(s) scored on the frozen subset")
    for entry in rows:
        marks = "  ".join(f"{label} {entry[key]:.3f}" for key, label in SCORES)
        flag = "" if entry["complete"] else f"  (partial {entry['n']}/{expected})"
        print(f"  {entry['label']:46} n={entry['n']:4}  {marks}{flag}")
    print(f"wrote {OUT_DIR / 'offline_baseline.csv'} and .md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
