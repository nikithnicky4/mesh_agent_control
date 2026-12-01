# Results & Discussion — one page (lecture structure)

Numbers are real or marked **[TODO]**. Nothing here is rounded in our favour.
Source: `results/analysis/comparisons.csv`, `docs/upload-2026-12-02/hypothesis_summary.md`.

## Wording scale — pick the weakest that fits
`may indicate` (one run, a log excerpt, a spot check) · `suggests` (direction + test, small
effect, or n small) · `shows in our setting` (all three A11 conditions met). **Never**
"proves", "demonstrates", or "better" without test **and** effect size beside it.

## Three-sentence pattern, every finding
**1 Refer** — "Figure 3 shows recovery time per scenario." **2 State** — median, range,
test, effect size, n. **3 Qualify** — what it does *not* license.

---

## RESULTS, in this order

**0 Recap (2 sentences).** 16-node simulated batman-adv-like mesh, 6 scenarios, fault at
t = 100 s of a 300 s run. 413 of 420 attempted centralised runs completed; 7 crashed and
are reported, not re-run, which is why `agents` has S4 = 9 and S5 = 8.
Model `mesh-qwen3b:v1` (Qwen2.5-3B, Q4_K_M, temp 0, seed 42), seeds 1–10.

**1 MAIN — H5, H6, H7 (the decentralised contribution)**
- **H5a** local vs centralised, time to isolate, S4 and S5: **[TODO]**. Judged on the
  *local* definition (no honest node routes through the attacker), both arms scored under
  both definitions.
- **H5c** false accusations pooled: **[TODO]**. **H5b** recovery, **H5d** calls: reported,
  not part of the verdict.
- **H6a–c** schema-valid rate, 3B vs 1.5B vs 0.5B: **[TODO]**. **H6d–f** local diagnosis
  accuracy vs the per-node oracle: **[TODO]**.
- **H7a–b** tuned 0.5B vs the *same* model untuned: **[TODO]**.
- Exploratory: data-size curve, D-gossip, partitioning, churn: **[TODO]**.

**2 SECONDARY — H1, H2**
- **H1 supported.** S6 compound cause, diagnosis accuracy: `agents` **median 0.83**
  (range 0.67–1.00, n = 10) vs `rules` **median 0.00** (range 0.00–0.00, n = 10);
  Mann–Whitney U = 100, Holm p = 8.5 × 10⁻⁵, **A12 = 1.00 (large)**. Pooled proportion
  (a different quantity): agents 88/107 = 0.822, Wilson 95 % CI [0.739, 0.883]; rules
  1/42 = 0.024, CI [0.004, 0.123]. *Qualify:* naming a compound cause is not acting on it
  — the same runs produced 26 false accusations in S6.
- **H2 refuted**, 8 of 10 comparisons. The one supported: S2 vs `fixed`, **32.5 s**
  (agents) vs **200 s** censored (fixed), Holm p = 0.0075, A12 = 0.10 (large). Against
  tuned `rules`, never faster; S4 **180 s vs 10 s**, Holm p = 0.012, A12 = 0.94. *Qualify:*
  A8 measured that S1 and S3 wake a controller in only 2/10 and 3/10 runs, so 4 of the 10
  comparisons were never going to show anything.

**3 ABLATION — H4 supported** (the clearest positive result), **and one exploratory
number that makes it concrete.**

*Refer:* `results/raw/partition_evidence.csv`, recovered from the committed packet logs.
*State:* **controller-induced mesh partitions — `agents` 0 of 57 runs (Wilson 95 % CI
[0.000, 0.063]); `agents_no_validator` 34 of 56 = 0.607 (CI [0.476, 0.724])**; every
non-agent baseline 0 of 60. **The intervals do not overlap.** A run counts only where the
`fixed` control kept its route in the same cell — `fixed` applies no actions, so it cannot
split anything, which is A11.1's "a route existed in the unfiltered graph" measured rather
than assumed. S3's 10 cells are structural in *every* arm and are excluded on that basis.
*Qualify:* **EXPLORATORY, not confirmatory** — `mesh_partitioned` is a reported measurement
under A11.1, not a preregistered hypothesis, so no Holm correction and no verdict word. It
also observes a *consequence* (a node could not reach the gateway when it tried to send),
so it is a lower bound.

**Why it matters in one sentence:** H4 says the validator prevents unsafe changes; this
says what one class of unsafe change actually *does* — it disconnects honest nodes from the
gateway.
Validator on vs off, S1–S6 pooled, n = 57 vs 56: unsafe changes applied **median 0 vs 32**
(Holm p = 3.8 × 10⁻¹⁴, A12 = 0.14, large); PDR **0.883 vs 0.813** (Holm p = 0.0012,
A12 = 0.68, medium). 255 plans blocked. *Qualify:* this measures the validator, not the
agent — it says the deterministic layer prevents damage the agent would otherwise do.

**4 UNEXPECTED — H3 refuted, and it drives the whole second phase.**
`agents` **never** blacklisted the real attacker: **0 of 9** S4 runs, **0 of 8** S5, so
time-to-isolate is censored at 200 s in every run, vs `rules` **10 s** (S4, 10/10) —
Holm p = 2.2 × 10⁻⁴, A12 = 1.00. Negative control clean (zero false accusations).
*Why,* with log evidence (`logs/llm/4x4_grid_S4_agents_seed01.jsonl`): the model got the
*phenomenon* right ("the gateway is dropping all data it is asked to relay… consistent
with a blackhole") and the *attribution* wrong — it blamed the **endpoint** of the failing
paths, then blacklisted nine **victims**. Credit assignment over a 16-node graph, not
pattern recognition, is what a 3B model fails at. That is the gap H5 tests.
**5 UNEXPECTED (second) — the 3B collapsed to a single answer when moved into the nodes.**
*Refer:* the real-model pilot, 3 runs, `results/raw/pilot-local/`.
*State:* the local agent answered `{"cause":"blackhole","action":{"kind":
"blacklist_neighbor"}}` on **198 of 198 calls**, across three scenarios, without one
exception — never `healthy`, never `no_action`, never any other cause or kind. Only the
target varied. Schema-valid **198/198**, so this is not a parsing artefact: the answers
were well formed and wrong. Stated reasons are confabulated — "no OGMs and dropping
probes" about a neighbour whose TQ is high in the very same prompt.
*Qualify:* this is **model behaviour and therefore a result**; no prompt, threshold or
metric was touched after seeing it. It also explains the diagnosis numbers arithmetically:
S4's `local_diagnosis_accuracy` is **0.2857** (28/98, the base rate of nodes the oracle
calls `blackhole`), and S5's and S6's are 0.00 because their oracle never says `blackhole`
at all. Full-batch numbers: **[TODO]**.

**The sentence that must travel with every isolation result.** The pilot isolated the
attacker in all three runs, uncensored, where the centralised arm is censored at 200 s in
every single run. **That is not a success.** It hit the attacker because it was
blacklisting nearly everybody: **11–15 false accusations per run**, blast radius up to
**0.94**, mesh partitioned in **2 of 3**. Never show time-to-isolate without those three
beside it — the figure `fig_decentralised.pdf` is built as four panels on one row for
exactly this reason.

- **Decentralised surprise:** **[TODO]** from the full batch (candidates already
  confirmed in the pilot: mesh partitioning under local-only validation; the per-node
  validator refusing **72–82 of 87–98** proposed actions, which is the decentralised echo
  of H4).

---

## DISCUSSION

**Meaning.** Our agents are good at *naming* a compound fault and bad at *acting* on it;
a deterministic validator measurably prevents the damage that gap causes.

**Why** — not speculation, from the logs: the failing attribution is a global
credit-assignment problem. Locally the same evidence is three lines (my next hop shows
perfect TQ, nothing I send through it arrives).

**Does the local arm resolve it? On the pilot, no — and the way it fails is the finding.**
Making the information local did **not** make the inference happen. It changed the
*failure mode*: the centralised 3B blamed the **endpoint** of the failing paths and
blacklisted nine victims; the decentralised 3B blames **whichever neighbour it is looking
at**. Both are credit-assignment failures; the local one is merely cheaper to be wrong
about, because a local blacklist costs one node's routing rather than the whole mesh's.
That is a result about **the model**, not about the architecture — the local view
demonstrably *contains* what is needed — and it is the strongest argument available for
the fine-tuning work (H7). Full-batch confirmation: **[TODO]**.

**Related work.** LLMNet configures a mesh offline, one-shot, no attacker; NetConfArena
closes the loop on wired routers; the B5G multi-agent work adds a syntax verifier. All
assume a global view. **Watchdog/pathrater (Marti et al., MobiCom 2000)** is the closest
classical analogue and the honest comparison: it already does local, per-node detection of
a non-forwarding neighbour, and our `rules` baseline — which found the attacker in 10 s,
10 of 10 — is essentially that idea. So the contribution is **not** "LLMs detect
blackholes better"; it is a measured account of *where* an LLM controller helps (naming a
compound cause, H1) and where a deterministic layer must carry it (H3, H4). Say this
plainly; a reviewer who knows Marti will otherwise say it first.

**Limits — and keep this one explicit:** **S5 is a measurement limit, not a reasoning
limit.** The wake threshold (0.5, calibrated on the no-fault control, where 0.9 would have
woken 20 of 75 healthy observations) leaves a 30–50 % grayhole victim at 0.5–0.7 delivery,
*above* threshold, so that node may never wake. A node that is never asked cannot reason
badly. Do not report S5 as a reasoning failure.

| type | threat | what the result does **not** show | next experiment |
|---|---|---|---|
| External | simulated mesh, one topology family, one model | that this holds on hardware, or at 3B+ | real batman-adv testbed; a 7B arm |
| Construct | H5a's two definitions are different measurements | that local "isolation" equals central | both reported side by side; keep the gap visible |
| Construct | diagnosis accuracy vs a *scenario* label ≠ vs a *node* label | that per-node reasoning was scored before the oracle | oracle-based score (H6d–f) |
| Construct | the centralised arm's **local**-definition isolation times are censored observations established from **packet evidence**, not from a metric computed during the run — those runs predate the metric | that the two arms were instrumented identically | agreed independently by `time_to_isolate_s`, empty in every centralised run ever produced; 14 `rules` runs were left **unscored** rather than assumed |
| Construct | the **schema-valid rate** is scored after the fact from the prompt logs, not recorded per run | that it was measured live | one scorer over every arm's logs, which is *stronger* than A11.1's "same parser" requirement; reproduces the pilot's 198/198 independently |
| Internal | 7 crashed runs, non-random (S4/S5 agent arms) | that cells are equal-sized | reported per cell, never imputed |
| Internal | local validator cannot check connectivity | that decentralisation is safe mesh-wide | `mesh_partitioned`, reported both arms |
| Conclusion | n = 10 (and 9, 8) per cell | small effects | rank tests + A12 only; no mean headline |

**One sentence not to write:** "the agents performed well". They did one thing well and
two things badly, and the paper is stronger for saying which.
