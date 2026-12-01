"""Fixed-prompt determinism check for the four Ollama models.

Run once before moving the model store and once after. The two JSON files must be
identical in every field except timing, which is what `compare` checks.

    python -I verify_models.py capture <out.json>
    python -I verify_models.py compare <before.json> <after.json>
"""
import json
import sys
import urllib.request

MODELS = ["qwen2.5:0.5b", "qwen2.5:1.5b", "qwen2.5:3b", "mesh-qwen3b:v1"]

# Short, fixed, and deterministic. Kept small so the check costs seconds, not minutes.
SYSTEM = "You answer with one short sentence and nothing else."
USER = (
    "A mesh node's next hop advertises a TQ of 1.0 but delivers 0 of 5 probes. "
    "Name the single most likely cause in one word."
)


def call(model):
    body = json.dumps(
        {
            "model": model,
            "messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": USER},
            ],
            "stream": False,
            "options": {"num_ctx": 8192, "temperature": 0, "seed": 42, "num_predict": 64},
        }
    ).encode()
    req = urllib.request.Request(
        "http://localhost:11434/api/chat",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=900) as r:
        d = json.loads(r.read())
    return {
        "model": model,
        "answer": d["message"]["content"],
        "prompt_tokens": d.get("prompt_eval_count"),
        "completion_tokens": d.get("eval_count"),
        "done_reason": d.get("done_reason"),
    }


def capture(out):
    rows = []
    for m in MODELS:
        print(f"  {m} ...", end="", flush=True)
        r = call(m)
        rows.append(r)
        print(f" ok ({r['completion_tokens']} tok): {r['answer'][:70]!r}", flush=True)
    payload = {"system": SYSTEM, "user": USER, "results": rows}
    with open(out, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)
    print(f"wrote {out}")


def compare(a_path, b_path):
    a = json.load(open(a_path, encoding="utf-8"))
    b = json.load(open(b_path, encoding="utf-8"))
    ok = True
    if (a["system"], a["user"]) != (b["system"], b["user"]):
        print("FAIL: the prompt itself differs between the two captures")
        return 1
    by_b = {r["model"]: r for r in b["results"]}
    for ra in a["results"]:
        rb = by_b.get(ra["model"])
        if rb is None:
            print(f"FAIL {ra['model']}: missing after the move")
            ok = False
            continue
        same = (
            ra["answer"] == rb["answer"]
            and ra["prompt_tokens"] == rb["prompt_tokens"]
            and ra["completion_tokens"] == rb["completion_tokens"]
        )
        print(f"{'SAME' if same else 'DIFF'} {ra['model']}")
        if not same:
            ok = False
            print(f"   before: {ra['answer']!r} ({ra['prompt_tokens']}/{ra['completion_tokens']})")
            print(f"   after : {rb['answer']!r} ({rb['prompt_tokens']}/{rb['completion_tokens']})")
    print("\nALL FOUR IDENTICAL" if ok else "\nMISMATCH -- do not proceed")
    return 0 if ok else 1


# Guarded so that another module can import SYSTEM, USER and call() without this CLI
# running on sys.argv. Unguarded, `from experiments.verify_models import call` executed
# compare() against whatever arguments the importing program happened to be given.
# Behaviour when this file is RUN is unchanged, including `python -I verify_models.py`
# as the GPU guide spells it: __name__ is "__main__" either way.
if __name__ == "__main__":
    if sys.argv[1] == "capture":
        capture(sys.argv[2])
    else:
        sys.exit(compare(sys.argv[2], sys.argv[3]))
