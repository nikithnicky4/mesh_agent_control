# Session handoff — Day 3/4, 2026-11-15 (deadline 21.11.2026)

## Finished today
Milestones **D3 and D4 closed** in four commits. D2's last piece first
(`agents/tools.py`: `get_link_stats`, `get_neighbors`, `probe_path`, `snapshot`), then the
central parameter registry and per-run environment record, then the three baselines
(`fixed`, `rules`, `best_static`), the **validator + digital twin**, the control loop, the
resumable runner and both tuning searches, and finally the LLM layer (one
OpenAI-compatible client + deterministic mock, versioned prompts, `single_agent` closing
the loop end to end). 84 -> **208** tests.

## Current state
`.venv\Scripts\python.exe -m pytest -q` -> **208 passed**. One command runs the offline
arms: `python -m experiments.run --controllers fixed,rules,best_static,single_agent
--scenarios S1,S2,S4,S5,N0 --seeds 1,2,3 --out results/raw/pilot/runs` (60 runs in ~9 s).
`python -m experiments.parameters_table` regenerates `docs/parameter-table.md` (52
parameters) and the environment record.

Working: simulator (D1/D2), telemetry tools, parameters registry, environment record,
3 baselines + `single_agent`, validator (8 properties) with the twin, control loop,
runner (resumable, randomised order, per-run decision logs), rule tuning, best_static
grid search. Pilot output in `results/raw/pilot/` with a README saying why it is **not** a
result (mock LLM, 2 of 6 arms missing, 3 seeds).

Missing: `agents` and `agents_no_validator` (monitor + planner, **D5** — the registry
raises `NotImplementedError` naming D5), S3 and S6, the 9/25-node and random topologies,
`experiments/analyze.py` (D9), the real-model smoke test, S7.

Bare `python` is the broken Store alias — always `.venv\Scripts\python.exe`.

## Decisions a fresh session must not undo
- **Telemetry reads measured state only.** No tool may touch `Node.state`,
  `Node.behaviour`, the true link graph or a packet's drop reason. A probe reports only
  that nothing arrived. `tests/test_tools.py` serialises a whole snapshot in S1/S2/S4/S5
  and asserts no cause word appears; if that test ever fails, every diagnosis number is void.
- **Probes and the twin have their own RNGs** (`seed + 10000`, `seed + 20000`). Measuring
  must not shift the run's random draws, or controllers that probe differently face
  different faults.
- **The twin runs with the data plane switched off.** It is a deep copy, so it *could*
  predict PDR perfectly and diagnose the attack — which would make the validator an oracle
  and the agents redundant. It answers structural questions only.
- **Blacklist = "not as a next hop"** (B6). The node keeps its own route. Otherwise
  isolating the attacker would delete its own traffic from PDR (6.7%, more than the 5%
  recovery margin) and recovery could never be recorded in S4/S5.
- **The validator is attached to every arm, in shadow mode for the non-agent arms.**
  Without that, "unsafe changes applied" is identically zero wherever there is no safety
  layer and H4 is unmeasurable.
- **No simulated time passes while a controller observes, thinks or acts**, and every arm
  gets the same `DECISION_BUDGET` (12). Tested via identical packet counts across arms.
- **Tuning uses seeds 11-15 only**, disjoint from every measured seed, asserted by a test.
- **The parameter table is generated from the code**, never written by hand; a test fails
  while any numeric simulator constant is missing from the registry.
- **Startup configurations are checked statically but not replayed**, because `fixed`
  deploys its defaults unvalidated and judging one arm's deployment choice more strictly
  makes the arms incomparable.
- Prompts are **versioned files**; a wording change means a new file, never an edit.
- The **mock LLM is a test double**, deliberately cruder than the tuned rules. No number
  produced with `env_llm_model = mock` is a result.

## Exact next step (D5)
`src/agents/monitor.py` and `src/agents/planner.py` plus prompts `monitor.v1.md` and
`planner.v1.md`, wired by `build_agent_controller` into `agents` and
`agents_no_validator` — the two arms differ **only** in the validator's `enforce` flag the
registry already sets, so H4 compares two arms that share every line of decision code.
A rejected plan returns to the planner with the verdict's reason (one retry, counted as an
extra call against the 12-invocation budget). Everything else it needs exists:
`SingleAgentController` is the template for parsing, cost accounting and logging.

## Waiting on you
1. **A design decision, before the main runs.** `best_static` chose the *longest* OGM
   interval (5 s) in every scenario, including the negative control, because our simplified
   TQ (B2) omits batman-adv's per-hop penalty: at 0.5 s the measurement noise on TQ (~3%)
   exceeds the 2% per-hop loss difference, so routing picks paths by noise, while at 5 s TQ
   is almost always 1.0 and ties break by hop count. **I recommend adding the per-hop
   penalty** — it is what the real protocol does and it removes an artifact that makes a
   long OGM interval look free. It changes every number produced so far, which is why it
   must be decided now and not after the main runs.
2. **Carried over from Day 2** (still open): accept `simulation.py` as an extra module
   (now joined by `twin.py`, `loop.py`, `registry.py` on the same grounds), and confirm
   **B2** (simplified TQ) — question 1 is part of that confirmation.
3. **Check questions** (one per step, oldest first, all in `docs/learning-log.md`):
   15 dBm isolation; what moved in the S4 panel at t≈215 s; which two results a
   true-link-graph telemetry would destroy; what stops a post-hoc `GRAYHOLE_DROP` change;
   which hypothesis an overhead budget of 2.0 would make unmeasurable; what is wrong with
   the sentence "the agents applied no unsafe changes".
