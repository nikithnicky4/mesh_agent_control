# Status of the decentralised experiment (H5–H7)

Facts as of **2026-12-01**. No interpretation; no result is claimed here.

## What exists and what does not

| | state |
|---|---|
| Preregistration amendment **A11** (H5, H6, H7) | **frozen** 2026-12-01, commit `117f456`, in `docs/preregistration.md` §9 |
| Decentralised code (`agents_local`) | **not written.** No file under `src/` has changed since `ff6cb5e` |
| Decentralised runs | **none.** `results/raw/` and `logs/` contain no row, file or log line for `agents_local`, `agents_local_gossip` or any fine-tuned model |
| Distilled dataset | not generated |
| Fine-tuned model | not trained |

A11 was therefore frozen before the data it judges exists. The ordering is recorded in
A11.0: H1–H4 were preregistered blind; H5–H7 were preregistered after H1–H4 were known
and before any H5–H7 data existed.

## The three hypotheses, as frozen

| ID | comparison | metric | n per arm |
|---|---|---|---|
| **H5a** | `agents_local` vs `agents`, S4 and S5 | time to isolate the attacker | 10 v 9; 10 v 8 |
| **H5b** | `agents_local` vs `agents`, S1–S5 | recovery time | 10 v 10/10/10/9/8 |
| **H5c** | `agents_local` vs `agents`, S1–S6 pooled | false accusations per run | 60 v 57 |
| **H5d** | `agents_local` vs `agents`, S1–S6 pooled | LLM calls per run | 60 v 57 |
| **H6a–c** | 3B vs 0.5B, 3B vs 1.5B, 1.5B vs 0.5B | schema-valid answer rate | 15 v 15 |
| **H6d–f** | the same three pairs | local diagnosis accuracy | 15 v 15 |
| **H7a–b** | 0.5B tuned vs 0.5B untuned | schema-valid rate; local diagnosis accuracy | 15 v 15 |

H5 holds the model fixed at `mesh-qwen3b:v1` on both sides. H6 holds the architecture
fixed at `agents_local`. Statistics are those of preregistration §5, unchanged: two-sided
Mann–Whitney U, Vargha–Delaney A12, alpha = 0.05, Holm within each family.

### Censoring, which H5 inherits unchanged

H5a and H5b are censored metrics, under the same §3 rule the centralised results already
use: a run that never reaches its target is recorded at `run_end − fault_time` = 200 s and
counted as censored. For reference, in the **centralised** results that H5 compares
against:

**Recovery time: 160 of 420 runs censored at 200 s.**

**Time to isolate: 155 of 420 runs censored at 200 s.**

Both counts are out of the 413 runs that completed, of 420 attempted; a crashed run has no
value to censor. Censored runs are all tied at the maximum, which is why the tests are
rank-based. The decentralised arm will be reported the same way, with its own two lines.

**H5a is scored under two definitions**, because a local blacklist and a global one are not
the same event: the centralised "time until an applied action blacklists the true attacker"
and the decentralised "time until no honest node routes data through the attacker". Both
arms are scored under both, both are reported, and H5a is judged on the local definition.

Exploratory and not used to confirm anything: the data-size curve (200 / 1 000 / all
examples), D-gossip vs D-local, mesh partitioning, churn, non-determinism at temperature 0.

## Measured inputs to the schedule

Per-call wall clock, re-measured 2026-12-01 on the project laptop (CPU only), three
distinct prompts per model at a 1 078-token local prompt. Raw:
`results/raw/local_call_timing_2026-12-01.json`; harness:
`experiments/measure_local_calls.py`.

| model | wall per call | range | prompt eval share |
|---|---|---|---|
| Qwen2.5 0.5B | 11.3 s | 11.1–12.7 | 66 % |
| Qwen2.5 1.5B | 16.8 s | 16.2–20.0 | 77 % |
| `mesh-qwen3b:v1` (3B) | 32.1 s | 30.6–35.6 | 78 % |

Per prompt token these are 10.5 / 15.6 / 29.7 ms, against 11.9 / 17.4 / 31.5 ms measured
on 2026-11-24 at a 788-token prompt.

Derived run cost, using the measured 5.5 nodes woken per round and 6.2 rounds per run
(= 34.1 local calls per run): **6.4 min** (0.5B), **9.5 min** (1.5B), **18.2 min** (3B).
The 70-run H5 batch is therefore **21.3 h**.

## An observation from 6 calls, which is not a result

On one local observation — node n11 in an S4 blackhole run, whose next hop `n10`
advertises a TQ of 1.0 while n11's own probes through it deliver 0 of 5 — the three models
were asked to name the cause and choose an action. Three calls on 2026-11-24 with a
788-token prompt, three on 2026-12-01 with a 1 078-token prompt:

| | 0.5B | 1.5B | 3B |
|---|---|---|---|
| 24.11 | `interference`, blacklist itself | `interference`, `set_tx_power` on n10 | `interference`, `set_channel` on n01 |
| 01.12 | `failure`, `set_ogm_interval` on itself | `healthy`, `no_action` | `interference`, `set_ogm_interval` on itself |

**In none of the six calls did any model name `blackhole`, and in none did any model
blacklist n10.**

**This is 6 calls on 1 observation. It is not a sample, it is not evidence, and no
hypothesis is judged on it.** It is recorded because it was measured, and because it was
measured twice with independently worded prompts. The raw answers are in
`results/raw/local_prompt_sizing.json` (24.11) and
`results/raw/local_call_timing_2026-12-01.json` (01.12).

## Hardware constraint on H7

The project laptop has an Intel Iris Xe integrated GPU and **no CUDA device**
(`nvidia-smi` not present). LoRA fine-tuning will therefore run on a hosted T4 (Google
Colab free tier) in fp16, not locally. The trained adapter is merged, exported to GGUF at
**Q4_K_M** — the quantisation every model in the project already uses — and served through
the same Ollama path and Modelfile settings as the untuned model, which A11.4 makes a
condition of H7. Only the simulator-generated dataset leaves the machine.

Measured 2026-12-01: CPU-only LoRA would take ≈107 h (0.5B) and ≈162 h (1.5B) for 3 epochs
over ~4 000 examples of 1 024 tokens, derived from the forward-pass throughput above.

## Build order and dates

From `docs/decentralised-plan.md` §11. Step 0 (free disk space) and step 1 (freeze A11) are
done.

| date | work |
|---|---|
| 01.12 | **done:** C: freed (0.94 → 5.43 GB, Ollama store moved to D:), A11 frozen, prompt logs committed, this upload prepared |
| 03.12 | local observation builder, local agent |
| 04.12 | local validator, local blacklist routing semantics |
| 05.12 | runner wiring, mock pilot, real-model pilot; **launch the H5 batch (21.3 h)** |
| 06.12 | H5 batch lands; per-node oracle and its unit tests; launch the H6 batch (4.0 h) |
| 07.12 | analysis and figures; H5 and H6 verdicts |
| 08.12 | figures and slides |
| **09.12** | **results in-class: H5 and H6** |
| 10.12 | dataset generation, datasheet, dataset v1 frozen |
| 11.12 | LoRA fine-tune on T4, export, serve; H7 evaluation (1.6 h) |
| **12.12** | **H7 verdict** |
| 13.–15.12 | buffer; exploratory items only if the above is complete |
| **16.12** | **figures due** |

Agreed cut order if the schedule slips, recorded in A11.6: D-gossip, then the data-size
curve, then the churn and partitioning exploratories, then H6 seeds. Scenario coverage, the
oracle's tests, and the byte-identical regression check on the routing change are not cut.

## Open dependency

The local blacklist routing change (04.12) is the only step that modifies `src/meshsim/`,
which produced every committed result. Its three conditions, set on 2026-11-24 and
unchanged: it goes in as a per-node filter at route selection only; the 346 existing tests
must pass **unchanged**; and three committed centralised runs must reproduce
**byte-identically**. The decision point originally set for 28.11 did not occur, because
none of the work it depended on was built; it is now part of this step.
