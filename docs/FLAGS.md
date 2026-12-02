# FLAGS — problems, surprises and decisions

Newest first. Tags: **[BLOCKER]** stops work · **[DECISION NEEDED]** needs Nikith ·
**[WARNING]** risk or caveat · **[INFO]** worth knowing, no action.

---

## [CORRECTION] 2026-12-02 07:20 — "rules out overfitting" overclaims. The split is sound; the wording was not.

**Nikith asked whether the 80/20 split was by row or by seed, because a row split would
put adjacent time samples from the same run on both sides. The split is by SEED, by
design — but "rules out overfitting" was still the wrong sentence, and it is withdrawn.**

### What the checks found — the split is clean

| check | result |
|---|---|
| split unit | **by seed / whole run**, plan §6.3 rule 5, not by row |
| train seeds | 11–26 (16 seeds), **11 748** rows |
| test seeds | **27–30** (4 seeds), **2 595** rows |
| seed overlap | **none** |
| test rows sharing `(seed, scenario, node)` with a train row | **0 of 2 595** |
| test rows whose seed never appears in training | **2 595 of 2 595** |

So there is **no row-level leakage and no adjacent-time-sample leakage**: a test row's run
contributed nothing to training. The generation seeds (11–30) are also disjoint from every
evaluation seed (1–10, 1–5), so the mesh runs share no seed with the dataset either.

**This also answers Nikith's (b) directly: the "test rows whose seeds do not appear in
training" are *all* of them, so 0.927 already is that number.** No separate figure exists
to report.

### Exact duplicates exist, and they make the result slightly *worse*, not better

**17 of 2 595** test rows (0.65 %) have a byte-identical observation to some train row;
**3 of the frozen 300** do (`S5_s28_t170_n31`, `S5_s28_t190_n21`, `S5_s29_t110_n30`).
These are naturally recurring states, not a split error — the same node in the same
scenario can observe the same thing in two different runs.

They are not inflating anything. Excluding them:

| model | exact, all 300 | exact, excluding the 3 | on the 3 dupes |
|---|---|---|---|
| tuned, all | 0.9267 | **0.9327** | **1 / 3** |
| tuned, 1 000 | 0.5967 | 0.5993 | 1 / 3 |
| tuned, 200 | 0.4633 | 0.4646 | 1 / 3 |
| base control | 0.0533 | 0.0539 | 0 / 3 |

**Every model does worse on the duplicated rows than on the rest.** Leakage of this kind
cannot be what produces 0.927.

### Why the claim is still withdrawn — and this is the real limitation

Observations are **near-identical by construction**. Max token Jaccard from each frozen
test row to the nearest train row with the **same (scenario, node)** is **0.913 for
essentially every row** (median 0.913, p90 0.913, max 0.913; 295 of 300 ≥ 0.90). That
number is dominated by the **shared JSON schema** — same field names, same 16-node
topology, same scenario set, same generator — not by matching values. Token Jaccard is the
wrong instrument for leakage here, and it is reported precisely because it shows how
similar *everything* is.

**So the correct description is: `0.927` is in-distribution accuracy on unseen runs.**

- It **does** rule out **memorisation of training rows**: no test run contributed to
  training, and the duplicated rows are answered worse than average.
- It **does not** rule out **overfitting to the distribution**. Same simulator, same
  topology family, same six scenarios, same oracle, four unseen seeds. It says nothing
  about a different topology, a different mesh size, a fault type not in the set, or
  hardware.

**Wording, before → after:**

> ~~"rules out overfitting: a memoriser does not score 0.927 on rows it never saw"~~
> **"in-distribution accuracy on unseen runs (seed-disjoint split). It rules out
> memorisation of training rows, not overfitting to the distribution."**

Changed in `docs/results-discussion-cheatsheet.md`, `docs/STATUS.md` and the 06:40 entry
below. **The monotone data-size curve (0.053 → 0.463 → 0.597 → 0.927) is unaffected** — all
four models are scored on the same unseen rows, so the *comparison* between them stands
whatever the absolute number means.

### H7b: both numbers, and which one the rule uses

Reported together from now on, so the disagreement is not resolved by preference:

| | value | condition | met? |
|---|---|---|---|
| median | **0.5591 tuned vs 0.6056 untuned** | (a) median in the predicted direction | **NO** |
| Holm p | **0.857** | (b) Holm-adjusted p < 0.05 | **NO** |
| A₁₂ | **0.587**, small, favouring **tuned** | (c) A12 ≥ 0.56 or ≤ 0.44 | yes |

**The preregistration (§2) judges direction by the MEDIAN:** "(a) the median is in the
predicted direction… If (a) fails, the hypothesis is **refuted**." A₁₂ is condition (c), an
**effect-size floor**, not a direction test. So H7b is refuted by (a).

**And the verdict does not depend on that choice.** Condition (b) fails on its own, at
**Holm p = 0.857** — nowhere near 0.05. Even if direction were read from A₁₂, H7b could at
best be "not supported", never supported. **The median/A₁₂ disagreement is real and worth
stating, and it changes nothing.**

Why they disagree: the untuned arm is **bimodal** — its constant `interference` scores
~0.74 in interference-heavy S2/S6 and **exactly 0.000 in S4** (range 0–0.8049, IQR 0.707).
A rank statistic and a median read a two-humped distribution differently. *Do not* write
"tuning made diagnosis worse".

---

## [WARNING] 2026-12-02 06:55 — The upload package was being built WITHOUT H6 and H7. Three tools, one cause.

**`experiments.final_package` re-runs the whole pipeline with no arguments**, and three of
those tools had a default that covered only the main arm. Every failure was **quiet**: the
output looked complete.

| tool | its default | what that did |
|---|---|---|
| `analyze` | `results/raw/runs` | `all_hypotheses` reported **H6 and H7 "not evaluated"** instead of failing |
| `figures` | `results/raw/runs` | the model-size and H7 panels drawn from one arm |
| `schema_valid` | `logs/llm` | replaced an all-arms **138-run** rate file with **45 rows of 3B** |
| `cause_labels` | H6 arms only | written before H7 existed; described 5 of the 7 models |

**The schema-valid one is the nastiest.** Losing that file removed H6a-c and H7a from the
analysis **entirely** -- not as failures, but as comparisons that no longer existed, so H6
and H7 fell back to "not evaluated" with 3 and 1 comparisons instead of 6 and 2. **I had
run the correct command by hand twenty minutes earlier and `final_package` silently undid
it**, then built `docs/upload-final/` from the result. The packaged
`hypothesis_summary.md` said `H6 - overall verdict: not evaluated`.

**Fix: the arms are named once, in `experiments/arms.py`.** `ARM_DIRS`, `log_dir_for`,
`default_run_dirs`, `default_log_dirs` -- imported by `analyze`, `figures`,
`schema_valid` and `cause_labels`. No caller, script or person, can omit an arm now,
because there is no per-tool list left to get wrong. The H7 script's closing advice
(printing the full command) was a mitigation for this; a shared default is the fix.

**Deliberate exclusions, asserted by tests rather than left to chance:**
`results/raw/quarantine/` (runs set aside for bad provenance) and
`results/raw/pilot-local/` (the three-run harness pilot, from before the frozen model and
A12). That is why the rebuilt rate file has **135 rows, not 138** -- the pilot is correctly
out of the confirmatory file, where it had previously been counted.

**Also added to the package, because both are cited and neither was shipped:**
`cause_labels.csv` (without it the accuracy columns cannot be read -- a constant-label
model scores that label's base rate) and `training_loss.csv`.

**Verified from bare defaults**, which is the condition that matters:
`python -m experiments.final_package` alone now produces all 11 verdicts, 7 models in the
rate file, 18 artefacts. 514 tests pass.

---

## [RESULT] 2026-12-02 06:40 — H7 REFUTED on the mesh, and transformative offline. That gap is the paper's best finding.

**The matrix is complete. H7's four arms finished 06:23**, all 15/15, all with clean
provenance. Final verdicts: **H1 SUPPORTED · H2 REFUTED · H3 REFUTED · H4 SUPPORTED ·
H5 NOT SUPPORTED · H6 NOT SUPPORTED · H7 REFUTED.**

### H7 as preregistered: REFUTED

| test | tuned | untuned | U | Holm p | A₁₂ | verdict |
|---|---|---|---|---|---|---|
| H7a schema-valid rate | 1.0 | 1.0 | 112.5 | **1.0** | 0.500 | refuted |
| H7b diagnosis accuracy | 0.5591 | 0.6056 | 132.0 | 0.857 | 0.587 | refuted |

**H7a was undecidable from the start and the analyser says so itself** — it prints
`degenerate (all values tied)`. Both arms answer schema-valid on **every** call
(807/807 and 769/769). The metric was chosen when the 1.5B's 41 % invalid rate made
validity look like the discriminating axis; at 0.5B it is at ceiling. A preregistration
limitation, reported as one. **Nothing was redefined.**

**H7b is worth reading twice, because median and rank disagree.** A₁₂ = 0.587 favours the
*tuned* arm on pairwise ranks, while its median is lower. The untuned arm is bimodal —
range 0–0.8049, IQR 0.7073 — because its constant `interference` scores ~0.74 in
interference-heavy S2/S6 and exactly **0.000** in S4. The three conditions judge direction
by the median, so this is refuted; but "tuning made diagnosis worse" would be the wrong
sentence.

### Offline, on 300 held-out rows the adapter never saw: it is transformative

| model | schema-valid | cause | action kind | **exact** |
|---|---|---|---|---|
| 3B stock | 1.000 | 0.120 | 0.080 | **0.013** |
| 1.5B stock | 0.240 | 0.370 | 0.167 | 0.040 |
| 0.5B stock | 1.000 | 0.297 | 0.080 | **0.000** |
| 0.5B **base** (our quantiser, no adapter) | 1.000 | 0.310 | 0.140 | **0.053** |
| 0.5B tuned, **200** | 1.000 | 0.463 | 0.643 | **0.463** |
| 0.5B tuned, **1 000** | 1.000 | 0.597 | 0.767 | **0.597** |
| 0.5B tuned, **all** | 1.000 | **0.927** | **0.990** | **0.927** |

**Exact match goes 0.053 → 0.463 → 0.597 → 0.927, monotone in training-set size, on rows
from runs held out of training.** This is the data-size curve, answered where it can be
answered: all four models are scored on the same unseen rows, so the comparison between
them stands.

**On what the 0.927 does and does not establish — see the 07:20 correction above.** The
split is by **seed**, so no test run contributed to training and **memorisation of
training rows is ruled out**. But the observations are near-identical by construction
(same simulator, topology, scenarios and oracle), so this is **in-distribution accuracy on
unseen runs** and *not* proof against overfitting to the distribution. The tuned 0.5B beats the **3B** by 0.927 to 0.013 —
A11.4's "0.5B-tuned matches untuned 3B" is exploratory, and it does not merely match.

### The finding: offline skill did not transfer to mesh control

**A model that answers the diagnosis task almost perfectly on held-out rows (0.927 exact)
produced no improvement on the simulated mesh (H7 refuted).** The two tasks are not the
same task, and this project can now say so with both numbers measured on the same model:

- the offline rows are single, complete observations scored against the oracle;
- the mesh scores only the nodes the **wake trigger** chose to diagnose, under live
  observations, and then has to *act*.

That is a result about benchmark-versus-control evaluation, not about Qwen. It is the
strongest argument in the paper for not reporting dataset accuracy as if it were control
performance — and we have the rare position of having measured both.

### What the pipeline-base control overturned — I had this wrong at 02:20

| arm | false accusations | mesh partitioned |
|---|---|---|
| stock 0.5B | **62** | **0 / 15** |
| **base** (our quantiser, **no adapter**) | 21 | **15 / 15** |
| tuned 200 | **0** | 15 / 15 |
| tuned 1000 | **0** | 15 / 15 |
| tuned all | **0** | **10 / 15** |

At 02:20 I wrote that the tuned arm partitioned "10 of 15 against 0 of 15 untuned", and
called `set_channel` partitioning a new failure mode of the fine-tuning. **That
attribution was wrong.** The **base control partitions 15/15 with no adapter at all**, and
the tuned-all arm partitions **less** than its own control. The partitioning belongs to
the **quantisation pipeline**, not to the tuning.

**This is precisely why the control exists**, and it is the clearest payoff of refusing to
run H7 without it. The same control also carries the collapse story: breaking the
single-label collapse is partly the pipeline (stock 1 distinct cause → base 2) and mostly
the adapter (→ **5 causes**, all of them, in roughly the oracle's proportions).

**And what the tuning does unambiguously own: false accusations go to zero.** 62 → 0 in
all three tuned arms, against 21 for the base control. The one thing every other model in
this project does badly — blaming honest nodes — the tuning eliminates.

### Cause distributions, all seven models

| model | distinct | mix |
|---|---|---|
| `mesh-qwen3b:v1` | 1 | `blackhole` 100 % |
| `mesh-qwen05b:v1` | 1 | `interference` 100 % |
| `mesh-qwen15b:v1` | 2 | `healthy` 59 %, `blackhole` 41 % |
| `mesh-qwen05b-base:v1` | 2 | `interference` 73 %, `blackhole` 27 % |
| `mesh-qwen05b-200:v1` | 3 | `grayhole` 68 %, `healthy` 20 %, `interference` 12 % |
| `mesh-qwen05b-1000:v1` | 3 | `healthy` 83 %, `interference` 10 %, `grayhole` 7 % |
| **`mesh-qwen05b-tuned:v1`** | **5** | `interference` 44 %, `healthy` 27 %, `blackhole` 16 %, `grayhole` 13 %, `mobility` 1 % |

Schema-valid across every arm: 1000 **1.0000**, base **1.0000**, tuned **1.0000**, stock
0.5B **1.0000**, 200 **0.9885**, 3B **0.9973**, 1.5B **0.4104**.

---

## [SUPERSEDED 06:40] 2026-12-02 02:20 — H7 arm 1 is in. Preliminary, and the pooled number is the misleading one.

> **Partly wrong, corrected by the 06:40 entry above.** The partition claim here ("10 of 15 tuned against 0 of 15 untuned", blamed on the tuning) misattributes the cause: the **pipeline-base control partitions 15/15 with no adapter**, so the partitioning belongs to the quantisation pipeline and the tuned arm partitions *less* than its own control. The cause-coherence and false-accusation findings here stand and are confirmed across all three tuned arms.

**Not a verdict.** One arm against one arm, no Holm correction, no A₁₂, and **the
pipeline-base control is still running** — we already know our quantiser changes behaviour
(the pre-flight showed `mesh-qwen05b-base:v1` answering differently from
`mesh-qwen05b:v1`), so part of any gap below may not be the tuning. The verdict comes from
`experiments.analyze` once all four arms exist. Everything here is descriptive.

Arm 1: `h7-tuned-05b`, 15/15, 0 failed, 41 min, **all 15 rows `env_git_dirty=False` at
commit `59bc7a23`**.

### The finding: fine-tuning broke the constant-function collapse

| | untuned `mesh-qwen05b:v1` | tuned `mesh-qwen05b-tuned:v1` |
|---|---|---|
| answers | 769 | 807 |
| **distinct causes** | **1** | **5** |
| cause mix | `interference` **100 %** | `interference` 44 %, `healthy` 27 %, `blackhole` 16 %, `grayhole` 13 %, `mobility` 1 % |

Every other model in this project collapses onto one label — the 3B said `blackhole`
2365/2365, the untuned 0.5B `interference` 769/769. **The tuned 0.5B is the first model
here that uses the whole label set**, and in roughly the oracle's proportions.

### The stronger result, which is about actions rather than causes

The untuned model's action **contradicted its own diagnosis on every single call**:

| | untuned | tuned |
|---|---|---|
| `interference` → `set_channel` | **0** | **355 / 355** |
| `interference` → `blacklist_neighbor` | **769 / 769** | 0 |
| `healthy` → `no_action` | 0 | 214 |
| total `blacklist_neighbor` | **769** | **19** |
| **false accusations** | **62** (median 4/run) | **0 in all 15 runs** |

It diagnosed a channel problem and then blacklisted a neighbour, 769 times out of 769.
**The tuning taught cause→action coherence**, and that — not the accuracy column — is the
clearest thing it bought. `interference → set_channel` is 355 for 355.

### Why the pooled accuracy column says the opposite, and is wrong to

Pooled `local_diagnosis_accuracy` is **lower** for the tuned model: median **0.5591 vs
0.6056**. Per scenario:

| | S2 | **S4** | S6 |
|---|---|---|---|
| untuned | 0.7442 | **0.0000** | 0.6056 |
| tuned | 0.4237 | **1.0000** | 0.5591 |

**This is the H6 base-rate artefact again, pointing the other way.** The untuned model's
S2 and S6 scores are the prevalence of `interference` in interference-heavy scenarios, not
diagnosis — it cannot score anything else, because it says nothing else. **S4 is the one
cell where its fixed label is certainly wrong, and there it goes from 0.000 to 1.000.**
Report S4 beside the pooled median or the pooled median alone will read as "tuning made
diagnosis worse".

### Two things that are NOT improvements, and must travel with the above

- **The mesh partitioned in 10 of 15 tuned runs, against 0 of 15 untuned.** With only 19
  blacklist actions and zero false accusations, these partitions are **not** caused by
  blacklisting — they come from `set_channel`. Moving a node to another channel can cut it
  from neighbours still on the old one. **That is a new failure mode**, distinct from the
  3B's blacklist-everything, and it is the decentralised echo of H4 once more: the local
  validator reported **0 unsafe changes applied** in those same runs, because it can only
  ask whether *it* keeps a route.
- **It names the blackhole and then does nothing about it.** `blackhole → no_action` in
  **118 of 129** cases, `blackhole → blacklist_neighbor` in only 11. So S4 diagnosis is
  perfect while the remedy is usually absent — **the opposite failure from the 3B, which
  acted on everything.** Naming is not acting, which is exactly the H1/H3 gap restated at
  0.5B scale.

### A structural problem with H7 itself, worth knowing before the analysis runs

**H7a cannot be supported.** Its metric is the schema-valid answer rate, and the untuned
0.5B is already at **1.0000 (769/769)**; the tuned arm is **1.0000 (807/807)**. There is
no direction to detect — the baseline is at ceiling. Under A11.4's rule ("supported only if
both meet the three conditions"), **H7 cannot come out "supported" whatever H7b does**, and
the most it can reach is "not supported" with H7b carrying the signal.

**This is a preregistration limitation, not a result, and it must be reported as one.**
The metric was chosen when the 1.5B's 41 % invalid rate made validity look like the
discriminating axis; at 0.5B it is saturated. No metric is being changed after seeing data
— H7a will be computed and reported exactly as written, and the ceiling named.

---

## [CORRECTION] 2026-12-02 01:45 — I was wrong: the loss curve IS in the committed notebook

**The 01:20 entry claimed the notebook did not contain the loss numbers and that their
provenance was Nikith's reading of the live Kaggle UI. Both halves of that were wrong.**
The full curve was in the file the whole time. Nikith caught it.

**Where it actually is.** The HuggingFace Trainer in a notebook renders its log history
through IPython `display()`, so each table is stored as **HTML**, under
`outputs[].data["text/html"]`. I searched the cell stream text and `data["text/plain"]`,
found nothing, and concluded the data was absent — a search of the wrong field, reported
as a property of the file. The giveaway I had already seen and misread: cell 2 holds
**240 `<td>` cells**, which is exactly 120 rows × 2 columns.

**Now extracted, and reproducible rather than transcribed:**

```
python -m experiments.lora_loss     ->  results/raw/lora/training_loss.csv
```

| adapter | points | steps | first | last | min |
|---|---|---|---|---|---|
| `adapter_200` | 1 | 36 | **0.2571** (20) | 0.2571 (20) | 0.2571 |
| `adapter_1000` | 9 | 186 | **0.3037** (20) | **0.0433** (180) | 0.0416 |
| `adapter_all` | 110 | 2202 | **0.6084** (20) | **0.0067** (2200) | 0.0043 |

Every figure Nikith quoted is confirmed exactly: 0.6084 → 0.0541 (100) → 0.0146 (500) →
0.0100 (900), and the last 20 points mean **0.00677** — his "~0.007". **The committed file
is byte-identical to the one he sent** (sha256 `eea9f649d705c345…`), so there is no
question of two versions.

**What the full curve adds that the anchors hid.**

- **The fall is almost entirely in the first 40 steps**: 0.6084 → 0.0733, an 88 % drop
  inside the first two logged points. Everything after step 100 is refinement.
- **It is not monotone.** Minimum **0.0043 at step 2000**, against 0.0067 at step 2200 —
  a noisy plateau, not a smooth descent. Worth saying plainly rather than writing "fell to
  0.007" as though it settled there.
- **`adapter_1000` plateaus at 0.043 against `adapter_all`'s 0.007 — and this is NOT
  evidence that more data helps.** It is training fit, nothing more: `adapter_all` ran
  **2202 optimiser steps against 186, roughly 12× as many**, over more data, so it fits
  its own training split more tightly by construction. Comparing two training losses at
  different step counts says nothing about generalisation. **The data-size curve is
  answered only by held-out performance** — the frozen offline subset and the H7 runs.
  (An earlier version of this entry called the gap a "data-size signal". It is not one.)

**The conclusion does not change, and that is worth stating so the correction is not
mistaken for a reversal:** loss fell from the first logged step, so the completion-only
collator did not mask everything and **training was effective**; a final ~0.007 is a
near-perfect training fit, so **overfitting must still be named** if H7 is negative. What
changes is only that this now rests on a committed artefact anyone can re-derive, which is
strictly better than resting on a person's recollection.

**The lesson, and it is the same one as three times earlier tonight.** "I searched and
found nothing" is a claim about *my search*, not about the file. In both cases — this and
the pwsh-7-versus-5.1 stderr failures — the check was run in the wrong place and its
silence was read as evidence. `experiments/lora_loss.py` therefore asserts the numbers are
reachable from HTML output **and not from `text/plain`**, so the specific wrong search is
now a failing test rather than a plausible conclusion. 8 tests.

---

## [WARNING] 2026-12-02 01:35 — H7 was restarted twice for provenance. 4 runs quarantined, 0 results changed.

**What happened, in one line:** three launches of H7 stamped `env_git_dirty=True` on their
rows, so the arm was restarted until it recorded a commit hash — and the re-run then
**reproduced the discarded numbers exactly**, which is what makes the restart a provenance
correction rather than a change of result.

| attempt | launched | runs completed | provenance | why it was abandoned |
|---|---|---|---|---|
| 1 | 01:11, by hand | 3 | dirty, `d715fc10` | manual launch skips the pre-arm commit |
| 2 | 01:24, by the task | 1 | dirty, `d2618b0` | the pre-arm commit **cannot clean a script** |
| 3 | 01:30, by hand | running | **clean, `59bc7a23`** | — |

All four runs are in `results/raw/quarantine/`, each with a README. **Nothing was deleted
and nothing is counted** — no analysis reads that directory.

**The part I got wrong, and it is the interesting part.** After attempt 1 I added
`Invoke-PreArmCommit` to the chain and believed that fixed it. It did not. **That commit is
scoped to `results` and `logs/runs` on purpose** — it must never sweep up work in progress
— **so it cannot clean a modified script**, which is exactly what was dirty. A commit that
cannot clean the thing making the tree dirty is not a fix, and attempt 2 recorded
`env_git_dirty=True` through a pre-arm commit that ran perfectly.

**So the gate is now a refusal.** After its own pre-arm commit, anything still uncommitted
is by construction *code*, and code in flight during a confirmatory run is precisely what
must not happen. `build_and_run_h7.ps1` logs what is dirty and **exits rather than
producing 15 unattributable runs**. It costs nothing — the Scheduled Task retries every ten
minutes and the arm starts by itself once the tree is clean. Verified against the dirty
tree, including that it releases the lock so the next firing is not blocked.

**The deeper defect attempt 2 exposed, which would have hit 45 of the 60 rows anyway.** The
chain runs all four arms in **one** invocation, and `git_state()` is read **once per
`experiments.run` process**. Arm 1's own untracked CSVs dirty the tree for arm 2. So even a
perfectly clean start would have left arms 2–4 unattributable. The commit now runs **inside
the arm loop**, before the runner, not once at the top.

### The determinism check, which is the point of all this

All three quarantined seeds have now been re-run clean. Against their quarantined copies,
55 metric columns each, `env_*` excluded:

| run | identical | differing |
|---|---|---|
| `4x4_grid_S2_agents_local_seed01` | 54/55 | `decision_latency_s` |
| `4x4_grid_S2_agents_local_seed03` | 54/55 | `decision_latency_s` |
| `4x4_grid_S4_agents_local_seed05` | 54/55 | `decision_latency_s` |
| **total** | **162 of 165** | — |

`pdr` 0.7405 / 0.7745 / 0.9237, `local_diagnosis_accuracy` 0.6667 / 0.6667 / 0.4,
`actions_applied` 32 / 34 / 2, and every recovery, isolation, false-accusation and
partition column — **byte-identical in all three**.

The only differing column, in each case, is **`decision_latency_s`**: wall-clock latency, a
**cost metric under preregistration §3**, reported descriptively per arm and **used in no
hypothesis verdict**. It is also expected to move — it measures how long the laptop took,
and attempt 1 ran with the test suite and git beside it.

**Three runs of compute lost, and 162 of 165 measurements reproduced exactly. No result
changed.**

### Two more defects of the same family, found in the same pass

- **`git status` was read without guarding stderr, in BOTH scripts.** It writes
  `LF will be replaced by CRLF` to stderr, and under PowerShell 5.1 with
  `ErrorActionPreference = 'Stop'` that is a terminating error. It is what made the
  watchdog log **`pre-arm commit failed`** at 01:24 — over a line-ending notice. **This had
  been live for every H5 and H6 arm**; it never fired only because those trees happened to
  be clean. A protection that silently does nothing is worse than none, because it is
  trusted.
- **The batch log was UTF-16LE**, because `*> file` under 5.1 writes UTF-16. The first
  attempt's log read `1 5   r u n s` and could not be grepped. It streams through
  `Out-File -Encoding utf8` now — *streams*, not collects, or a 40-minute arm writes
  nothing until it ends and an arm cannot be watched advancing.

**The pattern worth naming, because it is three for three tonight:** every one of these —
the `ollama create` death, the skipped pre-arm commit, the unreadable log — is Windows
PowerShell 5.1 treating a native command's stderr or encoding differently from pwsh 7. The
scripts are *run* by 5.1 via the Scheduled Task and were *tested* in pwsh 7. **Anything
new in `scripts/` must be exercised under `powershell.exe`, not just this session's
shell.**

---

## [DECIDED] 2026-12-02 01:20 — Training loss recorded. "Broken training run" is ruled out; overfitting is not.

**The 00:50 [DECISION NEEDED] is closed.** Nikith recovered the loss curve from the Kaggle
Version #4 notebook (cell 3, `logging_steps=20`):

| adapter | steps | loss, first logged → last |
|---|---|---|
| `adapter_200` | **36** | **0.257** at step 20 — the only logged point |
| `adapter_1000` | **186** | **0.304** (step 20) → **0.043** (step 180) |
| `adapter_all` | **2202**, 3 h 57 m | **0.608** (step 20) → 0.054 (100) → 0.0146 (500) → 0.0100 (900) → **~0.007** (2000–2200) |

**What this settles.** Loss fell from the **first** logged step, so the completion-only
collator did not mask everything and training was effective. The initial ~0.6 rather than
the guide's "≥ 2" is expected: the loss covers only the ~21-token JSON answer, not the
prompt. **If H7 comes out negative, "the training run was broken" is no longer available
as an explanation.**

**What it does NOT settle, and this now has to be said out loud in the paper.** A final
training loss of **~0.007** is a near-perfect fit on the training split. That is as
consistent with **memorisation** as with learning. Whether it generalises is answered by
the frozen offline subset and the H7 runs — **not by the loss**. If H7 is negative,
**overfitting must be named as a live explanation**, not waved at.

**The thing that makes that caveat testable rather than rhetorical, checked rather than
assumed.** The notebook reports `14343 examples, 11748 in the training split`;
`offline_subset_v1.json` records `test_rows_total: 2595`. **11748 + 2595 = 14343 exactly**,
so the 300 offline rows are drawn from rows the adapter never saw. The offline table is a
real held-out test, and it is the instrument that can distinguish memorisation from
learning.

**CORRECTED 01:45 — the loss numbers ARE in the committed notebook, and the provenance is
the file, not a reading of a browser.** The claim previously written here, that the
notebook did not contain them, was **wrong**. See the correction entry at the top of this
file. The full curve is extracted to
**`results/raw/lora/training_loss.csv`** — 120 logged points over the three adapters —
regenerable with:

```
python -m experiments.lora_loss
```

It reads `results/raw/lora/notebook9354c75990__2_.ipynb` (sha256 `eea9f649d705c345…`,
497,197 B), which is **byte-identical** to the file Nikith sent. Every figure quoted above
is confirmed against it exactly, including `adapter_all` 0.6084 (step 20) → 0.0541 (100) →
0.0146 (500) → 0.0100 (900) → 0.0067 (2200).

**What the full curve adds, which the quoted anchors hide.** The fall is almost entirely in
the **first 40 steps** (0.6084 → 0.0733, an 88 % drop), after which it is a long, noisy
plateau — **not monotone**, minimum 0.0043 at step 2000 against 0.0067 at the end, mean
0.0068 over the last 20 points.

**What it does NOT add, and must not be read as adding.** `adapter_1000` plateaus at 0.043
against `adapter_all`'s 0.007, and **that gap is training fit, not a data-size result.**
`adapter_all` ran **2202 optimiser steps against 186 — about 12× as many** — over more
data, so it fits its own training split more tightly by construction. Two training losses
measured at different step counts cannot be compared as evidence about generalisation.
**The data-size curve is answered only by held-out performance:** the frozen offline subset
and the H7 runs, and nothing in this file.

**The step counts are also derivable from the notebook's own hyperparameters**, which is a
second, independent check on the mapping from table to adapter:

```
per_device_train_batch_size=2  x  gradient_accumulation_steps=8  =  effective batch 16
num_train_epochs=3   max_seq_length=1024   learning_rate=2e-4   logging_steps=20

floor(11748/16) x 3 = 2202   <- adapter_all      matches
floor( 1000/16) x 3 =  186   <- adapter_1000     matches
floor(  200/16) x 3 =   36   <- adapter_200      matches
```

`logging_steps=20` against 36 total steps is also exactly why `adapter_200` has **one**
logged point. `experiments/lora_loss.py` uses these counts to decide which HTML table
belongs to which adapter — **by row count, never by position** — and refuses rather than
guesses if a table matches none of them, so the mapping cannot silently shift.

**What the notebook is still good for**, and why it is committed anyway: the full training
recipe, the library versions it actually ran on (`trl 0.11.4 | transformers 4.46.3 |
peft 0.13.2`, `dtype: torch.float16`), the `DataCollatorForCompletionOnlyLM` setup, the
"signatures OK" preflight, and the complete GGUF export and quantisation log for all four
merged models.

**One small gap, recorded rather than papered over:** the notebook prints no dataset
SHA-256, so the link from it to our exact `dataset_v1.jsonl`
(`862179fd063bf18d…`) rests on the example counts agreeing (14343 / 11748), not on a hash.

**For next time, not actionable now:** export `trainer_state.json` beside the adapters, or
print the log history as plain text. Either would have made this verifiable from the file
instead of from a person's reading of a browser. Re-running to get it would cost four GPU
hours and change nothing about the result, so it is not worth doing.

---

## [WARNING] 2026-12-02 01:15 — H7 died silently, twice, for a reason no reasonable check would have caught

**This is the most serious thing found tonight, and it invalidates the confidence I
expressed an hour earlier that H7 was "chained and ready".** It was chained. It was not
runnable.

**What happened.** H7 launched at **01:00**, logged `building mesh-qwen05b-tuned:v1`, and
**vanished** — no error, no model created, no further log line. The Scheduled Task fired
at 01:04, correctly found a stale lock, correctly cleared it, relaunched, and **died at
the identical point**. Two for two.

**Why.** `powershell.exe` is **Windows PowerShell 5.1**, and 5.1 converts a native
command's stderr into *error records*. With `$ErrorActionPreference = 'Stop'` at the top
of the script, the **first** such line is a **terminating** error. `ollama create` writes
its progress to stderr. So this line killed the script:

```powershell
& ollama create $arm.Model -f $modelfile 2>&1 | Select-Object -Last 1
```

Proven, not guessed:

```
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; try { & cmd /c 'echo x 1>&2' 2>&1 | Out-Null; 'no error' } catch { 'TERMINATING: ' + $_.FullyQualifiedErrorId }"
  -> TERMINATING: NativeCommandError
```

**The part worth remembering: both obvious checks say the script is fine.**

| check | verdict | why it is blind |
|---|---|---|
| run it in this session's shell | **passes** | that shell is **pwsh 7**, which does not convert native stderr |
| `-WhatIf` dry run | **passes** | `-WhatIf` never executes `ollama create` at all |
| `ollama create` by hand | **passes** | run with `ErrorActionPreference = 'Continue'` |

I had done the second and third of those and reported H7 ready on the strength of them.
**Neither can detect this.** Only running the real script under 5.1 can.

**Every external call in the script had the same defect** — `model_digests`,
`tuning_smoke`, `schema_valid`, `offline_eval`, all of them — so the chain would have died
at whichever one it reached first. It was never going to complete unattended.

**The fix.** One `Invoke-Native` wrapper that every external call goes through. It demotes
stderr to ordinary output **for the duration of the call only**, restores the preference in
a `finally` (otherwise one native call silently disarms every later cmdlet), judges failure
**by exit code alone**, and **logs rather than throws** — one failed arm must not take the
other three with it. Verified by running the real script under 5.1: all four models built,
digests captured, pre-flight ran, first arm running.

**Pinned by 11 tests**, including one that feeds the detector the exact offending line and
requires it to fail. They are text assertions, deliberately: the behaviour needs 5.1,
Ollama and four 379 MB files, so a text invariant is the only thing that can run in CI.

---

## [INFO] 2026-12-02 01:12 — The pre-flight answer: tuning DID reach the output. And the base control earned its place.

All five models answer the frozen A12 prompt **differently**:

| model | answer |
|---|---|
| `mesh-qwen05b:v1` (stock Ollama build) | `Network congestion` |
| `mesh-qwen05b-base:v1` (our pipeline, no adapter) | `Network connectivity issue` |
| `mesh-qwen05b-200:v1` | `Network connectivity error` |
| `mesh-qwen05b-1000:v1` | `No connectivity.` |
| `mesh-qwen05b-tuned:v1` (all examples) | `Inadequate connectivity or signal interference.` |

**The tuned model differs from the pipeline-base control, so the tuning reached the
output.** That is the strongest statement available without the loss curve, and it still
does not cover a loss that fell on the wrong tokens — see the 00:50 entry.

**The unplanned finding, and it justifies a control I might have been tempted to cut.**
`mesh-qwen05b:v1` and `mesh-qwen05b-base:v1` are **the same weights** — the stock Ollama
0.5B, and the same base carried through our merge-and-requantise pipeline with **no
adapter**. They answer **differently**. So our quantisation pipeline is *not*
byte-equivalent to Ollama's, and a sceptic really could have attributed an H7 difference
to the quantiser rather than the tuning. **The pipeline-base arm is not bureaucracy; it is
load-bearing.** This is also why `build_and_run_h7.ps1` refuses to start without it.

---

## [BLOCKER-RESOLVED] 2026-12-02 00:55 — C: hit ZERO bytes free. Nothing was deleted.

Mid-session every command started failing: **C: had 0 MB free** of 175 GB. It stopped a
`grep` outright and could have corrupted a result file being written.

**Nothing was deleted, and nothing of yours was touched.** The fix was a *move*:

- **D: has 114 GB free and E: has 147 GB.** `OLLAMA_MODELS` is already `D:\ollama\models`,
  so `ollama create`'s 1.6 GB of model imports were never going to land on C: anyway.
- The four `.gguf` files (**1.6 GB**) were on the Desktop, which *is* C:. They moved to
  **`D:\mesh-gguf\`**. All four md5s verified identical after the move.
- C: went from **0 MB** to **1.5 GB** free, and later to 6.7 GB as Windows reclaimed more.

`mesh_watchdog.ps1` now **searches** for the files (`Resolve-GgufDir`) instead of assuming
the Desktop, so the Scheduled Task finds them on D: and a fresh export dropped on the
Desktop still works. `-Status` confirms: `H7 -- needs the .gguf files in D:\mesh-gguf`.

**For you, not for me to act on:** the biggest consumer on C: is
`AppData\Local\Docker` at **11.6 GB**, with `AppData\Local\Programs` at 6.1 GB. If you
want headroom back, `docker system prune` is the obvious candidate — **but that is your
data and your call, so I left it alone.** Repo integrity re-checked after the event:
`git fsck` clean, offline CSV still 900 rows, no half-written result file.

---

## [ANSWERED 01:20] 2026-12-02 00:50 — I could not check the training loss. Here is what I checked instead, and what it does not cover.

> **Closed by the 01:20 entry above:** Nikith supplied the curve. `adapter_all` fell 0.608 -> ~0.007 over 2202 steps, so failure mode 3 below ("loss fell on the wrong tokens") is ruled out. Overfitting is not.

**You asked me to confirm in the Kaggle notebook output that the loss decreased for
`adapter_all` before H7 runs. I cannot: the notebook output is not on this machine.**
Only the four `.gguf` files were downloaded — no `trainer_state.json`, no log, no
notebook export — and the notebook itself needs your Kaggle login. **This is an action
only you can do**, so by your own rule I did not stop on it. I ran the strongest local
substitute and started H7.

**Three different failure modes, and they need different evidence. Only one is now ruled
out.**

| | failure mode | evidence | state |
|---|---|---|---|
| 1 | no adapter applied, or all-zero weights | four distinct SHA-256 digests | **ruled out** |
| 2 | weights changed, behaviour did not | fixed-prompt answers differ, base vs tuned | checked at H7 start |
| 3 | **loss fell on the wrong tokens** | H7's schema-valid rate; offline eval | **not ruled out** |

**Why the digests settle (1).** Q4_K_M quantisation is deterministic, so merging an
all-zero adapter into the base and re-quantising would reproduce the base file **byte for
byte**. The four files are 397,807,744 B each — equal size is expected, same architecture
and same quantisation — but their digests are four distinct values:

```
mesh-qwen05b-base-q4km.gguf   075ee6c70778e98b…
mesh-qwen05b-200-q4km.gguf    32fd8678aa257222…
mesh-qwen05b-1000-q4km.gguf   e8ccc421c8a4b221…
mesh-qwen05b-all-q4km.gguf    a1c4fec004588bbf…
```

So the merge happened and the adapters are non-zero. **That is less than the loss curve
would have told you**, and I am not going to write it up as though it were the same thing.

**What (3) means for the paper, and why it is a [DECISION NEEDED] rather than an [INFO].**
A masking bug that supervised the prompt instead of the completion drives loss towards
zero, changes the weights, and changes the answers — it would pass every check I can run
here and look healthy. If H7 comes out **negative**, there are then two explanations the
data cannot separate: tuning a 0.5B genuinely does not fix credit assignment, or the
training run was broken. **Those are very different sentences in a paper.** Please open
the notebook and tell me the loss curve for `adapter_all` — first and last logged loss is
enough. If it decreased, the negative result stands on its own; if it is flat or near
zero, H7 is uninterpretable and must be reported as such.

**New: `experiments/tuning_smoke.py`**, run by `build_and_run_h7.ps1` between building
the models and launching the arms. It prints the digests, sends every arm the frozen
A12 prompt, and flags a tuned answer that is byte-identical to the pipeline-base
control's. It **gates nothing** — a preregistered arm is never abandoned on a
one-prompt diagnostic — and it defines no metric. 8 tests, the import-guard one checked
to fail without the fix.

**One real bug found on the way.** `experiments/verify_models.py` had no
`if __name__ == "__main__"` guard, so `from experiments.verify_models import call`
executed its CLI against the importing program's `sys.argv`. It was not inert: the import
**ran `capture()` against all four A12 models**, made four LLM calls, and then crashed
trying to open `C:/Users/Nicky/Desktop` as JSON. Guarded now; running the file is
unchanged, including `python -I verify_models.py` as the GPU guide spells it.

---

## [INFO] 2026-12-02 00:40 — H7 now runs without me. It is stage 5 of the same Scheduled Task.

**H7 could only ever have been started by hand**, which is the thing you asked me to make
sure was not true. `logs/matrix_complete.marker` was written at 22:44, and the watchdog's
very first line is `if (Test-Path $doneMarker) { exit 0 }` — so every firing since has
exited immediately. The queue had no H7 stage to reach.

**It has one now**, with a marker of its own: `logs/h7_complete.marker`. The matrix marker
keeps meaning "H5 and H6 are done" and is **not** rewritten, because it is a dated record
of when that happened. `-Status` prints the new stage and currently ends with
`next arm: H7 (incomplete)`.

**Two paths can now launch H7 — me, and the Scheduled Task — so it needed three guards:**

- **`Test-OfflineBusy`.** `experiments.offline_eval` holds Ollama for ~20 min per model
  but is **not** an `experiments.run`, so `Test-RunnerBusy` was blind to it. Without this
  the watchdog would have launched H7 beside the running baseline and halved the
  throughput of both — exactly the competition you said to avoid. Verified live: the
  guard refused with `pid 32180`.
- **`Test-H7Busy`.** The chain's first minutes are `ollama create`, with **no python
  process alive at all**, so a firing ten minutes in would have started a second copy.
- **A PID lock inside `build_and_run_h7.ps1`.** The authority has to be there, because the
  watchdog cannot see a copy that is *about to* exist. A PID tested for liveness is also
  unambiguous where a command-line match is not: matching on the command line
  misidentifies the script's **own parent shell** as a competitor. A crash leaves a stale
  lock, which the next run clears — a crash cannot wedge H7.

**One thing this fixed that I had not been looking for.** The pre-arm commit is now
`Invoke-PreArmCommit` and runs before H7 too. Without it H7's 60 rows would have recorded
`env_git_dirty=True`: `git_state()` is read once per process, and the offline baseline's
CSV was still uncommitted. Every arm so far got this protection; H7 would not have.

---

## [INFO] 2026-12-02 00:45 — The 7 incomplete runs, named. All one bug, and the validator could not have stopped it.

You asked which arm, scenario, seed and why. All 7 are the **same** exception —
`KeyError: unknown node id` raised inside `src/agents/pipeline.py` at
`self.planner.plan(...)`.

| run | arm | scenario | seed | the target the model asked for |
|---|---|---|---|---|
| `4x4_grid_S4_agents_no_validator_seed01` | no_validator | S4 | 1 | `n11,n12,n13,n21,n22,n23,n31,n32,n33` |
| `4x4_grid_S4_agents_no_validator_seed06` | no_validator | S4 | 6 | `n11,n12,…,n33` |
| `4x4_grid_S4_agents_no_validator_seed07` | no_validator | S4 | 7 | `n11,n12,…,n33` |
| `4x4_grid_S6_agents_no_validator_seed03` | no_validator | S6 | 3 | `n13,n20,n21,n22,n23,n30,n31,n32,n33` |
| `4x4_grid_S4_agents_seed06` | **agents** | S4 | 6 | `n11,n12,…,n33` |
| `4x4_grid_S5_agents_seed05` | **agents** | S5 | 5 | `n11,n12,…,n33` |
| `4x4_grid_S5_agents_seed07` | **agents** | S5 | 7 | **`1`** |

**By arm:** `agents_no_validator` 4 (S4 ×3, S6 ×1) · `agents` 3 (S4 ×1, S5 ×2). That is
exactly why `agents` S4 = 9 and S5 = 8 in every table.

**Why.** In six of the seven the 3B tried to blacklist **nine nodes at once by
comma-joining their ids into the single `target` field** — a 9-node string where a node id
belongs. In the seventh it emitted the bare string `1` instead of a node id. The action
*target* was never checked against the node set before use, so the `KeyError` escaped the
planner and killed the run.

**The detail worth a sentence in the paper: three of them are in the arm that HAS the
validator.** The crash happens **inside the planner**, before the validator is ever
consulted — `pipeline.py:65` on the first plan, `pipeline.py:73` on the re-plan after a
rejection. So a deterministic safety layer placed after planning cannot protect against a
malformed target; it only sees plans that were well formed enough to construct. This is
the same gap as H4, one stage earlier, and it is an argument for validating the action
*target* at parse time rather than at apply time.

**Still reported, not re-run**, and the `src/` fix stays deferred — as decided, because
changing the planner would change the arms that produced every other number.

---

## [WARNING] 2026-12-01 23:05 — H5 was pooling all three models. Caught, fixed, pinned.

**This is the most serious thing found today, and it only existed for about twenty
minutes — between the 1.5B arm finishing and the first full-matrix analysis.**

`hypothesis_h5()` selected rows by `controller="agents_local"` and nothing else. That was
harmless while only the 3B arm existed. The moment all three arm directories were analysed
in one pass — which is exactly what H6 requires — the 0.5B and 1.5B rows, which share that
controller, entered **H5's own cells**. H5b's S2/S4/S6 cells each gained 10 rows from two
models that answer with a constant.

**It changed a verdict.** H5b went from `2 not supported / 3 refuted` to
`1 not supported / 4 refuted`. A preregistered comparison moved because of rows that
A11.2 excludes by name:

> "H5 runs on the identical frozen model, `mesh-qwen3b:v1`. … If the local arm used a
> smaller model, H5 would confound *architecture* with *model size* and could answer
> neither question."

**The fix enforces the preregistration; it does not change it.** The RunSet is narrowed
once at the top of `hypothesis_h5`, not passed as `model=` to each of twelve selections,
where a single omission would silently pool the arms again.

**How it is proven, rather than asserted.** H5's verdicts are now identical with and
without the H6 arms loaded, and `fig_decentralised.png` is **byte-identical** between the
two (same md5). `figure_decentralised` needed the same narrowing for the same reason —
`fig_model_size` requires the other arms to be loaded, so the H5 figure would otherwise
have drawn three models into bars captioned H5.

**Test:** `test_h5_ignores_rows_from_other_models_because_a11_2_fixes_the_model`, checked
to fail when the filter is removed.

---

## [WARNING] 2026-12-01 22:55 — 7 incomplete runs were being reported as 21

`load_manifest` fell back to `path.parent/manifest.jsonl` when a run directory had no
manifest inside it. An `--out` arm directory never does — the runner writes
`<name>_manifest.jsonl` *beside* it — so all three arms resolved to the **main** manifest,
it was loaded three times, and its 7 crashed runs were counted three times.

De-duplicating on `run_id` cannot fix this: the manifest records **no model**, so the same
`run_id` legitimately exists once per arm. The fix is to resolve each arm to its own file
and load each distinct file once. Reported count is back to **7**, matching
`results/raw/manifest.jsonl` exactly. `incomplete.csv` had each of the 7 listed three
times; it is now correct.

**Test:** `test_each_arm_resolves_its_own_manifest_instead_of_the_main_one`.

---

## [INFO] 2026-12-01 22:50 — The result you flagged first: S4 diagnosis accuracy is NOT zero

You said to investigate the scoring before anything else if S4's
`local_diagnosis_accuracy` came out 0 where the oracle says blackhole. Over the full 10
runs it is **median 0.297, range 0.111–1.000**. The metric scores a correct answer. The
`0.000` in S1, S2, S3, S5 and S6 is arithmetic: `blackhole` is the only cause the 3B ever
emits, and those scenarios' oracle never says `blackhole`.

**No scoring code was changed, and none needed to be.**

---

## [INFO] 2026-12-01 22:50 — 70 run CSVs but only 45 prompt logs. Not data loss.

The local agents are **event-triggered**. The wake trigger never fired in **N0 (0 of 10
runs, 0 LLM calls)** and fired in only **2 of 10 S1** and **3 of 10 S3** runs. 0 + 2 + 10 +
3 + 10 + 10 + 10 = **45**, exactly the number of prompt-log files. Nothing is missing.

Two consequences for the paper: diagnosis accuracy is **undefined** in N0, not zero; and
S1/S3 partly measure the trigger rather than the diagnosis, which `src/meshsim/scenarios.py`
already documented as a known limitation before any data existed.

---

## [WARNING] 2026-12-01 22:45 — H6's accuracy panel invites a conclusion that is false

The H6 secondary metric shows local diagnosis accuracy **rising as the model gets
smaller**: 3B **0.00**, 1.5B **0.02**, 0.5B **0.61**. Read at face value that says the
0.5B diagnoses best. It does not.

Every arm emits a near-constant cause:

| model | answers | distinct causes | what it says |
|---|---|---|---|
| `mesh-qwen3b:v1` | 2 365 | **1** | `blackhole` **100 %** |
| `mesh-qwen05b:v1` | 769 | **1** | `interference` **100 %** |
| `mesh-qwen15b:v1` | 770 | 2 | `healthy` 59 %, `blackhole` 41 % |

So the metric is measuring how often one fixed label happens to match the per-node oracle
in a fixed scenario mix (S2+S4+S6). S6 is mostly `interference`, so a model that has
learned nothing scores 0.61, while the 3B's constant `blackhole` is right only on the
attacker node in S4.

**Handled, not hidden.** `experiments/cause_labels.py` computes the distribution into
`results/analysis/cause_labels.csv`, and `fig_model_size.png` now carries the caveat
printed on the figure itself rather than leaving it to the text. **No metric was
redefined** — the accuracy numbers stand exactly as preregistered. This only says what
produced them.

**That small models collapse to a single label is itself a real result** — it is simply
the opposite of what the bar chart suggests.

---

## [INFO] 2026-12-01 22:40 — The 1.5B's failure mode is specific and worth a sentence

Schema-valid rate: **3B 0.9970 · 1.5B 0.4104 · 0.5B 1.0000**. Capability is **not
monotonic in size**, which is why H6 is NOT SUPPORTED rather than simply refuted.

The 1.5B's 454 invalid answers are all one thing:

```json
{"cause": "healthy", "action": {}}
```

Valid JSON, legal cause, **no `kind` field at all**. Not a parsing artefact — it is a
model that has learned the shape of the answer and not its contents. The 0.5B, by
contrast, never emits an invalid answer; it just emits the same one every time.

---

## [WARNING] 2026-12-01 22:40 — The local validator says "safe" while the mesh splits

Over the 60 local fault runs the validator **refused 143 actions** and recorded
**`unsafe_changes_applied` = 0** — in the same runs where **the mesh partitioned 44
times**. Both numbers are correct. The local validator cannot ask whether the mesh stays
connected, only whether *it* keeps its own route (plan 4.5), so by its own definition
nothing unsafe happened.

This is the decentralised echo of H4 and the strongest single argument for a connectivity
check in a per-node validator. It belongs in the discussion, not a footnote.

---

## [INFO] 2026-12-01 23:10 — Offline baseline started; the cheat sheet is full

**Offline baseline** running: the three untuned models over the frozen 300-row subset
`offline_subset_v1` (dataset sha `862179fd…`, row-ids sha `9f521e88…`). Started only after
H6 finished, so it never competed with a run for Ollama, exactly as decided. Resumable and
keyed on model, so it can be re-run safely.

**Cheat sheet** `docs/results-discussion-cheatsheet.md`: all 10 `[TODO]` placeholders
replaced with real numbers, 156 → **118 lines**. At ~9.4 kB it fits one A4 at 9 pt but not
comfortably; **if it must shrink, cut the threats-to-validity table first** — it is the
only part duplicated elsewhere (`docs/threats-to-validity.md`).

---

## [INFO] 2026-12-01 15:50 — H6 now starts WITHOUT me. It is a Scheduled Task, not a background process.

**You asked how it is chained. Here is the honest answer, including what was wrong before.**

**What it was.** A long-lived PowerShell process (`run_h6_after_h5.ps1`) started from a
Claude Code tool call, sitting in a loop waiting for H5. Its parent was already gone, so it
was *orphaned* — but orphaned is not the same as **independent**. If the harness terminated
its process tree, or a job object closed, it would go with it. And the failure would be
**silent**: H5 finishes ~20:30, H6 never starts, nobody is awake to see it.

**What it is now.** `scripts/mesh_watchdog.ps1`, registered as the Windows Scheduled Task
**`MeshAgentControl-Matrix`**, firing **every 10 minutes**. The task is owned by the task
scheduler. It does not care whether a Claude session, a terminal, or a usage limit happens
to any process.

| | |
|---|---|
| task | `MeshAgentControl-Matrix`, every 10 min, runs as `Nicky`, no admin needed |
| check it | `schtasks /query /tn MeshAgentControl-Matrix` |
| see the queue | `powershell -File scripts\mesh_watchdog.ps1 -Status` |
| its log | `logs\watchdog.log` (quiet by design — it only writes when it *does* something) |
| stop it | `powershell -File scripts\mesh_watchdog.ps1 -Unregister` |

**What one firing does, in strict order:** nothing at all if a runner is alive → else resume
H5 if it has fewer than 70 → else run the 0.5B arm → else the 1.5B arm → else write
`logs/matrix_complete.marker` and stop. It is idempotent: firing it twice, or during a run,
is harmless.

**Two details that make it robust rather than merely present.** "Busy" is decided by looking
for a live `experiments.run` **process**, not only by a lock file, so a stale lock can never
wedge the matrix. And each arm is **committed before the next starts**, because `git_state()`
is read once per process — an arm launched while the previous arm's CSVs sat untracked would
record `env_git_dirty=True` in all 15 of its rows.

**Verified in four parts, not assumed:**

1. The task exists, runs as `Nicky`, **`LastTaskResult 0`**, next fire on schedule.
2. A forced run while H5 is busy did nothing and started **no second runner**. (The two
   `python.exe` processes are the venv launcher stub and its worker, both created 12:04:38 —
   checked by parentage, not by counting.)
3. `-Status` prints the queue and the next arm, exercising the selection logic without
   launching anything.
4. The **exact** `Start-Process` construction the watchdog uses for `h6-05b` was run with
   `--dry-run`: 15 runs, all `[run]`, clean stderr.

**The old chain process has been stopped**, so it cannot race the task for the same arm.

**What would still stop it:** the laptop sleeping, being unplugged, or a Windows Update
restart. The task has `AtLogOn` behaviour through its 10-minute repetition and would resume
after a restart once you log in, but hours would be lost. Lid open, plugged in.

---

## [INFO] 2026-12-01 15:40 — asked whether any training example overflows max_seq_length: NO, but with 6 tokens to spare

**Why it was worth checking.** `SFTTrainer` truncates at `max_seq_length`. If truncation cut
a sequence before `<|im_start|>assistant`, the completion-only collator would find no
response template and mask the **entire** example — it would contribute nothing to the loss,
with no error and no warning anyone would notice. A model would train on fewer examples than
the paper claims, invisibly.

**Measured** with Qwen2.5's own tokenizer and its own chat template, both pulled from
`Qwen/Qwen2.5-0.5B-Instruct`, by rendering every example in full and tokenizing the whole
string (not by estimating, and not by summing parts — BPE merges across boundaries):

| split | median | p95 | p99 | **max** | **over 1024** |
|---|---|---|---|---|---|
| train, all 11 748 | 951 | 1 003 | 1 011 | **1 018** | **0** |
| train, `subset_rank < 200` | 949 | 1 003 | 1 011 | 1 011 | **0** |
| train, `subset_rank < 1000` | 950 | 1 003 | 1 011 | 1 011 | **0** |
| test, 2 595 | 951 | 1 003 | 1 011 | 1 011 | **0** |

**Nothing is truncated, nothing is silently masked, the run in flight is sound** — including
both data-size-curve subsets.

**But the headroom is 6 tokens**, and it is worth knowing where the budget goes:

- **595 tokens — the system prompt**, identical in every example. **58 % of the limit is
  spent before the node's own view is mentioned.**
- ~320 median, **387 max** — the local view, the only part that varies.
- ~21 the answer, ~13 the role markers and newlines.

**A11 fixes `max_seq_length` at 1024, so it stays at 1024.** This is recorded as a risk, not
acted on — changing it now would be a hyperparameter change after seeing data. The practical
consequence: **if the local-agent prompt is ever edited, re-run this check before training**,
because the first symptom of overflow is a quietly lower loss rather than an error. Written
into the guide beside the parameter.

---

## [INFO] 2026-12-01 15:30 — LoRA training is running on Kaggle. Five hardware/library deviations, NO A11 hyperparameter changed.

**Training started ~14:50** on a Kaggle T4. The four `.gguf` files (base, 200, 1000, all)
are expected this evening.

### The five deviations, and why each is a hardware or library fact rather than a choice

Every one is about *getting the code to run on this machine*. **Not one touches a value A11
fixes** — rank 16, alpha 32, dropout 0.05, 3 epochs, effective batch 16, lr 2e-4 cosine with
3 % warm-up, max sequence 1024, loss on the completion only, **all unchanged**.

| # | deviation | why |
|---|---|---|
| 1 | **`bitsandbytes` removed** | 0.44.1 is incompatible with Kaggle's Triton and fails at import with `No module named 'triton.ops'`. It is a *quantised-training* library and this is an **fp16 LoRA — nothing used it**. Removing it is the fix; pinning a different version would be solving a problem we do not have. |
| 2 | **dtype chosen by compute capability** (`>= 8` → bf16, else fp16) | `torch.cuda.is_bf16_supported()` returns `True` on a T4 because it can *emulate* bf16. Real bf16 hardware starts at compute 8; a T4 is 7.5. **The run uses fp16.** |
| 3 | **`device_map={"": 0}`** instead of `"auto"` | with one visible GPU, `"auto"` can still produce a sharded or offloaded placement that Trainer then wraps awkwardly. |
| 4 | **`model.enable_input_require_grads()`** before `get_peft_model` | gradient checkpointing with LoRA: the base weights are frozen, so without this the checkpointed inputs carry no `requires_grad` and the backward pass has nothing to attach to. |
| 5 | **`CUDA_VISIBLE_DEVICES=0`** before importing torch | **this one is not only a crash fix.** Kaggle gives two T4s; left alone, Trainer wraps the model in `DataParallel` across both. That crashed on the first scatter — and it would also have **doubled the effective batch from 16 to 32**, which *is* a value A11 fixes. Pinning to one GPU is what keeps the run compliant. |

### Two crashed attempts, and why nothing was discarded

Both failed **before any optimizer step** — the first at `get_peft_model` (deviation 4), the
second at the first `DataParallel` scatter (deviation 5). **No training run completed and
was then thrown away.** That distinction matters: discarding a *completed* run after seeing
its result would be selecting an outcome. Discarding a run that never computed a gradient is
fixing a crash, and the record says which happened.

`docs/LORA-GUIDE.md` now carries all five, each with the symptom that identifies it, so the
next person meets the fix before the crash.

---

## [DECIDED] 2026-12-01 15:00 — A12's GPU option was NOT used for evaluation. H5 and H6 are laptop-only. Kaggle is for LoRA training only.

**Nikith's decision, recorded.** No evaluation row in this project comes from any machine
other than the laptop. The A12 verification gate was **never run**, because it was never
needed: the laptop is on schedule. Kaggle is used for **one** thing — training the LoRA
adapters for H7 — and a trained adapter is not an evaluation row.

**What this means for the paper.** Every row behind H1–H7 was produced on one machine, so
the cross-machine threat A12 exists to control **does not arise**. A12 stays in the
preregistration as a dated amendment that was written and not exercised; `env_machine_label`
reads `laptop` in every row, which is checkable rather than asserted.

### The exact order, with evidence

This is the ordering claim A11.0 holds the project to, so it is recorded with the evidence
rather than from memory. All times 2026-12-01, from `git log` and file timestamps.

| time | event | evidence |
|---|---|---|
| **12:00:45** | pilot committed (`eb77f64`) | 3 runs, `results/raw/pilot-local/` — a §8 pilot, judges no hypothesis |
| **12:03:28** | **amendment A12 committed** (`3e42b08`) | +114 lines to `docs/preregistration.md` |
| 12:04:29 | transcripts gitignored (`5c9885e`) | the commit every H5 row records |
| 12:04:38 | **H5 batch process started** | PID 10356 |
| **12:15:33** | **first H5 row written** | `4x4_grid_S2_agents_local_seed10.csv` |

**A12 was committed before H5 was launched, and 12 minutes before the first row existed.**

**Zero completed `agents_local` evaluation rows at A12's commit.** Checked against the
repository state at `3e42b08` itself, not against memory:

```
$ git ls-tree -r --name-only 3e42b08 results/raw/runs/ | grep -c agents_local
0
$ git ls-tree -r --name-only 3e42b08 results/raw/runs/ | wc -l
413
```

413 run files at that commit, **none** of them `agents_local`. The only `agents_local`
paths anywhere in that tree are the **9 pilot files** under `results/raw/pilot-local/` —
3 CSVs, 3 run logs, 3 prompt logs — which are a §8 pilot and judge no hypothesis.

**Corroboration from inside the data.** All H5 rows record `env_git_commit_short` =
`5c9885e`, a commit that did not exist until 12:04:29 — *after* A12. A row cannot name a
commit that post-dates it, so the rows themselves date the batch as later than A12.

**One thing stated rather than tidied away.** There was an earlier launch attempt at
~12:04 that I stopped after 12 seconds, because the batch's own stdout files were untracked
and every row would have recorded `env_git_dirty=True`. It wrote **zero** rows (verified at
the time, and no file from it exists). It was also after A12's commit, so it changes nothing
about the ordering — but a run that started and was killed is part of the record.

**Correction to an earlier entry.** `docs/STATUS.md` first said A12 was committed at 12:10
and H5 launched at 12:04, which had the order backwards and both times approximate. The
table above is from `git log`. The error was in my own summary, never in the data.

---

## [INFO] 2026-12-01 14:40 — NEW RESULT, from data we already had: without the validator the mesh splits in 34 of 56 runs. With it, never.

**Where this came from.** A11.1 defines `mesh_partitioned` and says it is "reported for
**both** architectures". The centralised runs predate the measurement, so I recovered it
the same way as the isolation metric — from the committed packet logs, at **zero compute
cost**. No run was repeated.

**The observable.** `src/meshsim/traffic.py` drops a packet with `drop_reason="no_route"`
when "routing has no path to the gateway (e.g. the mesh is split)". Each one after the
fault is a direct observation that a node could not reach the gateway.

**The correction that makes it A11.1's metric, rather than a raw count.** A11.1 counts a
partition only when a route **existed in the unfiltered graph** — a split caused by
*blacklisting*, not by the fault physically removing a node. A raw `no_route` count cannot
tell those apart, and in **S3 it fires in 10 of 10 runs for every controller, including
`fixed`**.

`fixed` is the control that separates them: **it applies no actions at all**, so it
blacklists nothing and filters no routes. Any `no_route` under `fixed` is therefore the
scenario disconnecting a node. Subtracting those cells is A11.1's "a route existed in the
unfiltered graph", measured rather than assumed. S3's 10 cells are excluded on exactly that
basis.

**The result (S3 excluded):**

| arm | runs with a controller-induced partition | Wilson 95 % CI |
|---|---|---|
| `agents` (validator **on**) | **0 of 57** | [0.000, 0.063] |
| `fixed`, `rules`, `best_static`, `single_agent` | 0 of 60 each | — |
| **`agents_no_validator`** | **34 of 56 = 0.607** | **[0.476, 0.724]** |

**The confidence intervals do not overlap, and not by a little.**

**What it means, stated carefully.** The validator's connectivity check is the only thing
standing between this agent and a split mesh. H4 already said the validator prevents unsafe
changes; this says what one specific class of unsafe change actually *does* — it
disconnects honest nodes from the gateway. It is the most concrete statement we have of
what the deterministic layer is for.

**Status: EXPLORATORY, and it must be labelled that way.** `mesh_partitioned` is a
*reported measurement* under A11.1, not a preregistered hypothesis, and this comparison was
not in H4's family. It is reported descriptively with its Wilson intervals and no Holm
correction, and the paper must not present it as a confirmatory test.

**The limit, stated.** This observes a *consequence* — a node could not reach the gateway
when it tried to send — rather than evaluating the routing graph directly. A partition that
opened and closed entirely between two send attempts would be missed, so it is a **lower
bound**, which is the conservative direction for the finding above. 6 tests pin the
structural-vs-induced distinction.

---

## [DECISION NEEDED] 2026-12-01 14:00 — the offline accuracy check and the teacher rationales are DEFERRED until the batches finish. Tell me if you disagree.

**What is deferred:** step 5b (offline accuracy of untuned 0.5B / 1.5B / 3B on the frozen
test set) and step 5c (qwen2.5:7b teacher rationales). Both are in your brief; neither is
started.

**Why.** Both need **Ollama**, and H5 is saturating it. The test set is 2 595 examples;
three models over it is ~7 800 calls. At the pilot's 12 s per call that is **26 hours on
its own**, and run now it would roughly double H5's remaining time. H5 and H6 are the
deadline; the offline check feeds H7, which is 09.12–16.12 work.

**What I am doing instead:** nothing that touches Ollama until H6 finishes (~05:30
Wednesday). Then, in order: offline accuracy on a **stratified subset** of the test set,
not all 2 595 — I will report the subset size and how it was drawn, and the datasheet's
class balance makes a stratified draw straightforward. The teacher rationales are already
5th on your own cut list and may not happen at all; if they do, it will also be a subset,
flagged as one.

**The decision that is yours:** I have chosen a **subset** over the full test set without
asking, because the full set cannot fit before the deadline on one laptop. If you would
rather have the full 2 595 on one model than a subset on three, say so — the numbers are
not comparable across those two choices and I would rather you pick than discover it in
the write-up. **Until you answer, the subset plan stands and nothing is blocked.**

---

## [WARNING] 2026-12-01 14:05 — the cheat sheet no longer fits on one A4 page

**What happened.** `docs/results-discussion-cheatsheet.md` is now **139 lines**, up from
103, after adding the 3B's single-answer collapse and two construct threats. Rendered, that
is comfortably more than the one A4 page your brief asks for.

**Why I let it grow anyway.** The added material is the part you will actually be asked
about — an examiner who sees "the decentralised arm isolates the attacker in 15 s" will ask
what it cost, and the answer has to be on the sheet. Cutting it now to hit a line count,
while half the numbers are still `[TODO]`, would mean cutting the wrong things.

**How it gets back to one page.** Most of the current length *is* the `[TODO]` scaffolding
and its explanations. When the batches land, each `[TODO]` becomes a short number line and
the explanatory sentences around it go. I will do that trim in the final pass and report
the line count. **If it still does not fit, I will cut the threats table to the three
threats an examiner is most likely to raise and move the rest to
`docs/threats-to-validity.md`** — rather than shrink the findings.

---

## [INFO] 2026-12-01 13:30 — H5a could not have been computed at all. Fixed from packet evidence, without re-running anything.

**The blocker.** Amendment A11 judges **H5a** on the **local** isolation definition
applied to **both** arms. But the centralised runs were produced at commit `ff6cb5e`,
before that metric was written, so all 67 `agents` rows have `time_to_isolate_local_s`
empty. Without those values H5a — and with it the **entire H5 verdict** — was not
computable. Found while building the figure, not by reading the code.

**Re-running the centralised arm was not the answer.** 67 runs is about 11 h of the laptop
that H5 and H6 need, and the preregistration already settled (commit `b8b607b`) that the
committed centralised runs stand as reported.

**What I did instead: measured it.** A node can only drop data it was **asked to forward**.
So every packet recorded as dropped *at* the attacker is a direct observation that some
honest node was still routing through it at that moment. The committed packet logs have
exactly that. For the `agents` arm:

| scenario | runs | last drop at the attacker | run ends |
|---|---|---|---|
| S4 | 9 | median 299.8 s, earliest 299.4 s | 300 s |
| S5 | 8 | median 299.6 s, earliest 297.6 s | 300 s |
| S6 | 10 | median 299.5 s, earliest 295.8 s | 300 s |

In **every** centralised run with an attacker, honest nodes were still routing through it
within seconds of the end. The local-definition event **demonstrably never occurred**, so
censoring at 200 s is §3's ordinary treatment of an event that did not happen — a
measurement, not an assumption. **27 of 27** `agents` runs are censored on this evidence.

**It refuses to claim more than the evidence carries.** Where the last drop is *earlier*
than the final control round, "no more drops" cannot tell "isolated" from "still routed,
nothing dropped". Those runs are written out as **indeterminate** and left unscored rather
than counted as a censored 200 s, which would quietly credit an arm with never isolating
when it may well have. That is 14 runs — and **every one of them is the `rules` baseline**,
the arm that actually does blacklist the attacker. The method flags exactly the arm it
should, which is the best evidence that it is measuring the right thing.

**The raw data is untouched.** The sidecar (`results/raw/isolation_local.csv`) is joined in
memory; no CSV the runner wrote is ever rewritten.

**For the paper.** This belongs in threats to validity, stated plainly: the centralised
arm's local-definition scores are **censored observations established from packet evidence,
not from a metric computed during the run**. It is weaker evidence than a direct
measurement and the paper should say so — while noting that it agrees with the independent
fact that `time_to_isolate_s` is empty in every centralised run ever produced, so the
*central* definition was never reached either. Two different measurements, one conclusion:
the centralised arm never got the attacker out of the traffic.

---

## [WARNING] 2026-12-01 13:05 — H6 would have produced ZERO rows, or destroyed H5's. Found before running it, not after.

**The defect.** A run's filename is `{topology}_{scenario}_{controller}_seed{NN}` — it does
**not** contain the model. H6 and H7 hold the architecture fixed at `agents_local` and vary
only the model, so the 0.5B, 1.5B and 3B runs of one cell all want the **same filename**.

Because the runner is resumable — "a run whose file already exists is skipped" — launching
H6 the obvious way would have:

- **skipped all 30 runs**, since H5's 3B rows already occupy those filenames, and reported a
  clean "30 already present, 0 failed"; or
- with `--force`, **overwritten H5's 3B rows with 0.5B data.** That is the one outcome in
  this project that could not be undone from the repository.

**Two more instances of the same root cause, both silent:**

- `load_rows` de-duplicated on `run_id` alone, so loading H5's directory together with H6's
  arms **discarded every 0.5B and 1.5B row** as a duplicate of the 3B one. H6a would have
  compared the 3B arm against itself and reported a verdict.
- The schema-valid join had the same key, so one arm's rate overwrote another's.

**Fixed.** The de-duplication key is now `(run_id, model)`; the analysis accepts several run
directories; each H6 arm runs into its own `--out`, which the runner already isolates for
logs, manifest and combined CSV. Two tripwire tests assert both halves — including one that
asserts the arms really do share a run_id, so the test cannot pass for the wrong reason.

**How it was found.** Not by inspection. A test for H6's verdict rule failed with
"median 0.301 vs median 0.301" — two arms that should have differed were identical. The
fixture was wrong *because the real code was wrong in the same way*.

**Nothing in the preregistration changes.** Which directory a row is written to is not a
hypothesis, a metric or a threshold. H5's data is intact and untouched.

---

## [WARNING] 2026-12-01 13:00 — the schema-valid answer rate was never recorded. H6 and H7 are judged on it.

**What A11.1 requires.** The schema-valid answer rate is one of two new run-level
measurements, and **H6a, H6b, H6c and H7a** — the headline tests of two hypotheses — are
judged on it.

**It is not a column in the run CSVs.** The runner records `malformed_answers`, which counts
something narrower than A11.1's four clauses (parses as JSON, legal cause, legal action
kind, exactly one existing node id as target). Found while writing the H5–H7 analysis, with
the H5 batch already running.

**Why I did not simply add the column.** A11.3 states that H6's 3B arm is **read out of the
H5 batch rather than re-run**. A column added now would exist for the 0.5B and 1.5B arms and
be missing for the 3B arm — so H6a and H6b, which both need 3B values, could not be computed
at all without re-running 70 runs there is no time for. It would also have meant editing
`src/` with a batch in flight.

**What I did instead.** `experiments/schema_valid.py` scores the rate from the prompt logs,
which already hold every answer verbatim. This is also the strongest form of A11.1's own
requirement that *every arm extract JSON with the same function*: one scorer over every
arm's logs, after the fact.

**Validated against a known answer.** It reproduces the pilot's 198/198 schema-valid
independently of the pilot's own accounting. The legal cause and action sets are read out of
the prompt the models were actually given, and a test asserts each one still appears in that
prompt file, so the sets cannot drift away from it.

**One bug it caught in itself.** The first run pooled in **1 032 mock-backend answers** from
the old mock pilot, which still sits in `logs/llm/`. The mock emits a canned well-formed
answer, so those were 1 032 guaranteed-valid answers inflating the rate for free, towards
exactly the number the hypothesis wants. Found because the tool prints a per-model breakdown
rather than only the pooled figure; mock records are now excluded by default, and the
exclusion is counted and printed rather than silent.

**One judgement call, stated rather than buried.** A11.1 says the target must be "a
currently-existing node id". I score that against the mesh's whole 16-node address space,
not against which nodes were alive at that instant: a failed node still *has* an id, and
refusing to act on a dead one is the validator's job (counted in `local_rejections`), not a
question of whether the answer was well formed. Scoring it the other way would make the rate
depend on the scenario, which would defeat its purpose in H6, where the point is to compare
models. If you disagree, say so — it is a one-line change and no data would need re-running.

---

## [INFO] 2026-12-01 12:40 — every H5 row names the commit the BATCH started at, not the commit of the moment. That is correct, and it comes with a rule.

**What I found.** `git_state()` in `experiments/environment.py` is `@lru_cache(maxsize=1)`,
so the commit hash and the dirty flag are read **once per process**. All 70 H5 rows will
therefore record commit **`5c9885e`**, the commit the batch was launched from, even though
I have committed four more times since.

**This is the right behaviour, not a bug.** Python imported the simulator and the
controllers at process start, so `5c9885e` *is* the code that is producing these rows. A row
that recorded "the commit at the instant the row was written" would name code the run never
executed. The docstring's reason ("the answer cannot change mid-run") is true per run but
understates it — the real reason is per *process*, and that is the useful one.

**Verified, so the claim is not just a theory.** Nothing committed after `5c9885e` touches
the run path: the changes are `docs/`, `tests/test_dataset_split.py`,
`experiments/build_dataset.py` (the dataset generator, which no run imports) and the runs'
own output files. `git diff --name-only 5c9885e HEAD` shows no `src/` file and no change to
`experiments/run.py`.

**The rule this creates, which I am following: while a batch is running I do not touch
`src/` or `experiments/run.py`.** Not because it would affect the running process — it
cannot, the modules are already imported — but because if the batch then died and I resumed
it, the resumed rows would record a *different* commit, and one H5 cell would be split
across two versions of the code. That is the same defect A12.3 forbids across machines, and
it deserves the same answer. If a code fix turns out to be necessary mid-batch, I will stop
the batch, fix, commit, and restart the affected cell from scratch rather than resume into
new code — and I will flag it here.

**One consequence worth knowing for the paper.** The H5 rows' commit `5c9885e` is *earlier*
than the commit that holds the LoRA guide and the dataset shuffle rule. That is not a
contradiction: those came after, and they change nothing a run reads.

---

## [WARNING] 2026-12-01 12:30 — keep the laptop plugged in and the lid OPEN for the next ~17 h

**What I could do.** Idle sleep and idle hibernation are now **off on AC power**
(`standby-timeout-ac 0`, `hibernate-timeout-ac 0`, both verified by re-querying). The
machine is on AC right now (`BatteryStatus 2`). So the laptop will not fall asleep on its
own while H5 and H6 run.

**What I could not verify, and therefore cannot promise.** The **lid-close action**. I set
it to "do nothing" on AC, but Windows 11 would not report the value back when I queried it,
so I will not claim it took effect. Two things I cannot control at all: **unplugging** the
machine (the on-battery settings are untouched, and on battery it *will* sleep) and a
Windows Update forced restart.

**What you need to do: leave it plugged in, leave the lid open, until I report H5 and H6
complete.** Expected ~05:00 Wednesday for both.

**If it does sleep, nothing is lost.** The batch is resumable by design: every finished run
is its own CSV and a run whose file exists is skipped. Relaunch with exactly the same
command and it continues from where it stopped — it does not redo finished runs and it
never half-counts one. The command is in `docs/STATUS.md`.

---

## [INFO] 2026-12-01 12:25 — H5 nearly recorded all 70 rows as "dirty tree", caught in 12 seconds

**What happened.** I launched H5 and its first log line was *"WARNING: the working tree has
uncommitted changes, so these runs cannot be reproduced from the commit hash alone
(`env_git_dirty=True` in every row)"*. The cause was mine and silly: the batch's own
stdout, stderr and pid files sat **untracked in `logs/`**, which is exactly what a dirty
tree is.

**What I did.** Stopped the batch after 12 s, confirmed **zero rows had been written**,
added the three transcript patterns to `.gitignore`, committed, and relaunched from a clean
tree. The relaunch printed no warning.

**Why it was worth stopping for.** `env_git_dirty=True` on all 70 H5 rows would mean the
primary decentralised result could not name the exact code that produced it. That is the one
property the environment record exists to provide, and three files of my own console output
are not worth it. Nothing was lost but 12 seconds.

---

## [INFO] 2026-12-01 12:15 — "A12" now means two different things. Watch this in the exam.

A presentation hazard, not a methodological one, and it is yours to be ready for because you
are the one being asked questions out loud.

| written | means |
|---|---|
| **amendment A12** | the new amendment about machines and the verification gate |
| **A₁₂** | the Vargha–Delaney effect size, thresholds 0.56 / 0.64 / 0.71 |

They will appear on the same page of the results tables. The convention, now written into
the preregistration as A12.0: the effect size is always **A₁₂** with a subscript, or spelled
out "Vargha–Delaney A₁₂" on first use in a table; the amendment is always "amendment A12".
Nothing about either definition changed.

**If you would rather avoid the clash entirely**, say so and I will rename the amendment to
**A12-GPU** everywhere it appears — it is three files and no data. I did not do it unasked
because the amendments are numbered sequentially and renumbering a frozen document is worse
than a footnote.

---

## [INFO] 2026-12-01 12:10 — amendment A12 is committed, and it is NOT a request to open Kaggle

**What it says.** Evaluation runs may use a Kaggle GPU **only** if a gate passes with
**both** halves, for **all four** models: byte-identical answers to the fixed prompt, **and**
identical weight digests. If either half fails for any one model, everything stays on the
laptop, and the gate is not re-run under relaxed terms.

**Why both halves.** A digest match proves the weights are the same bytes but says nothing
about how the runtime decodes them. An answer match is evidence that the runtime behaves the
same, but it is one sample of one output distribution. Each alone leaves a real way for two
machines to differ.

**Why it was legitimate to write it now.** Verified at the moment of writing:
`results/raw/all_runs.csv` held 413 rows and **zero** were `agents_local`. The only
`agents_local` rows anywhere were the three pilot runs, which are a pilot under §8 and judge
no hypothesis. The rule was fixed before the data it governs existed, which is the only
thing a preregistration can promise.

**What triggered it.** The pilot measured **87–98 calls per run** against the plan's ~31,
because blacklisting breaks routes and broken routes wake more nodes. That put the committed
scope at ~28 h on the laptop against a Wednesday deadline.

**You are not being asked to do anything.** The revised estimate from the pilot's real
numbers is **~12.5 h for H5 plus ~4 h for H6**, finishing ~05:00 Wednesday on the laptop
alone. A12 exists so that *if* the laptop falls behind, a second machine is a gate to pass
rather than a rule to bend at 03:00. I will flag it explicitly if that moment comes.

---

## [INFO] 2026-12-01 02:55 — FIRST REAL DECENTRALISED RUN: the 3B collapsed to one answer. This is a result, not a bug.

**The run.** S6 (interference + grayhole), seed 1, `mesh-qwen3b:v1`, 87 calls, 12 decision
points. `results/raw/pilot-local/4x4_grid_S6_agents_local_seed01.csv`.

**What the model did — on all 87 calls, without exception:**

> `{"cause": "blackhole", "action": {"kind": "blacklist_neighbor", "target": ...}}`

Every single call. It never said `healthy`, never `no_action`, never `set_channel`, never
any other cause or action kind. Only the target varied (29 of 87 were its own next hop,
58 were some other neighbour). The stated reasons are confabulated: *"no OGMs and dropping
probes"* about a neighbour whose TQ in the very same prompt is high.

**I checked whether `local_diagnosis_accuracy = 0.0` was my bug. It is not.** The model
said `blackhole` 87 times; in S6 the oracle never labels anything `blackhole`, because S6
is interference **+ grayhole**. Pooled oracle labels across four sample times: `healthy`
31, `interference` 18, `grayhole` 15, `blackhole` **0**. So zero correct is arithmetically
right. The S4 run now in progress is the real check on the metric, because there the
oracle *does* say `blackhole` — if accuracy is still 0 there, I will suspect the scoring
again.

**Per our rule, this is model behaviour and therefore a RESULT.** I have not touched the
prompt, the thresholds or the metrics, and I will not.

**What it means, stated carefully.** Making the information local did **not** make the
inference happen. It changed the *failure mode*: the centralised 3B blamed the **endpoint**
of the failing paths and blacklisted nine victims; the decentralised 3B blames **whichever
neighbour it is looking at** and tries to blacklist it. Both are credit-assignment
failures; the local one is just cheaper to be wrong about.

**The uncomfortable corollary, which must go in the paper.** This run *did* isolate the
attacker — `time_to_isolate_s = 15.0`, not censored, where the centralised arm was censored
at 200 s in every single S4 and S5 run. **That is not a success.** It hit the attacker
because it was blacklisting everybody. Reporting "the decentralised arm isolates the
attacker" without this sentence next to it would be the single most misleading thing we
could write. The accompanying numbers: **14 false accusations**, `false_accusation_blast`
**0.875**, `mesh_partitioned` **1**.

**The local validator did a great deal of work.** 72 of 87 proposed actions were refused —
`duplicate=44` (trying to re-blacklist a neighbour it had already dropped) and
`keeps_route=28` (the ban would have left the node with no route at all). **Zero** were
refused for an illegal target, so the 3B always named a legal single node — which the spot
checks had made me doubt. Without the validator this run would have been a total collapse,
which is the decentralised echo of H4.

**Two cost numbers for the schedule.** Median latency **13.5 s** per call, as the caching
entry below predicted. But **7.25 nodes woken per round**, against the 4.5 I measured for
S6 — because once nodes start blacklisting, routes break and *more* nodes see their own
probes fail. A feedback loop I had not modelled. 87 calls in one run, not ~31.

---

## [WARNING] 2026-12-01 02:40 — a zero in the bar charts is invisible, and reads as "no data"

**What happened.** In `fig_diagnosis.png` the `agents` arm has no visible bar for S1, S2,
S3 or S5. I checked whether that was missing data. It is not — those are **real zeros**:

| scenario | n | median diagnosis accuracy (`agents`) |
|---|---|---|
| S1 | 10 | **0.0** |
| S2 | 10 | **0.0** |
| S3 | 10 | **0.0** |
| S4 | 9 | 0.5 |
| S5 | 8 | **0.0** |
| S6 | 10 | 0.8333 |

So the figure is *accurate* but misleading: a zero-height bar looks identical to a cell
with no runs in it, and a reader would reasonably conclude the data is missing rather than
that the agents scored zero. This is the same class of defect as the one already fixed for
the boxplots, where a fully-censored arm drew as an invisible box.

**What I will do.** Fix it when I rebuild the figures with the decentralised data: a zero
gets a visible stub and an explicit `0.00` label at the baseline, so "scored zero" and
"no runs" look different. It is a rendering fix only — no number, definition or datum
changes.

**Also still to do on the figures:** the brief asks for spread on every figure. The
boxplots have it; the bar charts (`fig_diagnosis`, `fig_validator`) show medians and totals
with no range. I will add range bars in the same rebuild.

**Done already:** every figure now also writes a **PDF** next to the PNG (vector, for the
paper and the projector), and greyscale survival was already designed in — each series owns
a line style, a marker and a hatch, not just a colour.

---

## [INFO] 2026-12-01 02:32 — the real runs are ~2.6x faster than I estimated, and my estimate was wrong for a findable reason

**What happened.** 13 minutes into the pilot, the first run's prompt log shows **median
latency 13.1 s per call** (min 10.5, max 30.7). I had estimated **34.3 s**. The runs are
much cheaper than the plan says.

**Why my estimate was too high — my mistake, not a lucky break.** In the real arm the
**system prompt is identical for every node**: `local_agent.v1.md` puts the generic
instructions in `## SYSTEM` and only the user message says *"You are node n11"*. Ollama
caches a shared prompt prefix, so from the second call onward most of the prompt
evaluation is skipped — and prompt evaluation was 66–78 % of a call.

My standalone harness (`experiments/measure_local_calls.py`) built the system prompt with
the node id **inside it**, so every call had a different prefix and nothing was ever
cached. That harness was written to defeat caching on purpose — the 24.11 measurement had
been ruined by a cached prompt — and I over-corrected into measuring a case the real code
does not produce.

**Consequence for the schedule.** H5 drops from ~21 h towards **~8 h**, pending the exact
calls-per-run the pilot is about to give. The GPU decision below matters less than it did
an hour ago, though it is still the difference between one overnight run and three.

**Is it scientifically a problem? No.** Caching changes *how long a call takes*, not *what
it answers*: temperature is 0, and an identical prompt yields an identical response. It
touches only `decision_latency_s`, which is a cost column. It is also the honest real-world
cost of this design — a node reusing one system prompt is what deployment would look like.

**What I will do.** Report the pilot's measured per-call and per-run cost as the real
figure, keep the 34.3 s standalone number in the record as what an uncached call costs, and
state the difference plainly in the plan rather than quietly replacing one number with the
other. Both are true of different things.

---

## [RESOLVED 12:10 — see the A12 entry above] 2026-12-01 02:45 — using a GPU needs an amendment, and I will not write it myself

**Settled.** Amendment A12 was written and committed at 12:10 on 2026-12-01, before any
H5/H6/H7 row existed, which is the only window in which it could have been written
honestly. Nikith's standing instruction authorised it on exactly these terms. The
entry below is kept unedited as the record of what the question was. **No action.**

**What happened.** While preparing the GPU runner I re-read what A11 actually froze.
`docs/preregistration.md:539-541` says the models are

> *"Q4_K_M quantisation, `num_ctx` 8192, temperature 0, seed 42, `num_predict` 256, served
> by Ollama **on the same machine**."*

A GPU is a different machine. So moving the runs there is a **deviation from the
preregistration as written**, even though I have separately proved the hardware cannot
change a behavioural result.

**Why I am not just doing it.** The rule we agreed is that I never amend the
preregistration to make my own work easier or faster, and that I flag anything that seems
to require an amendment instead of quietly doing it. This qualifies. It would also be a
convenient amendment, which is exactly the kind to be most suspicious of.

**There is a legitimate window, and it is open now.** Preregistration §8 permits design
changes *after the pilot and before the main runs*, and that is precisely where we are: the
pilot is running, and `results/raw/` contains **no** real-model `agents_local` row. An
amendment dated now would be dated before the data it judges. After the H5 runs start, that
window closes.

**Your two options, both defensible:**

- **Option A — laptop only.** Nothing changes. H5 takes ~21 h, finishes before Wednesday
  with little slack. **This is what I am doing by default, so inaction picks A.**
- **Option B — GPU.** Needs amendment **A12**, dated and committed before any GPU row is
  used, resting on two things: the code evidence that simulated time does not advance
  during a call (entry below), and the step-4 verification in `docs/GPU-RUN-GUIDE.md`
  showing both machines give identical answers to a fixed prompt. The only column that
  genuinely differs is `decision_latency_s`, a cost measurement, and the paper would say so.

**What I need you to do.** Either nothing (option A), or say "do option B" — then I write
A12 first and only afterwards use any GPU row.

**What I am doing meanwhile.** Laptop runs, as planned. Everything for option B is prepared
and waiting: guide written, verification harness and the laptop's reference answers
committed (`results/raw/fixed_prompt_reference_laptop.json`).

---

## [DECISION NEEDED] 2026-12-01 02:30 — a GPU would make the whole matrix cheap, and only you can log in

**What happened.** I checked whether the simulator's clock advances while an LLM call is
in flight. It does not (see the [INFO] entry below for the evidence). That means the
hardware the model runs on **cannot change any behavioural result** — so the experiments
can legitimately be moved to a GPU, where they would take roughly an hour instead of
roughly a day.

**What I need from you.** Log in to Kaggle (preferred: 30 h/week of free GPU, sessions up
to 12 h) or Google Colab, and start the runner. Step-by-step instructions are in
`docs/GPU-RUN-GUIDE.md` — it is written so you do not need to understand the code.

**What I am doing meanwhile.** Not waiting. The laptop runs start as soon as the pilot
finishes, exactly as planned. Whichever finishes first counts.

**The one rule if we use both.** A single cell (one scenario + one seed + one model) must
come entirely from one machine. I will never mix hardware inside a cell, and the machine
is recorded in every row (`env_cpu`, `env_machine`). The only column that legitimately
differs between machines is `decision_latency_s`, which is a cost measurement, not a
behavioural one — and if any cell ends up produced on a different machine from its
comparison arm, I will flag it here and say so in the paper.

---

## [INFO] 2026-12-01 02:30 — simulated time does NOT advance during an LLM call

**Why it matters.** If the simulation clock ran while the model was thinking, a slow model
would lose packets for being slow, and moving to faster hardware would change the results.
It does not, so hardware is free to change.

**The evidence, four independent pieces:**

1. `src/controllers/loop.py:142-144` — the loop calls `simulation.advance_to(time_s)`
   **first**, then `_round(time_s)`, which is what calls `controller.decide()`. The clock
   is only ever moved by an explicit `advance_to`.
2. `src/meshsim/simulation.py:135-146` — `advance_to` docstring: *"While it is stopped **no
   simulated time passes at all**, which is what makes the comparison between a rule
   baseline and an LLM agent fair — the agent's seconds of thinking must not cost it
   packets."* The body is `self.env.run(until=time_s)`.
3. `src/meshsim/simulation.py:102` — the environment is `simpy.Environment`, the plain
   discrete-event one. It is **not** `simpy.rt.RealtimeEnvironment`, which is the SimPy
   class that would tie simulated time to the wall clock.
4. `grep` for `time.time()`, `time.perf_counter`, `datetime.now` across `src/meshsim/` and
   `src/controllers/` returns **nothing**. The simulator and the control loop never read
   the wall clock at all.

**What latency is used for.** It is measured in `src/agents/llm_client.py`, accumulated by
`charge()` in `src/agents/common.py:80`, and written out once as `decision_latency_s`
(`src/controllers/loop.py:601`). It is only ever added up and reported. Nothing reads it
back into a decision, a route or a packet. This is RQ4's cost answer, nothing more.

**Consequence.** Any behavioural metric (PDR, recovery time, time to isolate, diagnosis
accuracy, false accusations) is hardware-independent. `decision_latency_s` is not, and is
the only column that must not be compared across machines.

---

## [INFO] 2026-12-01 02:18 — the real-model pilot is running

3 runs of `agents_local` at `mesh-qwen3b:v1` — S4 (blackhole), S5 (grayhole), S6 (overlap),
seed 1, full 300 s — into `results/raw/pilot-local/`, which keeps them out of the
confirmatory tables. Started 02:18, expected ~53 min at the re-measured 34.3 s per call.

Chosen deliberately: S4 is the easy attack, S5 is the one the wake threshold is expected to
under-detect, S6 is both faults at once. If the local arm has a problem, these three show it.

No heavy CPU work is being run alongside it, because that would both slow it and corrupt
the calls-per-run measurement it exists to produce.

---

## [WARNING] 2026-12-01 02:20 — the disk fix did not speed up the 3B, only the small models

**What happened.** After moving the Ollama store to D: and freeing C: from 0.94 GB to
5.43 GB, I re-measured per-call time. The two small models got clearly faster. **The 3B did
not.**

| model | before (swapping) | after | change | ranges |
|---|---|---|---|---|
| 0.5B | 11.29 s | 8.99 s | −20.4 % | disjoint |
| 1.5B | 16.80 s | 14.49 s | −13.8 % | overlap |
| 3B | 32.07 s | **34.29 s** | +6.9 % | overlap |

**Reading it honestly.** The 0.5B's before/after ranges do not overlap at all, so that
speed-up is real. The 3B's ranges overlap almost completely, so +6.9 % on a median of three
calls is **noise, not a regression**. n = 3 per model: these medians are coarse by
construction.

**What it means.** H5 runs on the 3B, so **H5's compute estimate does not improve**:
20.7 h at the measured ~31 calls/run, 22.7 h at the plan's 34.1. H6 and H7 run on the small
models and do get cheaper (B2 roughly 4.0 h → 3.4 h).

**Evidence.** `results/raw/local_call_timing_2026-12-01_postdisk.json`, commit `4e22810`.

**What I did.** Nothing to fix — it is a measurement, not a fault. It is the main reason a
GPU is worth your login.

---

## [INFO] 2026-12-01 01:50 — the mock run partitioned the mesh; the real model may too

`mesh_partitioned = 1` for `agents_local` on the mock backend, and `0` for `rules`. This is
exactly the weakening plan §4.5 wrote down in advance: each node's local validator can only
guarantee that *it* keeps a route, and sixteen individually-safe nodes partitioned the mesh
anyway.

On the mock this says nothing about any model — the mock heuristic blacklists freely. But the
pre-registered partition check is live and will have something to report. If it shows up with
the real model it is reported as a **cost of decentralisation** (plan §9), not patched away.

Evidence: `docs/metric-definitions-A11.md` §4a, commit `e24c689`.

---

## [INFO] 2026-12-01 01:40 — the oracle's tests caught three bugs, all in my own code

Worth recording because A11.6 says nothing downstream of the oracle is scored if its tests
fail, so these would have silently corrupted H6d–f and H7b:

1. `zone.covers()` takes a `Node`, not a position — I passed a position, which raised.
2. A node that is `DOWN` is **removed from `network.graph`**, so the neighbour lookup needed
   a guard: the oracle is asked about every node, including the dead one.
3. My own tests sampled at t = 160 s. By then routes have drifted off the attacker on their
   own and a node that moved away has aged out of its ex-neighbours' TQ windows, so the
   situations the precedence rules exist to separate are no longer present. t = 110 s — one
   TQ window after the fault — is the first moment any of them is observable.

Also measured and recorded: in the committed S6 topology the attacker (0, 80) and the
interference zone (160, 160, r = 100) **never overlap**, so the "next to the attacker *and*
interfered with" precedence rule never fires in S6 at all. It is still tested, synthetically,
because the dataset uses seeds 11–30 and the secondary batch uses other topologies.

Evidence: `tests/test_oracle.py`, commit `e24c689`.

---

## [INFO] 2026-12-01 01:00 — the wake threshold had to be calibrated, and it under-detects the grayhole

My first guess (wake a node when its own probe delivery drops below 0.9) woke **20 of 75
node-observations in the no-fault control**. Calibrated the way amendment A1 calibrated the
recovery rule — on the run where the right answer is "nobody wakes" — the threshold is
**0.5**, which wakes 0 of 75.

**The cost, stated before any real-model data:** a grayhole dropping 30–50 % leaves its
victim at 0.5–0.7 delivery, which can sit *above* the threshold and never wake that node.
So **S5 is expected to be the harder half of H5a, for a measurement reason rather than a
reasoning reason.** Those are different findings and the paper must not conflate them.
Lowering the threshold to catch it would wake nodes in a healthy mesh, which is worse.

Evidence: `docs/decentralised-plan.md` §4.1, `src/agents/local_observation.py`, commit
`4e22810`.

---

## [INFO] 2026-12-01 00:50 — the 28.11 decision is settled: the fallback is not needed

The plan (§8.5) set a decision point for 28.11: if local blacklist semantics could not go
into the routing layer, fall back to a weaker implementation above it. That decision never
happened, because none of the work it depended on had been built.

It is now settled the good way. The routing-layer version is in, and both conditions §8.5
set on touching `src/meshsim/` are met: the **346 existing tests pass unchanged** with no
test file edited, and **three committed centralised runs reproduce identically** on all 44
committed columns (re-verified after every later change).

It was smaller than feared — one membership test on one edge, no second Dijkstra pass.

Evidence: commits `a41e00f`, `e24c689`.
