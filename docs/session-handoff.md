# Session handoff — Day 2, 2026-11-12 (deadline 21.11.2026)

## Finished today
Day-1 milestone **closed** (OGM, TQ, routing, traffic, metrics, first PDR figure) and most of
Day 2: `network.py`, `protocol.py`, `traffic.py`, `metrics.py`, `simulation.py`,
`scenarios.py`. Then the methodology requirements from BASE.md lecture 4:
`docs/preregistration.md` **frozen** (H1-H4, metric definitions, 360+135 run matrix,
Mann-Whitney U + A12 + Holm) and `docs/threats-to-validity.md` (29 threats). 3 -> **84** tests.

## Current state
Works: `.venv\Scripts\python.exe -m pytest -q` -> 84 passed. Two figures, both from real runs:
`day1_node_failure.png` (4-node line, A fails -> PDR 0.000, never recovers) and
`day2_scenarios.png` (16-node grid, no controller, pre-fault PDR 0.911 -> S1 recovers in 5 s,
S2 never, S4 0.67, S5 0.81). The paper's core claim is an executable test: under a blackhole
PDR collapses while path TQ stays as good as in a run with no attacker.
Missing: telemetry probes (last piece of D2), all controllers, runner, twin, LLM, S3/S6, the
9/25-node and random topologies, and `scipy` + `psutil` in `requirements.txt`.
Bare `python` is the broken Store alias — always `.venv\Scripts\python.exe`.

## Decisions a fresh session must not undo
- **Routing reads only the TQ table**, never the true link graph. A dead node stays in use
  until its OGMs age out; that delay is what `set_ogm_interval` trades against overhead.
  Reading the true graph would make detection free and quietly destroy RQ2.
- **TQ uses a 10 s *time* window**, not a count of the last N OGMs: a silent node must decay
  to 0 instead of freezing at its last value.
- **Ground truth lives in `scenarios.py`** (cause label, attacker id) and never reaches a
  controller or an agent — it is read only when scoring H1 and H3.
- **Recovery needs 2 sustained buckets** (preregistration amendment A1), calibrated on the
  negative control, not on S4. Never-recovered is `None`, distinct from `0.0`.
- `simulation.py` is a module beyond BASE.md's layout; it keeps time out of the other files.
- S2 interference: radius **100 m**, **+0.4** loss around n22 (120 m would cover most of a
  240 m grid). Attacker for S4/S5 is **n10**, a gateway neighbour.

## Added to the plan (D3, before controllers multiply the constants)
Per-run environment record (CPU/RAM/OS/versions/**git hash**/model id) and ONE central
parameter config `src/meshsim/parameters.py` with `to_table()` for the paper's parameter
table. The validator must run in **shadow mode** for every controller, or H4 is unmeasurable.

## Exact next step
`src/agents/tools.py`: `get_link_stats(node)`, `get_neighbors(node)`, `probe_path(src, dst, n)`
returning JSON-shaped dicts from measured state only — never the true graph, never ground
truth — with free-text fields marked untrusted (C4). That closes D2; S3 and S6 come on D6.

## Waiting on you
1. Check question: only **A** at 15 dBm — links lost, nodes isolated, connected? And part 4:
   why is it strictly worse than the B case?
2. Check question: in the S4 panel PDR collapses to ~0.05 at t=175-215 s, then returns to 0.8
   with no controller and no repair. What moved?
3. Accept `simulation.py` as an extra module, or fold it in?
4. Confirm B2 (simplified TQ), open since Day 1, now implemented and tested.
