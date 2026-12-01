# STATUS — where the project is right now

**Last updated: 2026-12-01 02:35.** Read `docs/FLAGS.md` next: it holds every problem,
surprise and decision, newest first.

**Deadline:** complete results by end of Wednesday **02.12**. Then the paper.
Lectures: 09.12 Results & Discussion writing, 16.12 figures due.

---

## Right now

**Running:** the real-model pilot — 3 runs of `agents_local` at `mesh-qwen3b:v1`
(S4 blackhole, S5 grayhole, S6 overlap, seed 1, 300 s) into `results/raw/pilot-local/`.
Started 02:18, ETA ~03:11 (~53 min at the measured 34.3 s/call).

**Doing while it runs:** only work that does not touch the CPU or Ollama, so the pilot's
calls-per-run measurement stays valid. That means documentation and the GPU guide.

**Next, the moment the pilot lands:**
1. Review it against the step-2 checklist (below) and write the findings here.
2. If it shows a bug in *our* code → fix, add a test, rerun, flag. If it shows the model
   diagnosing badly or never isolating the attacker → **that is a result**, recorded as
   such, and nothing in the prompts, thresholds or metrics is touched.
3. Launch **P1 (H5)**: `agents_local` at 3B, S1–S6 + N0 × seeds 1–10, into `results/raw/`.

---

## One decision only you can make

**[DECISION NEEDED] a GPU would cut the matrix from ~a day to ~an hour.** I verified in the
code that simulated time does **not** advance while an LLM call is in flight, so the
hardware cannot change any behavioural result — which makes moving to a GPU legitimate
rather than a shortcut. See `docs/GPU-RUN-GUIDE.md` for step-by-step instructions and
`docs/FLAGS.md` for the evidence.

I am **not** waiting on this. Laptop runs start as soon as the pilot finishes. Whichever
finishes first counts, and no single cell will ever be split across two machines.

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

## Pilot review checklist (to be filled in when it lands)

| question | answer |
|---|---|
| Schema-valid answers from the real model? | *pending* |
| Calls per run vs the ~31 estimate | *pending* |
| Which local-validator checks fire, how often | *pending* |
| **Did any node blacklist the attacker n10?** (the H5a question) | *pending* |
| `mesh_partitioned` with the real model? | *pending* |
| Crashes | *pending* |

---

## Plan to the deadline

Priority order, and what gets cut first if time runs short.

| P | item | state | compute |
|---|---|---|---|
| **P1** | **H5** — `agents_local` at 3B, S1–S6 + N0 × seeds 1–10 (70 runs) | next, after the pilot | ~21 h laptop / ~1 h GPU |
| **P2** | **H6** — `agents_local` at 0.5B and 1.5B, S2/S4/S6 × seeds 1–5 (30 runs) | queued | ~3.4 h laptop |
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
