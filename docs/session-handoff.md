# Session handoff — Days 5 and 6, 2026-11-17 (deadline 21.11.2026)

## Finished today

D5 and D6 in four commits. The two-agent pipeline, both missing scenarios, the secondary
topologies, the statistics, the control runs and the pilot. **208 → 301 tests.**

Five preregistration amendments, all filed **before** any main run, all with measurements
behind them: **A4** retry accounting, **A5** the per-hop TQ penalty, **A6** the validator's
delta semantics, **A7** the baseline's compound-cause rule, **A8** the measured sensitivity
of S1 and S3.

## Current state

- **Works:** `pytest -q` → 301 passed in ~12 s. All four control runs pass
  (`results/raw/controls.json`). The pilot is written up in `docs/pilot-report.md`.
  The whole LLM matrix runs on the mock in 41 s.
- **Not built:** the real-model smoke test (D7), `analyze.py` and the figures (D9), S7
  prompt injection (D10 stretch), the README/Dockerfile/reproducibility check (D10).
- **Not yet run:** the main runs. They are gated on choosing a provider — see *Waiting on
  you*.

## What changed, and why it mattered

- **`src/meshsim/protocol.py`** — batman-adv's hop penalty (15/255). Without it the TQ
  product's sampling noise (~3 %/link at 0.5 s) exceeded the ~2 % a hop costs, so routing
  reshuffled on noise and a *long* OGM interval looked free. Both tuned baselines were
  re-fitted; `best_static` flipped to 0.5 s on S1/S2/N0 and the rule set's corroboration
  threshold moved twice (see below).
- **`src/agents/{monitor,planner,pipeline,common}.py` + two prompts** — the `agents` arm.
  The monitor has no action menu, so it can only be right about the cause; the planner
  picks a type and bounded rules pick every number. A rejected plan returns to the planner
  once with the validator's reason, as a third call in the same invocation (A4). Both agent
  arms share every line of this; only `validator.enforce` differs, and a test pins their
  first decision as identical.
- **`src/agents/validator.py`** — the four state properties became differences (A6). They
  had been absolutes, and in S3 a *harmless* mesh-wide channel change was rejected on all
  four at once, none of which it caused. Under the old rule `agents_no_validator` could
  never have applied anything after its first over-budget plan, so H4 would have measured a
  deadlock. The twin now replays a do-nothing counterfactual to compare against, which
  doubled validator cost.
- **`src/meshsim/scenarios.py`** — S3 and S6, plus `scenario_on` / `retarget`, which aim a
  fault at a **role** (`busiest_gateway_neighbour`) so the same fault lands in the same
  structural position on any topology. S3's node and direction were both chosen by
  measurement: a fixed compass bearing walked the node *into* the mesh on the smaller grids.
- **`src/meshsim/network.py`** — `random_topology`, drawn in 340 m rather than the grid's
  240 m so its mean degree matches 3.0; at 240 m it was 6.6, i.e. a materially easier mesh.
- **`src/controllers/rules.py`** — rule **R4** names `interference+grayhole` (A7), and the
  re-tuned thresholds: `probe_bad` 0.4 → **0.2**, `min_failing_paths` 1 → **3**.
- **`experiments/{stats,controls}.py`** — Mann-Whitney U (exact when small and untied),
  A12, Holm, the §2 verdict; and the four control runs, reported pass or fail.
- **`experiments/run.py`** — `--topology`; run ids carry the topology name; each batch's
  artefacts are named after the batch (two batches under one parent used to share `logs/`
  and the second silently overwrote the first).

## Three results worth remembering

1. **H1 was nearly rigged and is now a different claim.** The rules could not *say*
   `interference+grayhole`, so their S6 accuracy was 0.0 by construction. With R4 and
   re-tuning it is 0.02 — not because the rule is bad but because the rule fires where
   evidence is ambiguous, so permitting it cheaply produced 403 false accusations on the
   tuning seeds and the no-accusation filter forces the threshold up. The claim to defend
   is "the agents name the compound cause more often **at the same false-accusation
   rate**", and both numbers belong in the table.
2. **The validator cannot prevent a false accusation.** On S6, `agents` recorded one *with
   enforcement on*. Its properties are structural; blacklisting an honest relay nobody
   depends on breaks none of them. Recorded as threat **K7**: the claim is "blocks plans
   that would damage the mesh", never "prevents false accusations".
3. **The pilot's most useful number is a negative one.** On S6 the H4 arms were perfectly
   separated (A12 = 1.000) and the result was still "not supported", because the smallest
   p attainable at 3 vs 3 is 0.1. At 10 vs 10 the same separation gives 1.08e-5. The seed
   count stays at 10 and no design change follows from the pilot.

## Waiting on you

1. **Provider for the main runs — this is the decision that gates D8.** One full pass is
   **2 329 calls / 5.15 M prompt tokens** (measured, not estimated; ceiling 6 660). This
   machine has **no discrete GPU** (Intel Iris Xe), so Ollama is CPU-only: roughly 77 h for
   a 7–8B model, 32 h for 3–4B, 11 h for 1–2B. A hosted free tier is bound by its *token*
   cap, not its request cap — at 200 k tokens/day that is 26 days. Full arithmetic and a
   five-minute measurement recipe in **`docs/cost-estimate.md`**. My recommendation: measure
   Ollama's real prompt-eval rate first, then use a 3–4B local model over two nights.
2. **Should `DECISION_BUDGET` drop from 12 to 6?** It would roughly halve the bill, applies
   to all six arms equally so it cannot bias a comparison, and needs an amendment. I
   recommend **no** unless the measured throughput makes a pass impossible — changing it to
   fit the schedule is exactly the kind of decision that looks like fitting the method to
   the deadline.
3. **Nine check questions** are open in `docs/learning-log.md` (today's two are at the very
   bottom: the `best_static` ceiling that the safety budget forbids, and why the two agent
   arms recorded different retry counts).

## Exact next step (D7)

The methodology outline is due **18.11** — `docs/methodology-notes.md` is current to the
end of D6 and is the source for it. Then the real-model smoke test: point `LLM_BACKEND`
at the chosen provider, run a handful of S6 runs, and check three things the mock cannot
tell us — whether the model's answers parse, whether it *revises* a plan when told why it
was rejected (the mock always repeats), and its real prompt-eval throughput. Re-run the
positive and negative controls against that model before any main run; both currently pass
on the mock only.
