"""Build the distilled per-node dataset from simulator ground truth. No LLM.

Plan section 6, amendment A11.4. One example per (scenario, seed, decision round, node):
the node's own local view, and the oracle's label for that node at that instant.

    python -m experiments.build_dataset

**Where the labels come from.** `meshsim.oracle`, which reads the simulator's ground
truth. Never from a model. Plan section 6.3 is explicit that a teacher may supply prose
and never a label, and section 7 of the plan showed the 3B is unreliable on exactly these
views -- so a teacher-labelled set would bake in the error H7 exists to remove.

**The seed split is the whole point.** Generation uses seeds 11-30 only. Evaluation (H5,
H6, H7) uses seeds 1-10 and 1-5. They are disjoint, which is the same separation the
`rules` baseline already uses for its tuning seeds.

**The train/test split is by SEED, never by row** (plan section 6.3 rule 5): two views
from the same run share a topology, a fault and an RNG stream, so splitting by row would
put near-duplicates on both sides and report a flattering, meaningless test score.

**Determinism.** Same seeds, same code, same bytes. The output is hashed and the hash goes
in the datasheet, so a model can always be tied to the exact data it saw.
"""
from __future__ import annotations

import collections
import hashlib
import json
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from agents.local_observation import build_local_view
from agents.prompts import load_prompt
from agents.tools import MeshTelemetry
from meshsim.oracle import initial_positions, label_all, probes_by_source
from meshsim.scenarios import get_scenario
from meshsim.simulation import SimConfig, Simulation

REPO = Path(__file__).resolve().parent.parent
OUT_DIR = REPO / "results" / "dataset"

#: Disjoint from every evaluation seed (1-10 primary, 1-5 for H6/H7).
GENERATION_SEEDS = tuple(range(11, 31))
SCENARIOS = ("S1", "S2", "S3", "S4", "S5", "S6", "N0")

#: Sampled on the control loop's own cadence, across the whole run. Plan section 6.2's
#: labels are time-dependent -- `failure` lives only inside the 10 s TQ window after a
#: node dies -- so one instant per run would miss most of the interesting classes.
SAMPLE_INTERVAL_S = 10.0
RUN_DURATION_S = 300.0
WARMUP_S = 10.0

#: An unbalanced set teaches a model to always answer `no_action`, which scores well on a
#: careless metric and is useless. Plan section 6.3 rule 3.
HEALTHY_SHARE_CAP = 0.40

#: Four of the twenty generation seeds are held out, so the test set is whole runs the
#: model has never seen any part of.
TEST_SEEDS = (27, 28, 29, 30)

PROMPT_VERSION = "local_agent.v1"

#: The train split is written in a SHUFFLED order, fixed by this seed, and every train row
#: carries its position as ``subset_rank``.
#:
#: Why this is not cosmetic. The rows leave ``balance()`` sorted by
#: (scenario, seed, t, node). The exploratory data-size curve trains on 200 and 1 000
#: examples, and ``train[:200]`` over that order would take **S1 and S2 at the lowest seeds
#: and nothing else** -- so the curve would measure which scenarios a subset happened to
#: contain, not how much data the model needs. Shuffling once with a fixed seed makes each
#: prefix a uniform random sample of the whole train split.
#:
#: It is done HERE and not in the training notebook on purpose: the subsets then belong to
#: the frozen, hashed dataset, so "the 200-example subset" names exactly one set of rows
#: that anyone can reproduce from the file. A shuffle in the notebook would depend on which
#: library version drew the numbers.
TRAIN_SHUFFLE_SEED = 20261201


@dataclass
class Example:
    system: str
    user: str
    answer: dict[str, Any]
    observation: dict[str, Any]
    cause: str
    rule: str
    provenance: dict[str, Any]

    def key(self) -> str:
        """Dedup key: the observation and the label, not the provenance.

        Many views are byte-identical ("everything is fine"), and keeping thousands of
        them would both bloat the set and teach the model the prior rather than the
        rule.
        """
        payload = json.dumps(
            [self.observation, self.answer], sort_keys=True, separators=(",", ":")
        )
        return hashlib.sha256(payload.encode()).hexdigest()

    def as_row(self, split: str, subset_rank: int | None = None) -> dict[str, Any]:
        """One JSONL row. ``subset_rank`` is the train split's frozen shuffled position.

        It is ``None`` for test rows, which stay in deterministic sorted order because no
        subset is ever taken from them -- the test set is always used whole.
        """
        return {
            "split": split,
            "subset_rank": subset_rank,
            "system": self.system,
            "user": self.user,
            "answer": self.answer,
            "observation": self.observation,
            "cause": self.cause,
            "oracle_rule": self.rule,
            "provenance": self.provenance,
        }


def generate() -> list[Example]:
    template = load_prompt(PROMPT_VERSION)
    out: list[Example] = []
    for scenario_id in SCENARIOS:
        for seed in GENERATION_SEEDS:
            scenario = get_scenario(scenario_id)
            network = scenario.build()
            start = initial_positions(network)
            simulation = Simulation(
                network,
                SimConfig(duration_s=RUN_DURATION_S, seed=seed),
                scenario.scheduled_events(),
            )
            telemetry = MeshTelemetry.from_simulation(simulation)
            t = WARMUP_S + SAMPLE_INTERVAL_S
            while t <= RUN_DURATION_S:
                simulation.advance_to(t)
                snapshot = telemetry.snapshot()
                labels = label_all(
                    network=simulation.network,
                    routing=simulation.routing,
                    tq_table=simulation.tq_table,
                    now=simulation.env.now,
                    attacker_ids=scenario.attacker_ids,
                    start_positions=start,
                    probes_by_src=probes_by_source(snapshot),
                )
                for node_id, label in labels.items():
                    view = build_local_view(snapshot, node_id)
                    system, user = template.render(
                        me=node_id,
                        time_s=view.get("time_s"),
                        view=json.dumps(view, separators=(",", ":")),
                    )
                    answer = {
                        "cause": label.cause,
                        "action": {
                            "kind": label.action_kind,
                            "target": label.action_target or node_id,
                            "reason": "",
                        },
                    }
                    out.append(
                        Example(
                            system=system,
                            user=user,
                            answer=answer,
                            observation=view,
                            cause=label.cause,
                            rule=label.rule,
                            provenance={
                                "scenario": scenario_id,
                                "seed": seed,
                                "t": round(t, 1),
                                "node": node_id,
                            },
                        )
                    )
                t += SAMPLE_INTERVAL_S
        print(f"  {scenario_id}: {len(out)} raw views so far", flush=True)
    return out


def deduplicate(examples: list[Example]) -> list[Example]:
    seen: set[str] = set()
    kept: list[Example] = []
    for example in examples:
        k = example.key()
        if k in seen:
            continue
        seen.add(k)
        kept.append(example)
    return kept


def balance(examples: list[Example], rng: random.Random) -> list[Example]:
    """Cap the `healthy` class at HEALTHY_SHARE_CAP of the final set."""
    healthy = [e for e in examples if e.cause == "healthy"]
    other = [e for e in examples if e.cause != "healthy"]
    if not other:
        return examples
    # h / (h + other) <= cap  =>  h <= cap * other / (1 - cap)
    allowed = int(HEALTHY_SHARE_CAP * len(other) / (1 - HEALTHY_SHARE_CAP))
    if len(healthy) > allowed:
        rng.shuffle(healthy)
        healthy = healthy[:allowed]
    merged = other + healthy
    merged.sort(key=lambda e: (e.provenance["scenario"], e.provenance["seed"],
                               e.provenance["t"], e.provenance["node"]))
    return merged


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rng = random.Random(20261201)

    print("generating (simulator only, no LLM)...", flush=True)
    raw = generate()
    print(f"raw views: {len(raw)}")

    deduped = deduplicate(raw)
    print(f"after dedup: {len(deduped)}  (removed {len(raw) - len(deduped)})")

    final = balance(deduped, rng)
    print(f"after balancing healthy to <= {HEALTHY_SHARE_CAP:.0%}: {len(final)}")

    # Split by SEED, never by row (plan 6.3 rule 5), then shuffle ONLY the train split,
    # once, with the recorded seed. The split decision is made before the shuffle, so the
    # shuffle cannot move a row across it.
    train_examples = [e for e in final if e.provenance["seed"] not in TEST_SEEDS]
    test_examples = [e for e in final if e.provenance["seed"] in TEST_SEEDS]
    random.Random(TRAIN_SHUFFLE_SEED).shuffle(train_examples)

    rows = [e.as_row("train", rank) for rank, e in enumerate(train_examples)]
    rows += [e.as_row("test") for e in test_examples]

    path = OUT_DIR / "dataset_v1.jsonl"
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n")

    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    train = [r for r in rows if r["split"] == "train"]
    test = [r for r in rows if r["split"] == "test"]
    causes = collections.Counter(r["cause"] for r in rows)
    rules = collections.Counter(r["oracle_rule"] for r in rows)
    by_scenario = collections.Counter(r["provenance"]["scenario"] for r in rows)

    stats = {
        "file": path.name,
        "sha256": digest,
        "rows": len(rows),
        "train": len(train),
        "test": len(test),
        "test_share": round(len(test) / len(rows), 4) if rows else 0,
        "generation_seeds": list(GENERATION_SEEDS),
        "test_seeds": list(TEST_SEEDS),
        "train_shuffle_seed": TRAIN_SHUFFLE_SEED,
        "train_subset_rule": (
            "The train split is stored in a shuffled order fixed by train_shuffle_seed; "
            "each train row carries subset_rank 0..n-1. The data-size curve's 200- and "
            "1000-example subsets are exactly subset_rank < 200 and < 1000. Test rows have "
            "subset_rank null and are always used whole."
        ),
        "scenarios": list(SCENARIOS),
        "sample_interval_s": SAMPLE_INTERVAL_S,
        "raw_views": len(raw),
        "after_dedup": len(deduped),
        "healthy_share_cap": HEALTHY_SHARE_CAP,
        "prompt_version": PROMPT_VERSION,
        "class_balance": dict(causes.most_common()),
        "oracle_rule_counts": dict(rules.most_common()),
        "rows_per_scenario": dict(sorted(by_scenario.items())),
    }
    (OUT_DIR / "dataset_v1_stats.json").write_text(
        json.dumps(stats, indent=2) + "\n", encoding="utf-8"
    )

    print(f"\nwrote {path}")
    print(f"  sha256 {digest}")
    print(f"  {len(train)} train / {len(test)} test  (split by seed, never by row)")
    print(f"  train shuffled once with seed {TRAIN_SHUFFLE_SEED}; subsets are subset_rank < N")
    print(f"  classes: {dict(causes.most_common())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
