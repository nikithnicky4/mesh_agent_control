# Results & Discussion — one page (lecture structure)

All numbers real, from the complete matrix (2026-12-01). Nothing rounded in our favour.
Source: `results/analysis/comparisons.csv`, `docs/upload-2026-12-02/hypothesis_summary.md`.
**Wording:** `may indicate` (one run) · `suggests` (direction + test) · `shows in our
setting` (all three A11 conditions). Never "proves" or "better" without test **and** A12.
**Every finding:** refer to the figure → median, range, U, Holm p, A12, n → what it does
*not* license.

## 0 Recap (2 sentences)
16-node simulated batman-adv-like mesh, 6 scenarios + N0 control, fault at t = 100 s of a
300 s run, seeds 1–10. 413 of 420 centralised runs completed; 7 crashed, reported, not
re-run (so `agents` S4 = 9, S5 = 8). `mesh-qwen3b:v1` (Qwen2.5-3B, Q4_K_M, temp 0, seed 42).

## 1 MAIN — H5: decentralised vs centralised (model held at 3B, A11.2)
**H5 NOT SUPPORTED.** H5a supported, H5c refuted — and both together are the finding.
- **H5a supported.** Time to isolate, *local* definition (no honest node still routes
  through the attacker). **S4: 15 s (10–25) vs 200 s censored**, U = 0, Holm p = 2.1 × 10⁻⁴,
  **A12 = 0.00 (large)**. **S5: 57.5 s (15–200) vs 200 s**, U = 4, p = 7.5 × 10⁻⁴, A12 = 0.05.
  The centralised arm never isolated the attacker in any run.
- **H5c REFUTED — this is the cost.** False accusations pooled S1–S6: **median 9 (0–17) vs
  0 (0–7)**, U = 2580.5, Holm p = 9.0 × 10⁻⁷, **A12 = 0.755 (large)**. 421 honest nodes
  blacklisted across 60 runs, against 90.
- **It isolates the attacker by blacklisting most of the mesh.** Blast radius median
  **0.562**, max **1.062**. **Mesh partitioned in 44 of 60 fault runs** (S2 10/10, S3 10/10,
  S4 9/10, S6 10/10, S5 5/10, S1 0/10) against **0 of 57** centralised.
- **H5b refuted** (reported, not decisive): medians in the predicted direction 2 of 5;
  worst S2 **200 s censored vs 32.5 s**, A12 = 0.90 — the local arm never recovers S2.
- **H5d supported** (cost, not quality): **41 vs 17 LLM calls** per run, p = 0.0100,
  A12 = 0.637 (small) — 2.4× the calls for a worse outcome.

## 2 MAIN — H6: does capability fall with model size? **NOT SUPPORTED — it is not monotonic**
Schema-valid answer rate, S2+S4+S6 × seeds 1–5, n = 15/arm: **3B 1.00 · 1.5B 0.41 ·
0.5B 1.00**. Only **H6b** (3B > 1.5B, p = 6.3 × 10⁻⁶, A12 = 1.00) holds; H6a refuted
(p = 0.33) and **H6c refuted in the opposite direction** (1.5B < 0.5B, p = 4.1 × 10⁻⁶,
A12 = 0.00). 1 of 3 → not supported.
- **The 1.5B's failure is specific:** `{"cause":"healthy","action":{}}` — parses, legal
  cause, **no `kind` field at all**, in **454 of 770** answers. Not a parsing artefact.
- **H6d–f (accuracy) all refuted**, none reaching Holm: 3B **0.00**, 1.5B **0.02**,
  0.5B **0.61**. **Do not say the 0.5B diagnoses better.** Every arm emits a near-constant
  cause — **3B `blackhole` 2365/2365, 0.5B `interference` 769/769**, 1.5B two labels
  (59/41) — so accuracy is how often one fixed label matches the per-node oracle in a
  fixed scenario mix (`results/analysis/cause_labels.csv`). S6 is mostly `interference`,
  so a model that learned nothing scores 0.61.
- **H7 running** (02.12, 4 arms × 15). LoRA on Qwen2.5-0.5B: `adapter_all` **2202 steps /
  3 h 57 m, loss 0.6084 → 0.0067**, 120 logged points in `results/raw/lora/training_loss.csv`
  (from the committed notebook; `python -m experiments.lora_loss`). **88 % of the fall is in
  the first 40 steps**, then a noisy plateau (min 0.0043 at step 2000) — not a smooth
  descent. 11 748 of 14 343 examples trained, **2 595 held out**, and the 300 offline rows
  come from those. So if H7 is negative, **"broken training run" is ruled out** — but
  ~0.007 is a near-perfect training fit, so **name overfitting**; the held-out subset, not
  the loss, is what distinguishes it. **Do not read the `adapter_1000` 0.043 vs
  `adapter_all` 0.007 gap as "more data helps"** — it is training fit: 2202 steps vs 186,
  ~12×, so the tighter fit is by construction. **The data-size curve is answered only by
  held-out performance** (offline subset + H7 runs). Four arms because
  `mesh-qwen05b-base:v1` (same weights, our quantiser) **answers differently** from
  `mesh-qwen05b:v1` — without it a sceptic blames the quantiser, not the tuning.

## 3 ABLATION — H4 supported (clearest positive), with the exploratory number that lands it
Validator on vs off, S1–S6 pooled, n = 57 vs 56: unsafe changes applied **median 0 vs 32**
(Holm p = 3.8 × 10⁻¹⁴, A12 = 0.14), PDR **0.883 vs 0.813** (p = 0.0012, A12 = 0.68).
255 plans blocked. **Controller-induced partitions: `agents` 0/57 (Wilson [0.000, 0.063])
against `agents_no_validator` 34/56 = 0.607 ([0.476, 0.724]) — intervals disjoint.** A cell
counts only where the `fixed` control kept its route, so "a route existed" is measured, not
assumed; S3's 10 cells are structural in every arm and excluded. *Qualify:* **exploratory**
— `mesh_partitioned` is a reported measurement under A11.1, no Holm, no verdict word; it
observes a *consequence*, so it is a lower bound. This measures the validator, not the agent.

## 4 UNEXPECTED — H3 refuted, and it drives the whole second phase
`agents` **never** blacklisted the real attacker: **0 of 9** S4, **0 of 8** S5, censored at
200 s, against `rules` **10 s** (10/10), p = 2.2 × 10⁻⁴, A12 = 1.00. Negative control clean.
*Why* (`logs/llm/4x4_grid_S4_agents_seed01.jsonl`): phenomenon right ("the gateway is
dropping all data it is asked to relay… consistent with a blackhole"), **attribution
wrong** — it blamed the *endpoint* of the failing paths and blacklisted nine victims.
Credit assignment over a 16-node graph, not pattern recognition, is what a 3B fails at.

## 5 UNEXPECTED — the 3B is a constant function, and the full batch proves it
The local 3B answered `blackhole` on **2365 of 2365** calls — never `healthy`, never any
other cause; only the target varied. Schema-valid 2358/2365, so the answers were **well
formed and wrong**. This explains the accuracy arithmetically: S4 **median 0.297
(0.111–1.000)** is the base rate of nodes the oracle calls `blackhole`; S1, S2, S3, S5, S6
are **0.000** because their oracle never says `blackhole`. Model behaviour is a **result**:
no prompt, threshold or metric was changed after seeing it.
- **The local validator says "safe" while the mesh splits.** It refused 143 actions and
  recorded **0 unsafe changes applied** — in the same 44 runs where the mesh partitioned.
  It cannot ask whether the mesh stays connected, only whether *it* keeps a route (plan
  4.5). The decentralised echo of H4, and the argument for a connectivity check.
- **Where no fault exists, the arm is free and silent:** the wake trigger never fired in
  N0 (0/10 runs, 0 calls) and fired in only 2/10 S1 and 3/10 S3 runs — so diagnosis
  accuracy is *undefined* there, not zero, and S1/S3 partly measure the trigger (A8).

## DISCUSSION
**Meaning.** The agents are good at *naming* a compound fault (H1) and bad at *acting* on
it (H3); a deterministic validator measurably prevents the damage that gap causes (H4).
**Moving them into the nodes did not fix the inference — it changed the failure mode.**
The centralised 3B blamed the endpoint and blacklisted nine victims; the decentralised 3B
blames whichever neighbour it is looking at, isolating the attacker fast *and* partitioning
the mesh in 44 of 60 runs. Both are credit-assignment failures. **That is a result about
the model, not the architecture** — the local view demonstrably contains what is needed —
and it is the strongest argument for the fine-tuning work (H7).
**H1 supported** (secondary): S6 diagnosis accuracy `agents` median 0.83 (0.67–1.00)
against `rules` 0.00, U = 100, p = 8.5 × 10⁻⁵, A12 = 1.00; pooled 88/107 = 0.822
[0.739, 0.883] against 1/42 = 0.024 [0.004, 0.123]. *Qualify:* naming ≠ acting — the same
runs made 26 false accusations. **H2 refuted**, 8 of 10; the one win S2 32.5 s against
200 s (fixed), A12 = 0.10.
**Related work.** LLMNet (offline, one-shot, no attacker), NetConfArena (wired), B5G
multi-agent (syntax verifier) all assume a global view. **Watchdog/pathrater (Marti et al.,
MobiCom 2000)** is the honest comparison — local per-node detection of a non-forwarding
neighbour — and our `rules` baseline *is* essentially that idea, finding the attacker in
10 s, 10/10. So the contribution is **not** "LLMs detect blackholes better"; it is a
measured account of *where* an LLM helps (naming a compound cause) and where a
deterministic layer must carry it. Say it first; a reviewer who knows Marti will otherwise.
**Limit to keep explicit: S5 is a measurement limit, not a reasoning limit.** The wake
threshold (0.5, calibrated on the no-fault control) leaves a 30–50 % grayhole victim at
0.5–0.7 delivery, *above* threshold, so that node may never wake. A node never asked cannot
reason badly.

| type | threat | what it does **not** show | next |
|---|---|---|---|
| External | simulated mesh, one topology family, one model family | that it holds on hardware or above 3B | batman-adv testbed; a 7B arm |
| Construct | H5a's two isolation definitions are different measurements | that local "isolation" equals central | both reported side by side |
| Construct | accuracy vs a *node* label, scored only on nodes the agent chose to diagnose | a per-node accuracy over the whole mesh | report the cause distribution beside it |
| Construct | centralised local-definition times come from **packet evidence**, not a live metric | that both arms were instrumented identically | agreed by `time_to_isolate_s`, empty in every centralised run; 14 `rules` runs left unscored |
| Construct | schema-valid rate scored after the fact from prompt logs | that it was measured live | one scorer over every arm's logs — stronger than A11.1's "same parser" |
| Internal | 7 crashed runs, non-random (S4/S5 agent arms) | that cells are equal-sized | reported per cell, never imputed |
| Internal | local validator cannot check connectivity | that decentralisation is safe mesh-wide | `mesh_partitioned`, both arms |
| Conclusion | n = 10 (and 9, 8) per cell; H6/H7 n = 15 | small effects | rank tests + A12 only; no mean headline |

**One sentence not to write:** "the agents performed well". They did one thing well and
several things badly, and the paper is stronger for saying which.
