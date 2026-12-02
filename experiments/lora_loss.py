"""Extract the LoRA training loss out of the committed Kaggle notebook.

    python -m experiments.lora_loss
    python -m experiments.lora_loss --notebook <path> --out <csv>

**Why this is a script and not a transcription.** The loss curve is the evidence that the
fine-tuning run was sound, so it has to be derivable from a committed artefact rather than
from somebody's reading of a browser. `results/raw/lora/notebook9354c75990__2_.ipynb` is
that artefact, and this turns it into a CSV anyone can regenerate.

**Where the numbers hide, which is the reason they were nearly missed.** The HuggingFace
Trainer in a notebook renders its log history with IPython `display()`, so each table is
stored under `outputs[].data["text/html"]` -- *not* in the cell's stream text and *not*
under `text/plain`. Searching a notebook for the word "loss" in stream output therefore
returns nothing while the whole curve sits in the file. (That mistake was made and is
recorded in `docs/FLAGS.md`.)

**Which table belongs to which adapter is decided by row count, not by order**, so the
mapping cannot silently shift if the notebook is re-run or the cells are reordered. With
`logging_steps=20` and an effective batch of 16 over 3 epochs:

    adapter_200   floor(200/16)   x 3 =   36 steps ->   1 logged point
    adapter_1000  floor(1000/16)  x 3 =  186 steps ->   9 logged points
    adapter_all   floor(11748/16) x 3 = 2202 steps -> 110 logged points

Those three counts are distinct, and they are asserted: if a table's length matches none
of them, this fails loudly rather than guessing.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NOTEBOOK = ROOT / "results" / "raw" / "lora" / "notebook9354c75990__2_.ipynb"
OUT = ROOT / "results" / "raw" / "lora" / "training_loss.csv"

#: logged points -> adapter, derived from the notebook's own hyperparameters (see above).
BY_ROW_COUNT = {1: "adapter_200", 9: "adapter_1000", 110: "adapter_all"}

#: Total optimiser steps per adapter, for the record and as a cross-check on the last step.
TOTAL_STEPS = {"adapter_200": 36, "adapter_1000": 186, "adapter_all": 2202}

ROW = re.compile(r"<tr>\s*(?:<td>([0-9]+)</td>\s*<td>([0-9.]+)</td>\s*)</tr>", re.S)


def html_outputs(cell: dict) -> list[str]:
    out: list[str] = []
    for output in cell.get("outputs", []):
        value = (output.get("data") or {}).get("text/html")
        if value is None:
            continue
        out.append("".join(value) if isinstance(value, list) else str(value))
    return out


def tables(notebook: Path) -> list[list[tuple[int, float]]]:
    book = json.loads(notebook.read_text(encoding="utf-8"))
    found: list[list[tuple[int, float]]] = []
    for cell in book.get("cells", []):
        for blob in html_outputs(cell):
            rows = [(int(step), float(loss)) for step, loss in ROW.findall(blob)]
            if rows:
                found.append(rows)
    return found


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--notebook", default=str(NOTEBOOK))
    parser.add_argument("--out", default=str(OUT))
    args = parser.parse_args(argv)

    notebook = Path(args.notebook)
    if not notebook.is_file():
        print(f"notebook not found: {notebook}")
        return 1

    found = tables(notebook)
    if not found:
        print("no loss tables found -- look in outputs[].data['text/html'], not in text")
        return 1

    records: list[dict[str, object]] = []
    for rows in found:
        adapter = BY_ROW_COUNT.get(len(rows))
        if adapter is None:
            print(
                f"a table has {len(rows)} logged points, which matches no adapter "
                f"({sorted(BY_ROW_COUNT)}). Refusing to guess which run it is."
            )
            return 1
        total = TOTAL_STEPS[adapter]
        if rows[-1][0] > total:
            print(f"{adapter}: last logged step {rows[-1][0]} exceeds {total} total steps")
            return 1
        for step, loss in rows:
            records.append(
                {
                    "adapter": adapter,
                    "step": step,
                    "total_steps": total,
                    "training_loss": loss,
                }
            )

    records.sort(key=lambda r: (str(r["adapter"]), int(r["step"])))  # type: ignore[arg-type]
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["adapter", "step", "total_steps", "training_loss"])
        writer.writeheader()
        writer.writerows(records)

    print(f"{len(found)} loss tables, {len(records)} logged points -> {out}\n")
    for adapter in ("adapter_200", "adapter_1000", "adapter_all"):
        rows = [r for r in records if r["adapter"] == adapter]
        if not rows:
            print(f"  {adapter:14} absent")
            continue
        losses = [float(r["training_loss"]) for r in rows]
        print(
            f"  {adapter:14} {len(rows):3} points over {rows[0]['total_steps']:>4} steps  "
            f"first {losses[0]:.4f} (step {rows[0]['step']})  "
            f"last {losses[-1]:.4f} (step {rows[-1]['step']})  min {min(losses):.4f}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
