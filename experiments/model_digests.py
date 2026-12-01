"""Record or verify the exact model weights Ollama is serving.

Amendment A12's verification gate has two halves. This file is the second one: the
**weight digests**. The first half (identical answers to a fixed prompt) lives in
`experiments/verify_models.py`.

Why both. Identical answers to one short prompt is good evidence that two machines are
running the same thing, but it is only one sample of the output distribution. A matching
SHA-256 of the weight blob is proof that the bytes are the same model. Neither alone is
enough: the digest cannot tell you the runtime behaves the same, and the answers cannot
tell you the weights are the same.

    python -m experiments.model_digests capture <out.json>
    python -m experiments.model_digests compare <laptop.json> <other.json>
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

#: The four models amendment A12's gate names. Kept in this exact order and NOT edited,
#: because `results/raw/model_digests_laptop.json` was recorded from this list before A12
#: was written and is the reference the gate compares against.
MODELS = ["qwen2.5:0.5b", "qwen2.5:1.5b", "qwen2.5:3b", "mesh-qwen3b:v1"]

#: The derived models that actually serve H6's 0.5B and 1.5B arms, and H7's untuned arm.
#: They exist because A11.1 fixes num_ctx 8192 and seed 42 for every arm and those can only
#: come from a Modelfile (see `Modelfile.qwen05b`). Their weights are their bases', so the
#: four above already pin the bytes; what these add is a check on the PARAMETER lines.
#:
#: Checking them is STRICTER than A12 requires, never looser, which is the only direction a
#: gate may be moved after an amendment is frozen.
DERIVED_MODELS = ["mesh-qwen05b:v1", "mesh-qwen15b:v1"]
_BLOB = re.compile(r"sha256[-:]([0-9a-f]{64})")


def _run(args: list[str]) -> str:
    """Capture a command's output as UTF-8, never the console's code page.

    `ollama show --modelfile` prints the chat template, which contains bytes that
    Windows' default cp1252 cannot decode -- without this the call raised and two of the
    four digests came back empty. The gate caught that (an empty digest never compares
    equal), but a check that fails for the wrong reason is still a broken check.
    """
    done = subprocess.run(
        args, capture_output=True, text=True, encoding="utf-8", errors="replace"
    )
    return (done.stdout or "") + (done.stderr or "")


def capture(out: Path, models: list[str] | None = None) -> int:
    listing = _run(["ollama", "list"])
    manifest_ids: dict[str, str] = {}
    for line in listing.splitlines():
        parts = line.split()
        if len(parts) >= 2 and ":" in parts[0]:
            manifest_ids[parts[0]] = parts[1]

    entries = {}
    for model in (models or MODELS):
        text = _run(["ollama", "show", model, "--modelfile"])
        blobs = _BLOB.findall(text)
        params = sorted(
            line.strip()
            for line in text.splitlines()
            if line.strip().startswith("PARAMETER")
        )
        entries[model] = {
            "manifest_id": manifest_ids.get(model, ""),
            "weight_sha256": blobs[0] if blobs else "",
            "parameters": params,
        }
        print(f"  {model:16} weights sha256:{entries[model]['weight_sha256'][:16]}... "
              f"manifest {entries[model]['manifest_id']}")

    out.write_text(json.dumps({"models": entries}, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out}")
    return 0


def compare(a_path: Path, b_path: Path) -> int:
    a = json.loads(a_path.read_text(encoding="utf-8"))["models"]
    b = json.loads(b_path.read_text(encoding="utf-8"))["models"]
    ok = True
    for model in MODELS:
        ref, other = a.get(model), b.get(model)
        if other is None:
            print(f"FAIL {model}: missing on the other machine")
            ok = False
            continue
        same_weights = ref["weight_sha256"] == other["weight_sha256"] != ""
        same_params = ref["parameters"] == other["parameters"]
        verdict = "SAME" if (same_weights and same_params) else "DIFF"
        print(f"{verdict} {model}")
        if not same_weights:
            ok = False
            print(f"   weights: laptop {ref['weight_sha256'][:16]}... "
                  f"other {other['weight_sha256'][:16]}...")
        if not same_params:
            ok = False
            print(f"   parameters: laptop {ref['parameters']} other {other['parameters']}")
    print(
        "\nALL FOUR MODELS BYTE-IDENTICAL"
        if ok
        else "\nMISMATCH -- the gate FAILS, stay on the laptop (amendment A12)"
    )
    return 0 if ok else 1


def main(argv: list[str]) -> int:
    if len(argv) >= 3 and argv[1] == "capture":
        extra = "--with-derived" in argv[3:]
        return capture(Path(argv[2]), models=MODELS + (DERIVED_MODELS if extra else []))
    if len(argv) >= 4 and argv[1] == "compare":
        return compare(Path(argv[2]), Path(argv[3]))
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
