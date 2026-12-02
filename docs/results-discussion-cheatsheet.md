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
  **0.562**, max **1.062**. **Mesh partitioned, like-for-like: 34 of 50 local vs 0 of 47
  centralised** — both arms S1–S6, both excluding the 10 S3 cells that are structural in
  every arm, N0 excluded from both. Per scenario (local): S2 10/10, S4 9/10, S6 10/10,
  S5 5/10, S1 0/10. *Secondary, as committed earlier:* 44/60 vs 0/57 — but those two were
  **corrected differently** (local kept S3, centralised kept N0), so quote the
  like-for-like pair. **Measurement differs between the arms:** local `mesh_partitioned`
  is recorded live per run; the centralised value is **derived after the fact from packet
  logs** (`experiments/partition_evidence.py`), which observes a consequence and is
  therefore a **lower bound** — the conservative direction for this claim.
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
## 2b MAIN — H7: **REFUTED on the mesh, transformative offline.** The gap IS the finding
**H7a undecidable, H7b refuted.** H7a: schema-valid **1.0 vs 1.0**, U = 112.5, Holm p = 1,
A12 = 0.500 — the analyser itself prints **`degenerate (all values tied)`**; the untuned
0.5B is at **ceiling** (769/769 vs 807/807). *Say:* a **preregistration limitation**, chosen
when the 1.5B's 41 % invalid rate made validity look discriminating; nothing redefined.
H7b — **give all three, never one**: median **0.5591 tuned vs 0.6056 untuned**,
**Holm p = 0.857**, **A12 = 0.587 (small, favouring TUNED)**. The preregistration §2 judges
**direction by the MEDIAN** — "(a) the median is in the predicted direction… if (a) fails,
**refuted**" — and A12 is condition **(c)**, an effect-size floor, *not* a direction test.
So: refuted by (a). **And the choice does not matter: (b) fails on its own at p = 0.857**,
so even reading direction from A12 gives at best "not supported". *Why they disagree:* the
untuned arm is **bimodal** — ~0.74 in interference-heavy S2/S6, **exactly 0.000 in S4**
(range 0–0.8049, IQR 0.707). **"Tuning made diagnosis worse" is the wrong sentence.**
- **Offline, 300 rows from runs held OUT of training — exact (cause+kind+target):** base
  **0.053** → 200 **0.463** → 1 000 **0.597** → **all 0.927**. 3B stock **0.013**, 0.5B
  stock **0.000**. **This is the data-size curve** (the loss gap is not): all four are
  scored on the same unseen rows, so the comparison holds whatever the absolute number
  means.
- **Say "in-distribution accuracy on unseen runs", NOT "rules out overfitting."** Split is
  **by seed/run** (train 11–26, test 27–30), so **0 of 2 595** test rows share
  (seed, scenario, node) with a train row — **memorisation of training rows is ruled out**.
  But observations are near-identical by construction (same simulator, topology, scenarios,
  oracle: nearest-train token Jaccard **0.913 for ~every row**), so **overfitting to the
  distribution is NOT excluded**, and nothing here speaks to a new topology or fault type.
  *If challenged on leakage:* **17/2 595** test rows (3 of the frozen 300) have a
  byte-identical train observation — naturally recurring states — and **excluding them the
  tuned score RISES to 0.9327** (it gets 1 of those 3). Leakage is not what produces 0.927.
- **THE HEADLINE: offline skill did not transfer to control.** 0.927 exact on held-out rows,
  **no mesh improvement**. Not the same task — offline scores one complete observation;
  the mesh scores only nodes the **wake trigger** woke, under live observations, and then
  must *act*. A result about **benchmark vs control evaluation**, with both measured on one
  model. Strongest argument against quoting dataset accuracy as control performance.
- **What the base control overturned — quote this if asked about rigour.** `base` = same
  weights, our quantiser, **no adapter**: it partitions **15/15** where stock partitions
  **0/15**, and tuned-all partitions **10/15** — *less than its own control*. **So the
  partitioning is the quantisation pipeline, not the tuning.** Without this arm we would
  have blamed the fine-tuning. Collapse-breaking splits the same way: stock 1 distinct
  cause → base 2 (pipeline) → **tuned 5, all of them** (adapter).
- **What tuning unambiguously owns: false accusations 62 → 0** in all three tuned arms
  (base control 21). The thing every other model here does badly, eliminated.
- **Training:** `adapter_all` 2202 steps / 3 h 57 m, loss **0.6084 → 0.0067**, 120 points in
  `results/raw/lora/training_loss.csv` (`python -m experiments.lora_loss`, from the
  committed notebook). **88 % of the fall is in the first 40 steps**, then a noisy
  non-monotone plateau (min 0.0043 @ 2000). **Do NOT read `adapter_1000` 0.043 vs `all`
  0.007 as "more data helps"** — training fit, 2202 steps vs 186 (~12×). Held-out data
  answers that, and does: 0.463 → 0.597 → 0.927.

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
*Why* (`logs/llm/4x4_grid_S4_agents_seed01.jsonl`, 32 calls: 12 monitor, 12 planner, 8
retry): the **monitor** is right — "the gateway is dropping all data it is asked to
relay… consistent with a blackhole", `affected_nodes` the nine starved nodes n11…n33. The
**planner** then blames the *endpoint* of the failing paths, `blacklist_neighbor n00` —
the gateway, not the attacker **n10**. The validator refuses (it would isolate the mesh),
and the **retry proposes blacklisting the victims instead**: "Blacklisting it would
isolate the mesh… instead we should blacklist the affected nodes n11, n12, … n33". Over
all 17 S4/S5 `agents` runs, 1 589 planner targets are overwhelmingly **victims** (n23 210,
n33 197, n13 161, n32 155 …) and never n10. False accusations in S4 **median 3 (0–6), 27
in total**. **Credit assignment over a 16-node graph, not pattern recognition, is what a
3B fails at** — and the refusal makes it worse, not safer.

## 5 UNEXPECTED — the 3B is a constant function, and the full batch proves it
The local 3B answered `blackhole` on **2365 of 2365** calls — never `healthy`, never any
other cause; only the target varied. Schema-valid 2358/2365, so the answers were **well
formed and wrong**. This explains the accuracy arithmetically: S4 **median 0.297
(0.111–1.000)** is the base rate of nodes the oracle calls `blackhole`; S1, S2, S3, S5, S6
are **0.000** because their oracle never says `blackhole`. Model behaviour is a **result**:
no prompt, threshold or metric was changed after seeing it.
- **The local validator says "safe" while the mesh splits.** Over the 60 confirmatory
  local runs it refused **1 898 actions** — `duplicate` 1 359, `keeps_route` 535,
  `target` 4 (`results/raw/refusals_by_check.csv`; one refusal can trip several checks) —
  and recorded **0 unsafe changes applied**, in the very runs where the mesh partitioned
  (**34 of 50** like-for-like). It cannot ask whether the mesh stays connected, only
  whether *it* keeps a route (plan 4.5). The decentralised echo of H4, and the argument
  for a connectivity check in a per-node validator.
- **Where no fault exists, the arm is free and silent:** the wake trigger never fired in
  N0 (0/10 runs, 0 calls) and fired in only 2/10 S1 and 3/10 S3 runs — so diagnosis
  accuracy is *undefined* there, not zero, and S1/S3 partly measure the trigger (A8).

## DISCUSSION
**Meaning.** The agents are good at *naming* a compound fault (H1) and bad at *acting* on
it (H3); a deterministic validator measurably prevents the damage that gap causes (H4).
**Moving them into the nodes did not fix the inference — it changed the failure mode.**
The centralised 3B blamed the gateway and, when refused, proposed blacklisting the victims;
the decentralised 3B blames whichever neighbour it is looking at, isolating the attacker
fast *and* partitioning the mesh in 34 of 50 runs (like-for-like). Both are
credit-assignment failures. **That is a result about the model, not the architecture** —
the local view demonstrably contains what is needed.
**And fine-tuning is where that argument runs out, which is the paper's most useful
sentence.** The tuned 0.5B answers the same diagnosis task at **0.927 exact on 300 rows
held out of training** — against the untuned 0.5B's 0.000 and the 3B's 0.013 — and on the
mesh **H7 is refuted**. So the inference gap *is* closable by training, and closing it
**did not improve control**. Naming, acting and controlling are three different things, and
we measured all three on one model. What tuning did own: **false accusations 62 → 0**. What
it did not cause: the partitions — the **pipeline-base control partitions 15/15 with no
adapter**, so that belongs to the quantiser, and without that arm we would have blamed the
tuning.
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
