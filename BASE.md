# CLAUDE.md – LLM Agents for Secure, Adaptive Mesh Network Control

## Who I am and what this is
I am Nikith, a Master's student in Computer Science (University of Passau).
This repository is the experimental part of my seminar paper in
"5766S Masterseminar Security Engineering", topic: **Control of mesh networks using agents**.

The seminar grades how I **write and present** the paper (in-class, handwritten).
So I must **understand every part of this code** well enough to explain and write about it
without looking. Teaching me is as important as building.

Deadline for complete results: **21.11.2026** (10 working days).
Later seminar sessions: Methodology outline upload 18.11, Methodology in-class 25.11,
preliminary results 02.12, Results in-class 09.12, figures 16.12, final paper 15.02.

## Research in one paragraph
Mesh routing settings (e.g. batman-adv OGM interval, transmit power, channel) are set once
and never changed. Nodes fail, channels get noisy, nodes move, and a malicious node can
forward routing messages (OGMs) honestly but drop all data (blackhole) or part of it
(grayhole); the routing metric (TQ) cannot see this. We build a closed loop of LLM agents
that **diagnoses the cause** of degradation and changes settings, with a **deterministic
validator** that blocks unsafe changes. We compare against fixed and rule-based control.

**Main RQ:** Can an LLM agent team that diagnoses the cause of degradation in a batman-adv
mesh restore packet delivery ratio (PDR) faster than fixed and rule-based controllers,
without applying unsafe changes?

- RQ1 Diagnosis: % correct cause (failure / interference / mobility / blackhole / grayhole),
  especially when symptoms overlap, vs tuned rules.
- RQ2 Recovery: PDR and recovery time vs fixed, tuned rules, best static config.
- RQ3 Security: time to isolate blackhole/grayhole; false accusations of honest nodes.
- RQ4 Safety & cost: unsafe plans blocked; effect of removing the validator; LLM calls,
  tokens, decision time.

**Closest related work (our gap):** LLMNet (DCOSS 2026) configures industrial meshes
offline, one-shot, no attacker. NetConfArena: closed-loop LLM config of wired routers.
B5G multi-agent auto-config: verifier agent for config syntax. Nobody does runtime
diagnosis + attack handling on a mesh with a measured safety layer.
LLMNet also found plain LLMs weak at numeric tuning → our LLM picks the **type** of action;
bounded rules pick exact values.

## Architecture (Fig. 1 of the paper – keep the code mirroring it)
Mesh → (1) Telemetry tools → (2) Monitor agent → (3) Planner agent → (4) Validator
→ approved → (5) Apply → back to Mesh. Rejected plans return to the planner with a reason.
Telemetry is treated as **untrusted data** (a node may be malicious).

1. Telemetry tools: `get_link_stats(node)`, `get_neighbors(node)`, `probe_path(src, dst, n)`.
2. Monitor (LLM): diagnosis = affected nodes + most likely cause + evidence (JSON).
3. Planner (LLM): chooses action type from a fixed menu:
   `set_ogm_interval`, `set_tx_power`, `set_channel`, `blacklist_neighbor`, `no_action`.
   Values come from bounded rules (OGM interval 0.5–5 s, etc.).
4. Validator (**plain Python, not an LLM**): graph stays connected, no isolated node,
   overhead below budget, max N changes per round; then replays the plan on a
   **digital twin** (deep copy of the simulator state, run forward K seconds).
5. Apply: execute approved actions; next round checks the effect.

Agents are invoked **event-triggered**: a cheap anomaly check (PDR or loss deviates) wakes
them, to keep LLM calls low. Log every trigger.

## Simulator model (simplified on purpose – document every assumption in docs/assumptions.md)
- Python, NetworkX (topology) + SimPy (time/events). 1 s resolution is fine.
- Nodes on a 2D plane; a link exists if distance < range(tx_power).
- Each link has base loss + interference loss (per channel/area).
- Each node sends an OGM every `ogm_interval` (default 1.0 s). TQ = share of OGMs received
  over a sliding window (simplified batman-adv). Next hop = neighbour with best path TQ.
- A failed node sends nothing. A blackhole forwards OGMs but drops all data;
  a grayhole drops a fraction (e.g. 30–50%).
- Shorter OGM interval → faster detection but more control overhead (count OGM bytes).
- Traffic: several nodes send data packets to gateway G at a fixed rate.
- Use real defaults where they exist and say so (batman-adv OGM ≈ 1 s; OLSR HELLO 2 s).

## Scenarios
S1 failure (1–2 nodes off) · S2 interference (one area noisy) · S3 mobility (one node moves)
· S4 blackhole · S5 grayhole · S6 overlap (interference + grayhole at once)
· S7 (stretch) prompt injection: malicious node puts instructions into its hostname/log text.
Fault injected at t=100 s of a 300 s run. Topology: 4 nodes for development, 16 nodes
(grid or random, fixed seed) for results.

## Controllers (baselines + ours)
1. fixed – defaults never change
2. rules – threshold if-then rules; thresholds tuned on separate seeds
3. best_static – grid search over settings per scenario (hindsight upper bound)
4. agents – monitor + planner + validator (ours)
5. agents_no_validator – ablation
6. single_agent – ablation (one LLM does diagnosis and planning)

## Metrics (per run, saved to CSV)
PDR, end-to-end delay, recovery time (fault → PDR back ≥ 95% of pre-fault),
control overhead, diagnosis correct (y/n vs ground truth), time to isolate attacker,
false accusations, unsafe plans blocked, LLM calls, tokens, decision latency.

## Experiment protocol
- Config = (scenario, controller, seed). 30 seeds for non-LLM controllers; LLM controllers
  30 if the budget allows, minimum 20. The final number is fixed in docs/preregistration.md
  BEFORE the main runs, with the reason.
- Run order is randomised across controllers (not all of one controller first).
- Temperature 0, one fixed model version for all final runs; model name via env var.
- Simulation time pauses while agents think; real latency logged separately.
- Raw results → `results/raw/*.csv`; figures → `results/figures/`;
  every prompt/response → `logs/llm/*.jsonl`. Never delete raw data.
- One command reproduces everything: `python -m experiments.run --all` then
  `python -m experiments.analyze`.

## Methodology requirements (seminar lecture 4 – the grader checks these)
**Hypotheses, fixed before any main run** in `docs/preregistration.md` (with refutation rule):
- H1 (RQ1): in S6 overlap, agents diagnose the correct cause more often than tuned rules.
  Refuted if median diagnosis accuracy is not higher.
- H2 (RQ2): across S1–S5, agents have lower recovery time than fixed and tuned rules.
  Refuted if median recovery time is not lower.
- H3 (RQ3): agents isolate the blackhole/grayhole faster than tuned rules, with no
  false accusation in the negative control. Refuted otherwise.
- H4 (RQ4): removing the validator increases unsafe changes applied and lowers PDR.
  Refuted if there is no difference.
Also freeze: metrics with operational definitions, number of runs, statistics.

**Statistics:** report median and range (plus IQR); two-sided Mann–Whitney U test per
comparison; effect size Vargha–Delaney A12; alpha = 0.05; say how multiple comparisons
are handled (Holm correction). Never call something "better" without test + effect size.

**Control runs – run BEFORE the main experiment; if one fails, stop and fix:**
- A/A: fixed vs fixed, different seeds → no significant difference.
- Positive control: blackhole that drops 100% on the only path, rules and agents must both
  notice it via probes → probe/detection pipeline really works.
- Negative control: no fault at all → agents make no harmful changes, zero false
  accusations, PDR stays stable.
- Perturbation: other topology seeds and run order → same conclusion.

**Pilot:** small run (2 scenarios × 3 seeds × short duration) before the main runs;
change the design after the pilot, never after the main runs.

**Validity built in:** same simulator, topology, traffic, budget and machine for all
controllers; rule baseline tuned on separate seeds with the same effort as our prompts;
ground-truth cause label per scenario for diagnosis accuracy; topologies varied
(9, 16, 25 nodes; grid and random); scope stated (simulated batman-adv-like mesh).

**Environment & parameters:** every run writes an environment record (CPU, RAM, OS,
Python and library versions, git commit hash, LLM provider/model id, date).
All parameters live in ONE config file and are exported as the paper's parameter table.

**Threats to validity:** keep `docs/threats-to-validity.md` with the four types
(conclusion, internal, construct, external): threat + mitigation, updated as we go.
LLM-specific threats: non-determinism even at temperature 0, model version drift,
prompt sensitivity, simulation vs reality.

**Ethics:** simulation only, own environment; prompt-injection experiments only against
our own agents.

## Repository layout
```
src/meshsim/        network.py protocol.py traffic.py scenarios.py metrics.py twin.py
                    simulation.py parameters.py
src/controllers/    fixed.py rules.py best_static.py base.py loop.py registry.py
src/agents/         tools.py monitor.py planner.py validator.py llm_client.py prompts/
                    controller.py single_agent.py
experiments/        configs/ run.py analyze.py environment.py parameters_table.py
                    tune_rules.py tune_best_static.py
results/            raw/ figures/
logs/llm/
docs/               learning-log.md assumptions.md methodology-notes.md
tests/
```
Four modules beyond the original plan, accepted on 2026-11-17 because each one exists to
keep a *comparison* honest rather than to add a feature:
`meshsim/simulation.py` runs one scenario forward and can be paused while an agent thinks;
`meshsim/twin.py` is the deep-copied replay the validator judges a plan on;
`controllers/loop.py` is the single control loop every arm shares, so that only *deciding*
differs between them; `controllers/registry.py` is the one place an arm is defined, so no
run can be produced with the wrong safety setting. `meshsim/parameters.py` is the single
parameter registry the paper's table is generated from.
`llm_client.py` must support a **mock LLM** (deterministic, no API) for tests and
development, plus a real provider selected by env var. API keys only from env vars
(`.env`, listed in `.gitignore`), never committed.

## LLM providers (all free; use one OpenAI-compatible client, switch via env vars)
- `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` select the provider.
- Development: mock LLM first, then a local model via Ollama (`http://localhost:11434/v1`).
- Main candidates for final runs: local Ollama model (unlimited, reproducible) and/or
  GWDG Academic Cloud Chat AI API (free for students, ~400 requests/day) or Groq free tier
  (~1,000 requests/day per model).
- Free tiers have daily caps: add retry with backoff on HTTP 429, and a resumable runner
  that skips runs whose CSV already exists, so runs can be spread over several days.
- All final runs use ONE fixed model; record provider, model id and date in every CSV.

## How you (Claude Code) must work with me
1. **Plan first.** At the start of each session, explain today's goal in ≤5 bullets and
   wait for my OK before writing code.
2. **Small steps.** One module at a time, each with a test or a runnable demo. Commit
   after each working step with a clear message.
3. **Teach me.** After each step, explain in plain English (short sentences) what the code
   does and why, and append 3–6 lines to `docs/learning-log.md`: what we built, the
   concept behind it, one question my supervisor might ask and its answer.
4. **Ask me one check question** at the end of each step so I can test my understanding.
5. **Never fabricate results.** Numbers in docs come only from `results/raw`. If something
   fails or looks wrong, say so plainly.
6. **Do not change the research design** (RQs, scenarios, baselines, metrics) without
   asking me first. Simplifications go into `docs/assumptions.md` with a reason.
7. **Keep cost low:** use the mock LLM until the pipeline works end to end; run the real
   model only for small checks, then for final runs. Report expected number of calls
   before any big run.
8. Write `docs/methodology-notes.md` as we go (tools, parameters, settings, past tense),
   so I can turn it into the Methodology section.
9. Keep code simple and readable over clever. Python 3.10+, type hints, docstrings.
10. **Two session documents.** `docs/session-handoff.md` = short state of the project so a
    fresh session can continue (overwrite each time). `docs/learning-log.md` = my study
    notes (append, never delete). When I say "wrap up", update both and commit.
    When a new session starts, read CLAUDE.md, then `docs/session-handoff.md`.

## 10-day milestones
- D1: repo, env, 4-node sim, OGM + TQ + routing, PDR plot with a node failure.
- D2: 16 nodes, traffic, probes, scenarios S1 S2 S4 S5, metrics module.
- D3: fixed, rules, best_static controllers; experiment runner + CSV output.
- D4: tools API, mock LLM, single agent end to end.
- D5: monitor + planner + validator + digital twin; prompt/response logging.
- D6: S3, S6, ablations; preregistration + control runs (A/A, positive, negative) + pilot.
- D7: Methodology outline (seminar upload 18.11); real-model smoke test; cost estimate.
- D8: full runs (seed count from preregistration), randomised order.
- D9: analysis: medians, Mann–Whitney U, A12 effect sizes, plots, parameter table.
- D10: README, Dockerfile, reproducibility check from a clean clone, short demo video
  of the agents isolating a blackhole. Stretch: S7.
