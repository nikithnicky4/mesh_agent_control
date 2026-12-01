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

## Pilot review — S6 done, S5 running, S4 queued

**The one-line version: the 3B local agent answered `blackhole` + `blacklist_neighbor` on
all 87 calls of the S6 run, without exception.** That is a result, not a bug, and nothing
in the prompts, thresholds or metrics has been touched. Full reasoning in `docs/FLAGS.md`.

| question | answer (S6, seed 1) |
|---|---|
| Schema-valid answers? | **Yes, 87/87.** 0 malformed, 0 unparseable, and **0 illegal targets** — the 3B always named one legal node. The spot checks had made me doubt this. |
| Calls per run vs ~31 | **87.** Far above estimate. 12 decision points × **7.25 nodes woken** (I had measured 4.5 for S6). Blacklisting breaks routes, which wakes more nodes — a feedback loop I had not modelled. |
| Which validator checks fire | **72 of 87 actions refused.** `duplicate` 44, `keeps_route` 28, `target` **0**. Without the validator this run would have collapsed — the decentralised echo of H4. |
| **Did any node blacklist the attacker n10?** | **Yes — 15 s, uncensored** (local definition 20 s), where the centralised arm was censored at 200 s in every S4 and S5 run. **But see the warning below.** |
| `mesh_partitioned`? | **Yes (1).** Exactly the §4.5 weakening, now with a real model, not just the mock. |
| Crashes | **None.** 0 apply errors. |

**The warning that must travel with the isolation result.** It isolated the attacker
because it was blacklisting *nearly everyone*: **14 false accusations**,
`false_accusation_blast` 0.875, mesh partitioned. Reporting "the decentralised arm isolates
the attacker" without that sentence beside it would be the most misleading thing we could
write.

**What it means so far.** Making the information local did not make the inference happen.
It changed the *failure mode*: the centralised 3B blamed the **endpoint** of the failing
paths; the decentralised 3B blames **whichever neighbour it is looking at**. Both are
credit-assignment failures. This is the single strongest argument yet for H7 — the rule
"high TQ to my next hop **and** my own probes through it fail" is short and learnable, and
six measured calls plus 87 more now say no untuned small model applies it.

**Still open:** S4 is the real test of the diagnosis metric, because there the oracle *does*
say `blackhole`. If accuracy is still 0.0 in S4, I will suspect my scoring again rather
than the model.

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
