# Session handoff — Day 3, 2026-11-15 (closed D3 **and** D4; deadline 21.11.2026)

## Finished today
D2's last piece (telemetry tools), then all of D3+D4 in six commits: parameter registry, three baselines,
validator + twin, control loop, resumable runner, both tuning searches, and the LLM layer with
`single_agent` closing the loop on the mock LLM. 84 -> **208 tests**.

## Current state
- **Works:** `pytest -q` -> 208 passed. `python -m experiments.run --controllers fixed,rules,best_static,
  single_agent --scenarios S1,S2,S4,S5,N0 --seeds 1,2,3 --out results/raw/pilot/runs` -> 60 runs in ~9 s.
  `parameters_table` regenerates the 52-parameter table; Day-1/Day-2 output reproduces exactly.
- **Not built:** `agents` + `agents_no_validator` (D5; the registry raises NotImplementedError naming D5),
  S3/S6, the 9/25-node and random topologies, `analyze.py` (D9), the real-model smoke test, S7.
- **Artefact, not a bug:** `best_static` prefers the longest OGM interval everywhere (decision 1). Bare
  `python` is still the broken Store alias — always `.venv\Scripts\python.exe`.

## Files changed and why
- `src/agents/tools.py` — the agents' only window on the mesh; closes D2.
- `src/meshsim/parameters.py`, `experiments/{environment,parameters_table}.py` — one registry generates
  the paper's parameter table; every run records its commit, machine and model id.
- `src/controllers/{base,fixed,rules,best_static,registry,loop}.py` — action menu, bounded rules, the
  three baselines, and one shared loop so that only *deciding* differs between arms.
- `src/agents/validator.py` + `src/meshsim/twin.py` — 8-property safety layer + forward replay; `src/meshsim/{protocol,simulation}.py` — blacklist semantics (B6), pausable run.
- `experiments/{run,tune_rules,tune_best_static}.py` — resumable runner; tuning on seeds 11-15 only.
- `src/agents/{llm_client,single_agent,controller}.py` + `prompts/` — mock-first LLM layer, versioned
  prompts, D4's agent. `docs/` — A9/B6/B7/T1-T6, amendments A2/A3, threats I8-I10/L6-L7, methodology.

## Exact next step (D5)
`src/agents/monitor.py` + `planner.py` with prompts `monitor.v1.md` / `planner.v1.md`, wired into `agents`
and `agents_no_validator` by `build_agent_controller`. The two arms must differ **only** in the validator's
`enforce` flag (the registry already sets it), or H4 is confounded. A rejected plan returns to the planner
with the verdict's reason — one retry, counted against the 12-call budget. `SingleAgentController` is the template for parsing, cost accounting and logging.

## Waiting on you
1. **Add batman-adv's per-hop TQ penalty?** (recommend yes, and before any main run). Without it, at a
   0.5 s interval the TQ measurement noise (~3%) exceeds the 2% per-hop loss difference, so routing picks
   paths by noise and a long OGM interval looks free. It changes every number produced so far.
2. Accept `simulation.py`, `twin.py`, `loop.py`, `registry.py` as modules beyond the planned layout, and
   confirm **B2** (simplified TQ) — decision 1 is part of that confirmation.
3. Six check questions are open in `docs/learning-log.md`; today's three are at the very bottom.
