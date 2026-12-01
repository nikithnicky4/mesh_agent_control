# STATUS — where the project is right now

**Last updated: 2026-12-01 23:10.** Read `docs/FLAGS.md` next: it holds every problem,
surprise and decision, newest first.

**Deadline:** complete results by end of Wednesday **02.12**. Then the paper.
Lectures: 09.12 Results & Discussion writing, 16.12 figures due.

---

## RECOVERY — where the last session stopped, and what I did about it

The previous session was cut off by a usage limit at roughly **03:00**. Nothing was broken
and nothing was half-written. What follows is every question answered from the files, not
from memory.

### a) Did the pilot finish? Yes — all three runs, `status=ok`

All three pilot runs completed and are committed (`eb77f64`). **No partial or half-written
run file exists anywhere**; the manifest's three `ok` entries match the three CSVs exactly.

| | **S4** blackhole | **S5** grayhole | **S6** interference+grayhole |
|---|---|---|---|
| LLM calls / run | **98** | **13** | **87** |
| decision points | 12 | **3** | 12 |
| nodes woken per round | 8.17 | 4.33 | 7.25 |
| **schema-valid answers** | **98/98** | **13/13** | **87/87** |
| validator refusals | **82** — `duplicate` 66, `keeps_route` 16, `target` **0** | **1** — `keeps_route` 1 | **72** — `duplicate` 44, `keeps_route` 28, `target` **0** |
| **attacker n10 blacklisted?** | **yes**, 15.0 s (local def.), uncensored | **yes**, 25.0 s, uncensored | **yes**, 20.0 s, uncensored |
| **false accusations** | **15** | **11** | **14** |
| `false_accusation_blast` | **0.9375** | 0.6875 | 0.875 |
| `mesh_partitioned` | **yes** | no | **yes** |
| crashes / apply errors | **0** | **0** | **0** |
| wall clock | 1 205 s | 177 s | 1 176 s |

**The headline, now across all three runs rather than one.** I re-read every prompt log.
The 3B answered

> `{"cause": "blackhole", "action": {"kind": "blacklist_neighbor", "target": ...}}`

on **198 of 198 calls**, in all three scenarios, without a single exception. Never
`healthy`, never `no_action`, never any other cause or action kind. **This is a result, not
a bug.** No prompt, threshold or metric has been touched, and none will be.

**S4 settles the scoring question, and the metric is fine.** You were right that S4 is the
real test. There `local_diagnosis_accuracy = 0.2857` — **28 of 98**, not zero. So the
metric does score a correct answer when the oracle says `blackhole`, and the `0.0` in S5
and S6 is arithmetic, not a bug: those scenarios' oracle never says `blackhole`, and
`blackhole` is the only thing the model ever says. **I did not need to change the scoring,
and I did not.**

**The sentence that must always travel with the isolation result.** All three runs isolated
the attacker, uncensored, where the centralised arm was censored at 200 s in every S4 and
S5 run. **That is not a success.** It hit the attacker because it was blacklisting almost
everybody: 11–15 false accusations per run, blast radius up to 0.94, and the mesh
partitioned in two of three runs. Reporting the isolation time on its own would be the most
misleading thing this project could publish.

### b) Was A12 committed? No — so I wrote it, before any run

**It was not committed.** The amendments stopped at A11. The previous session had written
`experiments/model_digests.py` and captured the laptop's four digests, but both sat
**untracked** — the amendment itself did not exist.

**Written and committed: `3e42b08`, 2026-12-01 at 12:03:28** — before the H5 batch was even launched (12:04:38) and 12 minutes before its first row (12:15:33). Legitimate on exactly the
terms your brief set, and verified at the moment of writing: `results/raw/all_runs.csv`
holds 413 rows and **zero** are `agents_local`. The gate needs **both** halves — identical
fixed-prompt answers **and** identical weight digests, all four models — and if either
fails for any one model, everything stays on the laptop.

### c) Did H5 start? No — it had not. It is running now

**Zero `agents_local` rows existed in `results/raw/` outside `pilot-local/`.** The
controllers present were `best_static` 70, `fixed` 70, `rules` 70, `single_agent` 70,
`agents` 67, `agents_no_validator` 66 — 413 rows, all centralised, all from `ff6cb5e`.

**H5 launched 12:28**, PID 10356, detached, resumable, 70 runs into `results/raw/runs/`.
First row timestamp will be ~12:48. Progress: `logs/h5_batch.log`.

### d) Guides and dataset

| | state |
|---|---|
| **GPU-RUN-GUIDE** digest comparison | **Done now.** Step 4 split into 4a answers / 4b digests / 4c machine label. It also quoted a success string the tool never prints (`ALL FOUR IDENTICAL` vs the real `ALL FOUR MODELS BYTE-IDENTICAL`) — fixed, because a guide you follow at 02:00 must match the output exactly. |
| **LORA-GUIDE** fixes | **Not done.** Next after this entry. |
| **Dataset** | **Not generated.** `results/dataset/` does not exist. `experiments/build_dataset.py` exists (committed `b77b9b4`) but has never been run. |

### e) Uncommitted work — all of it finished and committed, none reverted

Everything the last session left behind was complete work that had simply not been
committed. Nothing was discarded.

| what | where it went |
|---|---|
| 3 pilot CSVs, 3 run logs, 3 prompt logs, manifest, combined CSV | `eb77f64` |
| `experiments/model_digests.py` + laptop digests | `eb77f64` |
| amendment A12, `env_machine_label` + 3 tests, GPU guide | `3e42b08` |
| batch console transcripts leaking into the tree | `.gitignore`, commit after `3e42b08` |

**One thing I caught by watching the first 12 seconds.** The batch's own stdout file sat
untracked in `logs/`, so run.py's first line was *"the working tree has uncommitted changes
… `env_git_dirty=True` in every row"*. I stopped the batch, gitignored the transcripts and
relaunched from a clean tree. **Zero rows had been written**, so no data was affected — but
all 70 H5 rows would otherwise have been unable to name the commit that produced them.

**Tests: 405 passing** (402 before, +3 for the machine label). No existing test file edited.

---
## Right now

**The matrix is complete. Every preregistered hypothesis except H7 now has a verdict.**
The Scheduled Task ran the whole chain while nobody was at the machine: H5 finished
**20:18**, the 0.5B arm started **20:24** and finished **21:24**, the 1.5B arm finished
**22:43**. Both H6 arms: **0 failed, empty stderr**.

| | runs | when |
|---|---|---|
| **H5** `results/raw/runs/` | **70/70** | 12:04 → 20:18 |
| **H6 0.5B** `results/raw/h6-05b/` | **15/15** | 20:24 → 21:24 |
| **H6 1.5B** `results/raw/h6-15b/` | **15/15** | 21:24 → 22:43 |

### The verdicts

| | verdict | the number that decides it |
|---|---|---|
| **H1** | **SUPPORTED** | S6 diagnosis 0.83 vs 0.00, A12 = 1.00 |
| **H2** | REFUTED | 8 of 10 comparisons |
| **H3** | REFUTED | `agents` never blacklisted the attacker: 0/9 S4, 0/8 S5 |
| **H4** | **SUPPORTED** | unsafe changes 0 vs 32, A12 = 0.14 |
| **H5a** | **SUPPORTED** | isolate S4 **15 s vs 200 s censored**, A12 = 0.00 |
| **H5b** | REFUTED | 2 of 5 medians in the predicted direction |
| **H5c** | **REFUTED** | false accusations **9 vs 0**, p = 9.0 × 10⁻⁷, A12 = 0.755 |
| **H5d** | SUPPORTED | 41 vs 17 LLM calls (a cost statement) |
| **H5** | **NOT SUPPORTED** | H5a supported **and** H5c refuted |
| **H6** | **NOT SUPPORTED** | validity is **not monotonic**: 3B 1.00, 1.5B 0.41, 0.5B 1.00 |
| **H7** | not evaluated | needs the tuned 0.5B |

**H5 in one sentence.** Moving the agents into the nodes made isolation dramatically
faster — the centralised arm never isolated the attacker at all — but it does it by
blacklisting most of the mesh: **44 of 60 fault runs ended with the mesh partitioned**,
against **0 of 57** centralised. That is the paper's central decentralised result and it
is a negative one. Do not report the isolation time without it.

**H6 in one sentence.** Capability does **not** fall monotonically with size. The 1.5B is
the worst of the three at emitting a legal answer (0.41), worse than the 0.5B (1.00),
because it returns `{"cause":"healthy","action":{}}` — legal cause, **no `kind` field** —
in 454 of 770 answers.

**The thing to be most careful about when you present this.** The H6 accuracy panel shows
the **0.5B scoring highest** (0.61 vs the 3B's 0.00). It is an artefact and the figure now
says so on its face. Every arm emits a near-constant cause: the **3B said `blackhole` on
2 365 of 2 365 calls** and the **0.5B said `interference` on 769 of 769**. So that metric
measures how often one fixed label happens to match the per-node oracle in a fixed
scenario mix, not diagnosis. Evidence: `results/analysis/cause_labels.csv`.

### Two defects found and fixed before any of these numbers were trusted

Both only became visible once all three arm directories were analysed in one pass, and
both would have put a wrong number in the paper. Each is now pinned by a test that was
checked to fail without the fix.

1. **H5 was pooling all three models.** Its selections had no `model=` filter, so the
   0.5B and 1.5B `agents_local` rows entered H5's own cells and one H5b comparison flipped
   from "not supported" to "refuted". A11.2 fixes H5's model at 3B precisely so that
   architecture is not confounded with model size. H5's verdicts are now identical whether
   or not the other arms are loaded — and `fig_decentralised.png` is byte-identical too.
2. **The manifest was counted three times.** An arm directory has no manifest inside it,
   so each one fell back to the main `results/raw/manifest.jsonl`; its 7 incomplete runs
   were reported as **21**. Back to 7.

### Checked, because you asked for it first

- **S4 diagnosis accuracy for the 3B is not 0.** Median **0.297**, range 0.111–1.000, over
  the full 10 runs. The scoring is sound; the 0.00 elsewhere is arithmetic, because
  `blackhole` is the only thing the 3B ever says.
- **No data is missing.** There are 70 run CSVs but only 45 prompt logs, because the local
  agents are event-triggered: the wake trigger never fired in N0 (0 of 10 runs, 0 calls)
  and fired in only 2 of 10 S1 and 3 of 10 S3 runs. Diagnosis accuracy is *undefined*
  there, not zero.
- **The local validator reported 0 unsafe changes applied** in the same 44 runs where the
  mesh partitioned. It cannot ask whether the mesh stays connected, only whether *it*
  keeps its own route. That is the decentralised echo of H4 and belongs in the discussion.

### Running now, and what is waiting for you

- **Offline baseline** — the three untuned models over the frozen 300-row subset
  (`offline_subset_v1`, sha `9f521e88…`). Started once H6 finished so it never competed
  for Ollama. Writes `results/analysis/offline_eval.csv`; resumable, keyed on model.
- **Waiting on you: the four `.gguf` files.** Drop them on the **Desktop**
  (`C:\Users\Nicky\Desktop\`) with these exact names, then run the script — nothing else
  is needed:

  | file | becomes | required |
  |---|---|---|
  | `mesh-qwen05b-all-q4km.gguf` | `mesh-qwen05b-tuned:v1` | **yes** |
  | `mesh-qwen05b-base-q4km.gguf` | `mesh-qwen05b-base:v1` | **yes** (the control) |
  | `mesh-qwen05b-1000-q4km.gguf` | `mesh-qwen05b-1000:v1` | no (curve) |
  | `mesh-qwen05b-200-q4km.gguf` | `mesh-qwen05b-200:v1` | no (curve) |

  ```
  powershell -File scripts\build_and_run_h7.ps1
  ```

  It refuses to start without **both** required files — without the pipeline-base
  control, any H7 result can be explained away as a quantiser difference. It also refuses
  while an H5/H6 runner is alive, H7's run directories are per model so tuned and untuned
  0.5B rows cannot collide, and when it finishes it **prints the exact final analysis
  command with every arm directory named** (an arm left off the command line is silently
  absent from the results rather than an error). Dry-run clean at 23:04; use
  `-GgufDir <path>` if you put them somewhere else.

```
powershell -File scripts\mesh_watchdog.ps1 -Status     # the queue: should be all done
python -m experiments.analyze --runs results\raw\runs results\raw\h6-05b results\raw\h6-15b
start results\figures\fig_decentralised.png            # the four-panel H5 figure
start results\figures\fig_model_size.png               # H6, with the caveat printed on it
```

---

## Timeline to the final package

**Everything below runs by itself unless the row says "Nikith".** Times are from the
measured pace (11.3 min/run), not from the plan.

| when | what | who | gate |
|---|---|---|---|
| now → **~20:30 Tue** | **H5**, 70 runs at 3B | automatic | — |
| ~20:30 → **~00:30 Wed** | **H6**, 0.5B then 1.5B, 15 runs each | automatic (`run_h6_after_h5.ps1`) | H5 done; each arm committed before the next starts |
| **~00:30 Wed** | analysis, figures, tables rebuilt; **H5 and H6 verdicts read** | me | both batches complete |
| → ~04:00 Wed | **offline baseline**, 3 untuned models × the frozen 300 rows | me | H6 done, so Ollama is free |
| Wed daytime | **results package**: `python -m experiments.final_package` — one command | me | — |
| **end of Wed 02.12** | **DEADLINE — complete results, centralised + decentralised** | — | ✅ ahead of schedule |
| any time from now | **LoRA training on Kaggle** (~1 h unattended) | **Nikith** | dataset frozen ✅ |
| when the `.gguf` files land | H7: build → 2×15 runs → offline eval, one command | me | `build_and_run_h7.ps1` refuses while H5/H6 run |
| 09.12 | **Results & Discussion in class** | Nikith | cheat sheet ready |
| 16.12 | **figures due** — `git tag upload-final`, zip | me | — |

**Pace is better than projected:** 7.2 min/run measured over 24 runs, against the 11.3 I
estimated from the pilot. H5 lands this evening rather than after midnight.

**H6's two models are verified, not assumed.** I sent one real local-agent prompt through
`mesh-qwen05b:v1` and `mesh-qwen15b:v1` end to end: both answered, both schema-valid, both
parsed. So the derived Modelfiles, the serving settings and the prompt path all work — the
overnight run will not discover a broken model at 00:30.

**The one thing that is not automatic:** the LoRA training. Everything else fires on its
own, including the H5→H6 handoff at 01:15 when nobody is awake.

**What happens if the laptop sleeps or a run crashes:** nothing is lost. Every finished run
is its own file and a rerun skips it; the chain script resumes H5 up to three times before
moving on. The cost is hours, not data.

---

## LORA-GUIDE ready — Nikith: run it

**The gate is open.** `docs/LORA-GUIDE.md` said it was not ready until the dataset was
frozen. It now is: `results/dataset/dataset_v1.jsonl.gz`, 14 343 rows, SHA-256
`862179fd063bf18d2e6ebd10d0df002bd99e872b547f9ff9f1f2671f7cd59926`, committed with its
datasheet **before** any training — which is the property that makes H7 reportable at all.

**This is not urgent and it does not block anything.** It runs on a Kaggle GPU, so it does
not compete with the laptop; you can do it tonight, tomorrow, or at the weekend. H7 is
09.12–16.12 work. But it is the one step on the critical path that **only you can do**, so
it is here rather than buried in a guide.

**What it costs you:** about 20 minutes of attention, then ~1 hour unattended.

**Before you start, in the project folder:**

```
.venv\Scripts\python.exe -m experiments.dataset_unpack
```

That expands the dataset from its 1.56 MB archive and **refuses to write anything that is
not the frozen file**, so if it succeeds you are holding the right data. Then follow
`docs/LORA-GUIDE.md` from step 1.

**Three things in that guide I changed today, so do not work from an older copy:**

1. **The library versions are pinned exactly** and there is a 10-second step 3b that
   asserts the call signatures before you spend an hour training. The old guide said
   `trl>=0.9`, which today installs a version where the training cell **cannot run** —
   you would have hit a `TypeError` with the session clock going.
2. **llama.cpp is built with CMake.** `make llama-quantize` cannot work any more; the old
   cell hid that failure and you would have discovered it later with "file not found".
3. **Four `.gguf` files come back, not three.** The extra one is the *untuned* model
   through the same pipeline. It is the control that separates the tuning effect from a
   quantiser difference — without it a sceptic can explain away any H7 result.

**If step 3b's assertions fail, stop and send me the printed versions.** Do not adjust the
call to match whatever pip installed.

---

## What needs you — one thing, and it is not urgent

**Run the LoRA training on Kaggle** (section above). Everything else is decided and running.

**Decisions you made, now in force:**

1. **No GPU for evaluation.** H5 and H6 are laptop-only; Kaggle trains LoRA adapters and
   nothing else. Recorded in `docs/FLAGS.md` with the exact ordering evidence — A12 was
   committed at **12:03:28**, the batch launched at **12:04:38**, the first row landed at
   **12:15:33**, and `git ls-tree` at A12's own commit shows **413 run files, none of them
   `agents_local`**. The A12 gate was never run, because it was never needed.
2. **Stratified subset approved.** 300 of 2 595 test rows, strata = cause × scenario, seed
   20261201, frozen and committed **before any model was evaluated**, with a SHA-256 of the
   row-id list. The same 300 rows for every model. Checked and **not a deviation**: A11
   never mentions an offline test set — H5, H6 and H7 are all judged on simulation runs,
   and A11.4 calls the dataset's table "a deliverable on its own".
3. **H7 filenames cannot collide**, proven by dry run: all three 0.5B arms want
   `4x4_grid_S4_agents_local_seed01`, so each runs into its own directory.
4. **The partition result stays exploratory**, and now says so on the figure itself, in the
   raw results table, and in the cheat sheet — together with the fact that it was computed
   after the fact from committed raw data.
5. **The H7 pipeline is built and waiting.**

**Two standing notes:** keep the laptop plugged in with the lid open until ~05:30
Wednesday; and "A12" means both the amendment and the Vargha–Delaney effect size A₁₂ — say
the word and I will rename the amendment to A12-GPU.

---

## What today has already produced

| | what | why it mattered |
|---|---|---|
| ✅ | **A12 committed** before any H5/H6/H7 row existed | the only window in which it could be written honestly |
| ✅ | **H5 running**, H6 queued behind it automatically | the handoff falls at ~01:15 Wednesday, when nobody is awake |
| ✅ | **Dataset v1 frozen + hashed**, 14 343 rows, datasheet committed | before any training, as the brief requires |
| ✅ | **The schema-valid rate**, which was never recorded | H6a–c and H7a are judged on it; they were uncomputable |
| ✅ | **The local isolation metric** recovered from packet evidence | H5a, and with it the whole H5 verdict, was uncomputable |
| ✅ | **The H6 run_id collision** found before running it | H6 would have produced 0 rows, or overwritten H5's |
| ✅ | **LoRA guide** pinned to versions verified against the actual wheels | the old guide could not have run at all on today's trl |
| ✅ | **Figures**: zeros visible, ranges shown, 3 new decentralised figures | a zero bar read as "no data" |
| ✅ | **A new result, at zero compute cost**: without the validator the mesh splits in **34 of 56** runs; with it, **0 of 57** | recovered from packet logs we already had |

**Tests: 450 passing.** Everything pushed.

---

## Done

| | what | evidence |
|---|---|---|
| ✅ | Preregistration **A11** (H5, H6, H7) frozen before any decentralised code ran | `docs/preregistration.md` §9, commit `117f456` |
| ✅ | **Prompt logs committed** — 135 real-model logs, 2 650 calls, the count reconciles exactly | commit `4118d09` |
| ✅ | **02.12 upload** — raw results table (420 rows incl. 7 crashed), H1–H4 statistics, Wilson CIs, H5–H7 status note | `docs/upload-2026-12-02/`, tag `upload-2026-12-02` |
| ✅ | **Disk unblocked** — Ollama store moved to D:, C: 0.94 → 5.43 GB, all four models verified byte-identical after the move | `docs/decentralised-plan.md` §10.5 |
| ✅ | **The decentralised arm built** — local view, local agent, local validator, per-node blacklist in the routing layer | commit `a41e00f` |
| ✅ | **The 28.11 decision settled** — routing-layer version works, weaker fallback not needed; 346 tests unchanged, 3 committed runs byte-identical | `docs/FLAGS.md` |
| ✅ | **Four A11 metric definitions** + the **per-node oracle** (16 tests, written before anything is scored from it) | commit `e24c689`, `docs/metric-definitions-A11.md` |
| ✅ | **Wake threshold calibrated** on the no-fault control, with the expected grayhole weakness written down in advance | `docs/decentralised-plan.md` §4.1 |
| ✅ | **Timing re-measured** after the disk fix | commit `4e22810` |

**Tests: 402 passing**, no existing test file edited. Everything pushed to the private repo.

---

## Pilot review — complete, all three runs

**The per-run numbers are in the RECOVERY table at the top of this file.** What is here is
the reading of them, which the paper needs and the table cannot carry.

**The one-line version: the 3B local agent answered `blackhole` + `blacklist_neighbor` on
198 of 198 calls, across three scenarios, without a single exception.** A result, not a
bug. Nothing in the prompts, thresholds or metrics has been touched.

**The scoring question is closed, and the metric was right.** S4 was the real test, because
there the oracle *does* say `blackhole`. `local_diagnosis_accuracy = 0.2857` there — 28 of
98 — so the metric scores a correct answer when one occurs, and the `0.0` in S5 and S6 is
arithmetic. I suspected my own scoring, checked it, and it was fine.

**What it means.** Making the information local did not make the inference happen. It
changed the *failure mode*: the centralised 3B blamed the **endpoint** of the failing paths
and blacklisted nine victims; the decentralised 3B blames **whichever neighbour it happens
to be looking at**. Both are credit-assignment failures; the local one is merely cheaper to
be wrong about. This is the strongest argument yet for H7 — the rule "high TQ to my next
hop **and** my own probes through it fail" is short and learnable, and 198 calls now say no
untuned 3B applies it.

**Why S5 is a wake limit and not a reasoning limit — the single most important caveat.**
S5 made **13 calls in 3 decision points**, against S4's 98 in 12. The agent was barely ever
asked. A grayhole drops *some* packets, so a node's local anomaly trigger mostly does not
fire, and a node that never wakes makes no call and can be neither right nor wrong. Any S5
number is therefore a statement about **when the agent is woken**, not about how well it
reasons. This sentence goes next to every S5 figure in the paper.

**The cost finding that changed the schedule.** 87–98 calls per run against the plan's ~31,
because blacklisting breaks routes and broken routes wake more nodes — a feedback loop the
plan did not model. 7.25–8.17 nodes woken per round against the 4.5 measured on the mock.
This is what amendment A12 exists to answer.

## Plan to the deadline

Priority order, and what gets cut first if time runs short.

| P | item | state | compute |
|---|---|---|---|
| **P1** | **H5** — `agents_local` at 3B, S1–S6 + N0 × seeds 1–10 (70 runs) | **RUNNING** from 12:28, PID 10356 | ~12.5 h laptop |
| **P2** | **H6** — `agents_local` at 0.5B and 1.5B, S2/S4/S6 × seeds 1–5 (30 runs) | queued, starts when H5 ends | ~4 h laptop |
| **P3** | **Dataset** — per-node ground truth, seeds 11–30, no LLM; dedup; **80/20 split frozen and hashed before any training** | queued | < 1 h |
| **P4** | Offline accuracy of untuned 0.5B / 1.5B / 3B on the frozen test set | queued | CPU, hours |
| **P5** | **LoRA** notebook + `docs/LORA-GUIDE.md`, then H7 runs when the tuned model comes back | queued | GPU (yours) |
| **P6** | Results package — tables, figures, cheat sheet, final tag and zip | centralised figures first | — |

**Cut order if time runs short** (each cut flagged here *before* I do it):
D-gossip → data-size curve (keep only "all") → churn/partition exploratory → 1.5B LoRA →
teacher rationales → fewer H6 seeds. **Never cut H5 or the frozen test set.**

---

## Things already known that the paper must say

- **H3 was refuted**: the centralised agents never blacklisted the real attacker — 0 of 9
  S4 runs, 0 of 8 S5 — while `rules` found it 10 of 10 in 10 s. H5 exists because of this.
- **Two spot checks, six calls, two prompt phrasings: no model has ever named the
  blackhole** on the one local view where the answer is unambiguous. If H5a is refuted,
  that is where the explanation starts, and plan §9 already commits to reporting it with
  the same prominence as H3.
- **S5 is expected to be the harder half of H5a for a measurement reason** (the wake
  threshold under-detects a grayhole), not a reasoning reason. The paper must keep those
  apart.
- **The local validator cannot check mesh connectivity**, only "I keep a route". The mock
  run partitioned the mesh. That is a reported cost of decentralisation, not a bug.
