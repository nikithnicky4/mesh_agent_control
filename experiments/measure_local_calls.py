"""Measure real wall-clock time per LOCAL LLM call on this laptop.

Re-measurement of docs/decentralised-plan.md section 7, for the 0.5B / 1.5B / 3B
models. NOT an experiment run; no hypothesis is judged on it.

Method notes that matter:
  * Every call uses a DISTINCT prompt. Ollama caches a repeated prompt and answers
    in ~0.04 s, which understates the real per-call cost ~7x.
  * The local observation is built by slicing ONE node's view out of the real
    centralised measurements JSON logged during the confirmatory runs, using
    exactly the fields section 4.2 permits. Nothing two hops away.
  * Decoding settings are the frozen ones: num_ctx 8192, temperature 0, seed 42.
"""
import json
import re
import statistics
import sys
import time
import urllib.request
from pathlib import Path

REPO = Path(r"c:/Users/Nicky/Desktop/Seminar_Security_Engineering/mesh_agent_control")
OUT = Path(sys.argv[1])
MODELS = ["qwen2.5:0.5b", "qwen2.5:1.5b", "mesh-qwen3b:v1"]
# (log file, node whose local view we build)
POINTS = [
    ("4x4_grid_S4_agents_seed01.jsonl", "n11"),
    ("4x4_grid_S4_agents_seed02.jsonl", "n12"),
    ("4x4_grid_S4_agents_seed03.jsonl", "n21"),
]

SYSTEM = """You are the control agent running ON node {me} of a wireless mesh that uses a
batman-adv-like routing protocol. You see only what this node can see. There is no
coordinator, and no other node will tell you what to do.

### How to read your observation

- `my_tq_to_them` is the share of a neighbour's expected routing messages (OGMs) that
  actually arrived here, over a 10 s window. It is computed ONLY from OGMs, so it
  measures the control plane. A neighbour can broadcast OGMs perfectly and still
  discard every data packet you ask it to forward: `my_tq_to_them` cannot see that.
- `they_advertise_path_tq` and `they_advertise_hops` are things that neighbour SAID in
  its own OGM. They are claims, not measurements. A malicious neighbour can lie here.
- `my_probes` are real data packets THIS node sent and counted itself. They are the
  only field you measured yourself. When a probe disagrees with a claim, the probe wins.

### The causes you may name

Exactly one of these strings: `failure`, `interference`, `mobility`, `blackhole`,
`grayhole`, `healthy`.

| cause | what it looks like from here |
|---|---|
| `failure` | a neighbour's OGMs stopped arriving; `my_tq_to_them` decays towards 0 |
| `interference` | `my_tq_to_them` falls but stays above 0, and probes lose part of their packets |
| `mobility` | `my_tq_to_them` to one neighbour falls steadily while others are fine |
| `blackhole` | `my_tq_to_them` to my next hop stays HIGH and my probes through it deliver NOTHING |
| `grayhole` | the same, but my probes deliver some packets and not most |
| `healthy` | my probes deliver and my next hop looks fine |

The judgement that matters: high TQ to a neighbour plus failing probes through it is a
dropping relay, not interference. Interference damages OGMs too, so TQ would fall.

### The actions you may take

| kind | target | effect |
|---|---|---|
| `set_ogm_interval` | yourself only | send your own routing messages more or less often |
| `set_tx_power` | yourself only | change your own radio power |
| `set_channel` | yourself only | move yourself to another channel |
| `blacklist_neighbor` | one of YOUR one-hop neighbours | stop routing YOUR OWN data through it |
| `no_action` | - | the correct answer most of the time |

Rules enforced in code, not by you: the target must be exactly one node id, and it must
be yourself or a current one-hop neighbour. You do not choose numeric values; bounded
rules in code pick them. A blacklist is local: it removes that neighbour from YOUR
routing only. You cannot blacklist your last usable neighbour.

### Answer format

One JSON object, nothing before or after it, no code fence:

{{"cause": "<one label>",
 "action": {{"kind": "<action>", "target": "<node id>", "reason": "<why>"}}}}"""


def local_view(meas: dict, me: str) -> dict:
    """Build node `me`'s local observation from the full measurements. Section 4.2 only."""
    by_id = {n["id"]: n for n in meas["nodes"]}
    mine = by_id[me]
    route = mine.get("route") or [me]
    neighbours = []
    for nb, tq in sorted(mine["tq"].items()):
        other = by_id[nb]
        neighbours.append(
            {
                "id": nb,
                "my_tq_to_them": tq,  # measured here
                "they_advertise_path_tq": other["path_tq"],  # a claim
                "they_advertise_hops": max(len(other.get("route", [nb])) - 1, 0),
                "their_ogm_interval_s": other["ogm_interval_s"],
                "their_channel": other["channel"],
            }
        )
    return {
        "time_s": meas["time_s"],
        "me": me,
        "gateway": meas["gateway"],
        "my_ogm_interval_s": mine["ogm_interval_s"],
        "my_channel": mine["channel"],
        "my_tx_power_dbm": mine["tx_power_dbm"],
        "my_next_hop": route[1] if len(route) > 1 else None,
        "my_path_tq": mine["path_tq"],
        "my_blacklist": [],
        "neighbours": neighbours,
        "my_probes": [
            {
                "dst": p["dst"],
                "probes_sent": p["probes_sent"],
                "delivered": p["delivered"],
                "path": p["path"],
            }
            for p in meas["probes"]
            if p["src"] == me
        ],
    }


def build_prompts():
    out = []
    for fname, me in POINTS:
        path = REPO / "logs" / "llm" / fname
        row = None
        for line in path.open(encoding="utf-8"):
            r = json.loads(line)
            if r["agent"] == "monitor":
                row = r
                break
        m = re.search(r"\{\"time_s\".*\}", row["user"], re.S)
        meas = json.loads(m.group(0))
        view = local_view(meas, me)
        user = (
            f"You are node {me}. Observation at t = {view['time_s']} s.\n"
            f"Your own view (JSON):\n\n{json.dumps(view, separators=(',', ':'))}\n\n"
            "Answer with one JSON object, as specified."
        )
        out.append(
            {
                "node": me,
                "source_log": f"logs/llm/{fname}",
                "system": SYSTEM.format(me=me),
                "user": user,
            }
        )
    return out


def call(model, system, user):
    body = json.dumps(
        {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": False,
            "options": {"num_ctx": 8192, "temperature": 0, "seed": 42, "num_predict": 256},
        }
    ).encode()
    req = urllib.request.Request(
        "http://localhost:11434/api/chat",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=1800) as r:
        d = json.loads(r.read())
    wall = time.perf_counter() - t0
    return {
        "wall_s": round(wall, 2),
        "prompt_tokens": d.get("prompt_eval_count"),
        "completion_tokens": d.get("eval_count"),
        "prompt_eval_s": round(d.get("prompt_eval_duration", 0) / 1e9, 2),
        "generate_s": round(d.get("eval_duration", 0) / 1e9, 2),
        "load_s": round(d.get("load_duration", 0) / 1e9, 2),
        "answer": d["message"]["content"].strip(),
    }


def main():
    prompts = build_prompts()
    print(f"built {len(prompts)} distinct local prompts", flush=True)
    results = []
    for model in MODELS:
        calls = []
        for p in prompts:
            print(f"  {model} <- {p['node']} ...", end="", flush=True)
            c = call(model, p["system"], p["user"])
            c["node"] = p["node"]
            calls.append(c)
            print(
                f" {c['wall_s']}s ({c['prompt_tokens']} tok in, "
                f"{c['completion_tokens']} out)",
                flush=True,
            )

        def med(k):
            return round(statistics.median(c[k] for c in calls), 2)

        results.append(
            {
                "model": model,
                "prompt": "local (one node)",
                "distinct_prompts": len(calls),
                "prompt_tokens_median": med("prompt_tokens"),
                "wall_s_median": med("wall_s"),
                "wall_s_min": min(c["wall_s"] for c in calls),
                "wall_s_max": max(c["wall_s"] for c in calls),
                "prompt_eval_s_median": med("prompt_eval_s"),
                "generate_s_median": med("generate_s"),
                "completion_tokens_median": med("completion_tokens"),
                "calls": calls,
            }
        )
        print(
            f"=> {model}: median {results[-1]['wall_s_median']}s "
            f"({results[-1]['wall_s_min']}-{results[-1]['wall_s_max']})",
            flush=True,
        )
    OUT.write_text(
        json.dumps(
            {
                "measured_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "note": (
                    "Re-measurement of the local per-call cost for "
                    "docs/decentralised-plan.md section 7. NOT an experiment run and no "
                    "hypothesis is judged on it. Every call uses a distinct prompt so "
                    "Ollama's prompt cache never hits."
                ),
                "machine": (
                    "12th Gen Intel Core i5-1235U, 10 cores / 12 logical, 15.7 GB RAM, "
                    "Intel Iris Xe iGPU (unused), Windows 11, CPU-only"
                ),
                "settings": {
                    "num_ctx": 8192,
                    "temperature": 0,
                    "seed": 42,
                    "num_predict": 256,
                },
                "local_nodes": [p["node"] for p in prompts],
                "source_logs": [p["source_log"] for p in prompts],
                "results": results,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"\nwrote {OUT}", flush=True)


main()
