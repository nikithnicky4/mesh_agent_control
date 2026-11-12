# Session handoff — Day 2, 2026-11-12 (deadline 21.11.2026)

## Finished today
The **Day-1 milestone is closed** and Day 2 begun: `network.py` (links, loss), `protocol.py`
(OGM receptions, TQ, routing), `traffic.py` (packet walk, attacker drops), `metrics.py` (PDR,
delay, overhead, recovery, CSV), `simulation.py` (SimPy loop), first figure. 3 -> **54** tests.

## Current state
Works: `pytest -q` -> 54 passed; `-m experiments.demo_node_failure` -> healthy PDR **0.956**,
A failed at t=100 s gives **0.974** before and **0.000** after, never recovers, figure + 2 raw
CSVs written. The paper's core claim is an executable test: under a blackhole PDR collapses
while path TQ stays as good as in the same run with no attacker. Missing — the rest of Day 2:
no `scenarios.py` (S1-S7 still built by hand), no probes, controllers, runner, twin or LLM;
`grid_topology()` has never been run. Bare `python` is the broken Store alias — always
`.venv\Scripts\python.exe`.

## Files changed and why
- `network.py` — a link needs the same channel and `distance < min(range)`, so symmetry (A4)
  holds by construction; `ogm_interval_s` and `behaviour` sit on the node.
- `protocol.py` — TQ over a 10 s *time* window (a count window would freeze a dead node's TQ
  forever); routes = Dijkstra on `-log(TQ)` from the gateway, hence loop-free. Routing reads
  **only the TQ table**, never the true graph — which is what makes detection cost time.
- `traffic.py` / `metrics.py` — drop reasons (no_route / link_loss / blackhole / grayhole) are
  the ground truth for scoring a diagnosis; recovery time is `None` for "never", not `0.0`.
- `simulation.py` — **new module, not in BASE.md**: keeps time out of the other files.
- `experiments/demo_node_failure.py` + `results/` — the D1 figure and its raw data; `docs/` —
  A3/A4/A5/B1/B2/B3/C2 `implemented`, A6/A7/A8/B5 added, methodology notes extended.

## Added to the plan (2026-11-12)
Per-run environment record (incl. git hash, model id) and ONE central parameter config
(`src/meshsim/parameters.py` with `to_table()`), both on **D3**, before controllers multiply
the constants. `scipy` + `psutil` must be pinned before the pilot. Topologies 9/16/25 and
random still missing from `network.py`. Validator must run in **shadow mode** or H4 is
unmeasurable. See `docs/preregistration.md` (frozen) and `docs/threats-to-validity.md`.

## Exact next step
`src/meshsim/scenarios.py`: a `Scenario` = topology + `ScheduledEvent` list + ground-truth
label, covering S1 failure, S2 interference, S4 blackhole, S5 grayhole on the 16-node grid,
fault at t=100 s of a 300 s run. Then `tests/test_scenarios.py` asserting each one really
produces its symptom, and one PDR figure per scenario at 16 nodes.

## Waiting on you
1. Unanswered check question: only **A** at 15 dBm — links lost, nodes isolated, connected?
   and why it is strictly worse than the B case (part 4 is the real one).
2. `simulation.py` is an extra module beyond the planned layout — accept, or fold it in?
3. S2 needs numbers: interference radius and extra loss (suggestion: 120 m, +0.4).
4. Open since Day 1: confirm B2 (simplified TQ), now that it is implemented.
