# LLM cost and wall-clock estimate — 2026-11-17

> **Superseded in part on 2026-11-21.** The model has since been chosen and measured on
> real prompts, and two numbers below turned out to be wrong: the token counts in §1 are
> a tokenizer-independent estimate that undercounts the real prompt by about 1.5x, and
> the throughput rows in §2 were optimistic for this machine. §6 has the measured
> figures and is the one to quote. §1's *call* counts are unaffected.

Which provider can carry the main runs, and how long they will take. The call and token
counts here are **measured**, not estimated: the whole confirmatory and secondary matrix
was executed on the mock backend, which drives the identical control loop and builds the
identical prompts, so only the throughput of the model itself is unknown.

## 1. What one full pass costs, measured

Primary: 4×4 grid × 6 scenarios × 10 seeds × 3 LLM arms = 180 runs.
Secondary: 3 topologies × 3 scenarios × 5 seeds × `agents` = 45 runs.

| batch | arm | runs | calls | calls/run | busiest run | retries | prompt tokens |
|---|---|---|---|---|---|---|---|
| primary | `agents` | 60 | 810 | 13.5 | 35 | 234 | 1 795 279 |
| primary | `agents_no_validator` | 60 | 725 | 12.1 | 25 | 27 | 1 493 403 |
| primary | `single_agent` | 60 | 288 | 4.8 | 12 | 0 | 671 571 |
| secondary | `agents` (3×3) | 15 | 139 | 9.3 | 34 | 31 | 235 136 |
| secondary | `agents` (5×5) | 15 | 176 | 11.7 | 35 | 52 | 530 914 |
| secondary | `agents` (random) | 15 | 191 | 12.7 | 34 | 47 | 424 680 |

**One full pass: 2 329 calls, 5 151 000 prompt tokens, 125 000 completion tokens.**
Mean per call: **2 212 prompt tokens, 54 completion tokens** — a long-input,
short-output workload, which matters below because prompt processing dominates.

The ceiling the A4 budget permits is **6 660 calls** (36 per run for the two pipeline
arms, 12 for `single_agent`, 36 for the secondary runs). The measured figure is a third
of that because the anomaly trigger does not fire 12 times in most runs.

**The load is extremely uneven across scenarios** (calls per run, all LLM arms pooled):

| S1 | S2 | S3 | S4 | S5 | S6 |
|---|---|---|---|---|---|
| 2.0 | 23.9 | 2.3 | 4.1 | 4.4 | 24.0 |

S2 and S6 account for about four fifths of the whole bill, because interference persists
for the rest of the run and keeps the trigger firing until the decision budget is spent.
S1 and S3 are nearly free for the same reason they are weak scenarios (amendment A8):
they rarely wake a controller at all.

## 2. Local model via Ollama — unlimited, but this machine has no GPU

The recorded machine (`results/raw/environment.json`): 12 logical cores (Intel 12th-gen
mobile), 15.7 GB RAM, **integrated Intel Iris Xe graphics only**. Ollama has no CUDA or
ROCm path here, so inference is CPU-only, and 12th–14th gen consumer Intel chips
generally lack AVX-512, which is the instruction set that most accelerates *prompt*
processing ([InsiderLLM](https://insiderllm.com/pdfs/cpu-only-llms-what-actually-works.pdf)).

Wall clock, parameterised by throughput, for the measured 2 329 calls and for the 6 660
ceiling:

| prompt tok/s | gen tok/s | s per call | one pass | worst case | plausible for |
|---|---|---|---|---|---|
| 20 | 6 | 120 | **77 h** | 221 h | 7–8B Q4, no AVX-512 |
| 50 | 10 | 50 | **32 h** | 92 h | 3–4B Q4 |
| 150 | 20 | 17 | **11 h** | 32 h | 1–2B Q4, favourable |
| 1 500 | 50 | 2.6 | 1.7 h | 4.7 h | *a discrete GPU — not this machine* |

The throughput column is the uncertain part. Published CPU-only figures are scattered
and rarely separate prompt processing from generation: one CPU-only test reports about
20 tok/s *prompt eval* for a 3.8B model ([It's FOSS](https://itsfoss.com/testing-local-llms-without-gpu)),
another cites ~12 tok/s *generation* for Phi-4 Mini on an i7-12700
([PromptQuorum](https://www.promptquorum.com/local-llms/best-cpu-only-llm)), and Ollama's
own "tokens per second" blends loading, prompt and generation
([adhdecode](https://adhdecode-articles-3.pages.dev/articles/ollama/ollama-performance-benchmarking-tokens-per-second/)).

**Measure it instead of trusting the table.** Three commands, five minutes:

```
ollama pull qwen2.5:3b
ollama run qwen2.5:3b --verbose    # paste one real prompt from logs/llm/*.jsonl
# read the "prompt eval rate" and "eval rate" lines
```

Then the row to use is the one whose `prompt tok/s` matches.

## 3. Hosted free tier — the **token** cap binds, not the request cap

The intuition that a ~1 000 requests/day free tier covers 2 329 calls in three days is
wrong, because each call carries 2 212 prompt tokens. Days needed, parameterised by the
two caps:

| requests/day | tokens/day | one pass | worst case | which cap binds |
|---|---|---|---|---|
| 1 000 | 200 000 | **26 days** | 75 days | tokens |
| 1 000 | 500 000 | **11 days** | 30 days | tokens |
| 1 000 | 2 000 000 | 2.6 days | 7.5 days | tokens |
| 14 400 | 1 000 000 | 5.3 days | 15 days | tokens |

The token cap binds in **every** plausible configuration. Reported Groq free-tier figures
disagree and have moved: sources read in September 2026 list 1 000 requests/day with
200 000 tokens/day for `gpt-oss-120b`, while spring-2026 posts list 14 400 requests/day
([benchlm](https://benchlm.ai/free-tier/groq), [costbench](https://costbench.com/software/llm-api-providers/groq/free-plan/)).
**These numbers must be read off your own Groq console before any decision rests on
them** — the console's limits page is the only authoritative source, and limits are
applied per organisation rather than per key.

GWDG Academic Cloud (the other candidate in CLAUDE.md, ~400 requests/day) has no
published token cap that I could verify; at 400 requests/day the request cap alone gives
**5.8 days** for one pass, so it is only viable if its token allowance is generous.

## 4. Recommendation

The deadline for complete results is **21.11.2026**, four days away. Neither free option
carries a full pass comfortably, so the order of work matters more than the choice:

1. **Measure Ollama's actual prompt-eval rate on this machine today** (§2). It decides
   everything, and it is a five-minute measurement replacing a 4× uncertainty.
2. **Prefer a small local model** (3–4B class) over a hosted free tier. Three reasons,
   in order: it is *reproducible*, which L1 and L2 in the threats list require of the
   main runs; it has no daily cap, so a failed batch can be re-run the same day; and at
   32 h it fits two overnight runs, where a hosted tier's 11–26 days does not fit at all.
   The cost is model quality, and that is a limitation to state (E6), not a confound —
   every arm uses the same model.
3. **The one design lever worth considering** is `DECISION_BUDGET` (currently 12 for
   every arm, amendment A2). Halving it to 6 roughly halves the bill, because S2 and S6
   spend their full budget. It would apply to all six arms equally, so it cannot bias a
   comparison, but it reduces every controller's opportunities to act and would need an
   amendment filed before the runs. **My recommendation is not to touch it** unless the
   measured throughput makes a full pass impossible: the budget is already the thing
   that bounds cost, and changing it to make the runs fit is the kind of decision that
   looks like fitting the method to the schedule.
4. **A hosted provider stays useful for the smoke test and the model-sensitivity check**
   (§7 of the preregistration, exploratory). Those are tens of calls, not thousands.

## 5. What is already free

The three non-LLM arms (`fixed`, `rules`, `best_static`) and all tuning, control and
pilot runs cost nothing and run in seconds to minutes: the 180-run LLM matrix above took
**41 s** on the mock. So everything except the model's own throughput is already
reproducible on demand, and a re-run after a code change costs nothing to verify.

## 6. Measured on the frozen model — 2026-11-21

The model is frozen: **`mesh-qwen3b:v1`**, built locally from `qwen2.5:3b` with
`num_ctx 8192`, `temperature 0` and `seed 42` baked into the Modelfile, served by
Ollama 0.40.17 on this machine. The derived model exists because Ollama's default
context is 4096 tokens and our longest prompts do not fit in it (see below): a default
context would have silently truncated them, and a truncated prompt is a wrong
measurement rather than a slow one.

### 6.1 Our token counts were about 1.5x too low

`prompt_tokens` in `logs/llm/*.jsonl` comes from `estimate_tokens`, a
tokenizer-independent heuristic. Against the model's real tokenizer, on two real logged
prompts:

| prompt | logged estimate | real (`prompt_eval_count`) | ratio |
|---|---|---|---|
| monitor, 16-node S6 | 2 109 | **3 267** | 1.55 |
| planner, 16-node S6 | 2 275 | **3 423** | 1.50 |

So one full pass is about **7.8 M real prompt tokens**, not the 5.15 M in §1. This does
not change the local plan — a local model has no token cap — but it makes §3's hosted
free-tier arithmetic about 1.5x worse in every row, which strengthens rather than
weakens that section's conclusion.

It also explains the context choice. The largest logged prompt in the whole corpus is
3 220 estimated tokens (a 5x5 grid S6 run), i.e. roughly **4 900 real tokens**; the
largest on the confirmatory 4x4 grid is about **3 700**. Both exceed a 4096-token
context once the reply and the chat template are added.

### 6.2 Throughput, measured on real prompts rather than a toy one

A 31-token prompt in `ollama run` reports 56 tok/s, which is not representative: with a
3 000-token prompt to chew on, the rate drops.

| | prompt eval | generation | wall clock |
|---|---|---|---|
| monitor call (3 267 prompt tokens) | 45.2 tok/s | 10.3 tok/s | 87.9 s |
| planner call (3 423 prompt tokens) | 39.2 tok/s | 9.5 tok/s | 104.4 s |
| **mean per call** | | | **96 s** |

Prompt processing is 80–90 % of each call, exactly as §1 predicted it would be.

### 6.3 What the matrix therefore costs

| batch | calls | at 96 s/call |
|---|---|---|
| primary confirmatory (the only runs H1-H4 rest on) | 1 823 | **48.6 h** |
| secondary generalisation | 506 | 13.5 h |
| **full pass** | 2 329 | **62.2 h** |

The §2 table's "3-4B = 32 h" row was optimistic by about 2x for this machine. The
decision taken on 2026-11-21 is therefore to run the **primary matrix first** and the
secondary batch afterwards: §4 of the preregistration reports the secondary batch and
never uses it to refute a hypothesis, so deferring it costs no claim anything, while
running it first would have risked the confirmatory runs not finishing.

`DECISION_BUDGET` stays at 12. The measured throughput makes a primary pass possible
within the schedule, so the one reason §4 allowed for changing it does not apply.
