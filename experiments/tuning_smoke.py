"""Did the LoRA tuning reach the model's output? A 30-second check, before H7's hours.

WHY THIS EXISTS. The intended check was to read the training loss in the Kaggle notebook
output. That output was not downloaded -- only the four .gguf files were -- and the
notebook is behind the training account's login, so it is not something this machine can
reach. This is the
strongest substitute available locally, and it is run BEFORE the H7 arms so that a tune
that did nothing is known in 30 seconds rather than after 60 simulation runs.

WHAT IT CAN AND CANNOT TELL YOU. Three different failure modes, and they need different
evidence:

  1. "No adapter was applied / the adapter is all zeros."  Ruled out by the FILE DIGESTS.
     Q4_K_M quantisation is deterministic, so merging a zero adapter into the base and
     re-quantising would reproduce the base file byte for byte. Four distinct digests
     therefore prove the merged weights differ.
  2. "The weights changed but the behaviour did not."  That is what this script tests: the
     same fixed prompt to every model, and a pairwise comparison of the answers. An answer
     byte-identical to the base's is the signature of a tune that changed nothing the
     model actually says.
  3. "Loss fell, but on the wrong tokens."  NEITHER check catches this, and it is worth
     being explicit about rather than implying the pre-flight is complete. A masking bug
     that supervised the prompt instead of the completion would drive loss towards zero,
     change the weights, and change the answers -- and would look healthy here. H7's own
     schema-valid rate and the offline evaluation are what expose it.

This is a DIAGNOSTIC, not a measurement. It defines no metric, touches no prompt that any
hypothesis is scored on, and gates nothing: it prints what it found and exits 0 either
way. A preregistered run is never aborted on the strength of a side-channel check.

    python -m experiments.tuning_smoke
    python -m experiments.tuning_smoke --gguf-dir ~/Desktop --out results/raw/tuning_smoke.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from experiments.verify_models import SYSTEM, USER, call

REPO = Path(__file__).resolve().parent.parent

#: Each tuned model, the file it was built from, and the arm it is compared against.
#: `mesh-qwen05b:v1` is the untuned 0.5B that H6 ran -- the reference for "did anything
#: change" -- and `mesh-qwen05b-base:v1` is the pipeline-base control, the same base
#: weights carried through the same merge-and-quantise pipeline with no adapter.
ARMS = [
    ("mesh-qwen05b:v1", None, "untuned 0.5B, H6's arm"),
    ("mesh-qwen05b-base:v1", "mesh-qwen05b-base-q4km.gguf", "pipeline-base control"),
    ("mesh-qwen05b-200:v1", "mesh-qwen05b-200-q4km.gguf", "tuned, 200 examples"),
    ("mesh-qwen05b-1000:v1", "mesh-qwen05b-1000-q4km.gguf", "tuned, 1000 examples"),
    ("mesh-qwen05b-tuned:v1", "mesh-qwen05b-all-q4km.gguf", "tuned, all examples"),
]


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gguf-dir", default=str(Path.home() / "Desktop"))
    parser.add_argument("--out", default=str(REPO / "results" / "raw" / "tuning_smoke.json"))
    args = parser.parse_args(argv)

    gguf_dir = Path(args.gguf_dir).expanduser()
    records: list[dict[str, object]] = []

    print("file digests (sha256 of the .gguf, truncated)")
    for model, filename, label in ARMS:
        row: dict[str, object] = {"model": model, "label": label, "file": filename}
        if filename:
            path = gguf_dir / filename
            if path.is_file():
                row["sha256"] = digest(path)
                row["bytes"] = path.stat().st_size
                print(f"  {filename:34} {row['sha256'][:16]}  {row['bytes']:,} B")
            else:
                row["sha256"] = None
                print(f"  {filename:34} ABSENT")
        records.append(row)

    distinct = {r["sha256"] for r in records if r.get("sha256")}
    present = [r for r in records if r.get("sha256")]
    if len(present) > 1:
        verdict = "distinct" if len(distinct) == len(present) else "COLLISION"
        print(f"\n  {len(distinct)} distinct digests over {len(present)} files -> {verdict}")
        if verdict == "COLLISION":
            print("  Two files are byte-identical. Quantisation is deterministic, so that")
            print("  means an adapter was empty or the same file was exported twice.")

    print(f"\nfixed prompt, identical for every arm (from experiments/verify_models.py)")
    print(f"  system: {SYSTEM}")
    print(f"  user:   {USER}")
    print()

    for row in records:
        try:
            answer = call(row["model"])
        except Exception as error:  # a model that is not built yet is not a failure here
            row["answer"] = None
            row["error"] = f"{type(error).__name__}: {error}"
            print(f"  {row['model']:24} NOT AVAILABLE ({type(error).__name__})")
            continue
        row["answer"] = answer["answer"]
        row["completion_tokens"] = answer["completion_tokens"]
        print(f"  {row['model']:24} {answer['answer']!r}")

    answered = [r for r in records if r.get("answer")]
    base = next((r for r in answered if r["model"] == "mesh-qwen05b-base:v1"), None)
    tuned = next((r for r in answered if r["model"] == "mesh-qwen05b-tuned:v1"), None)

    print()
    if base and tuned:
        if base["answer"] == tuned["answer"]:
            print("  FLAG: the tuned model and the pipeline-base control give a BYTE-IDENTICAL")
            print("  answer to this prompt. One prompt is one sample, so this is not proof that")
            print("  the tune is a no-op -- but it is the signature of one, and it means H7's")
            print("  schema-valid rate should be read with that possibility in mind.")
        else:
            print("  The tuned model and the pipeline-base control answer DIFFERENTLY, so the")
            print("  tuning reached the output. Whether it helped is what H7 measures.")
    else:
        print("  Cannot compare: the tuned model or the base control is not built yet.")

    print("\n  Not covered by any check here: a loss that fell on the wrong tokens. Only")
    print("  H7's schema-valid rate and the offline evaluation can speak to that.")

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(records, indent=2) + "\n", encoding="utf-8")
    print(f"\nwrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
