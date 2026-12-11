# LLM Agents for Secure, Adaptive Mesh Network Control

The experimental part of the seminar paper *Control of mesh networks using agents*
(5766S Masterseminar Security Engineering, University of Passau).

**The question.** A wireless mesh network degrades for many different reasons: a node
dies, a channel gets noisy, a node moves away, or a node starts lying about its routes to
attract and drop traffic. A conventional controller reacts to the *symptom* — delivery has
fallen — and applies a fixed remedy. This project asks whether a team of LLM agents that
first diagnoses the *cause* can restore packet delivery ratio (PDR) faster than fixed and
rule-based controllers, without applying unsafe changes in the process.

Everything runs against a simulator of a batman-adv-like mesh, not real hardware. The
simulator, the six controllers, the agent pipeline and the analysis are all in this
repository, and every number in the paper can be regenerated from the committed raw data.

## How the control loop works

```
Mesh --> (1) telemetry tools --> (2) Monitor agent (LLM, diagnosis)
     --> (3) Planner agent (LLM, action TYPE) --> (4) Validator (plain Python + digital twin)
     --> approved --> (5) Apply --> Mesh
                  \-> rejected --> back to planner with a reason
```

Two design choices carry most of the safety argument:

- **Telemetry is untrusted input.** A node in the mesh may be malicious, so what a node
  reports about itself is treated as a claim, not a fact.
- **The LLM never picks a number.** The monitor has no action menu at all, so it can only
  be right or wrong about the cause. The planner picks an action *type*; bounded Python
  rules pick every parameter. A validator then checks the proposed action against a
  digital twin of the mesh and can refuse it, sending the planner back with a reason.

## What was measured

Six controllers — `fixed`, `rules`, `best_static`, `agents`, `agents_no_validator`,
`single_agent` — across six scenarios: S1 node failure, S2 interference, S3 mobility,
S4 blackhole, S5 grayhole, and S6 interference and a grayhole at the same time. A second
phase replaces the single central agent team with one small agent per node and no
coordinator, and asks whether a much smaller model can do that job.

The hypotheses, the metric definitions, the refutation rules, the statistics and all
twelve amendments were fixed in
[`docs/preregistration.md`](docs/preregistration.md) **before** the corresponding runs
existed. Nothing is called better or faster without a two-sided Mann-Whitney U test and a
Vargha-Delaney A12 effect size beside it, Holm-corrected within each hypothesis family.

Results in one line each, with every comparison and its statistics in
[`docs/upload-final/hypothesis_summary.md`](docs/upload-final/hypothesis_summary.md):

| | |
|---|---|
| **H1** | supported — on S6 the agents beat the rule-based controller |
| **H2** | refuted in 8 of 10 comparisons; the agents are not generally faster |
| **H3** | refuted |
| **H4** | supported — the validator stopped every unsafe change, at no cost in PDR |
| **H5** | mixed: faster isolation (H5a) and fewer LLM calls (H5d), but slower recovery (H5b) and more false accusations (H5c) |
| **H6** | mostly refuted — a smaller model is not equivalent on the mesh |
| **H7** | refuted — fine-tuning did **not** close the gap on the live mesh |

H7 is worth a sentence of its own, because the two kinds of evidence disagree. On a frozen
held-out set of 300 rows the fine-tuned 0.5B model scores 0.927 exact accuracy against the
untuned model's 0.0. On the mesh, in closed-loop runs, H7 is refuted. The offline score is
in-distribution accuracy on unseen runs of the same simulator, and it did not transfer.

## Install

Developed with Python 3.14.4.

```bash
python -m venv .venv
.venv\Scripts\activate           # Windows;  source .venv/bin/activate  elsewhere
pip install -r requirements.txt
pip install -e .                 # makes `import meshsim` work everywhere
cp .env.example .env             # then edit it; .env is never committed
pytest -q                        # expect: 518 passed
```

The whole test suite runs on a **mock** LLM backend: no model, no network and no API key.
That is also the fastest way to check that a clone works.

Or with Docker, which needs none of the above:

```bash
docker build -t mesh-agent-control .
docker run --rm mesh-agent-control     # runs the suite on the mock backend
```

## The models

Every LLM in this project is run locally through [Ollama](https://ollama.com), built from
a committed `Modelfile` so that it is reproducible and has no daily quota. Each
`Modelfile` pins `num_ctx 8192`, `temperature 0` and `seed 42`. The explicit context
length matters: Ollama's default is 4096 tokens and the longest prompt here is about 4 900,
so the default would silently truncate it.

```bash
ollama pull qwen2.5:3b
ollama create mesh-qwen3b:v1 -f Modelfile
```

| model id | built from | used for |
|---|---|---|
| `mesh-qwen3b:v1` | `qwen2.5:3b`, `Modelfile` | every centralised run, and the decentralised H5 arm |
| `mesh-qwen15b:v1` | `qwen2.5:1.5b`, `Modelfile.qwen15b` | H6, model size |
| `mesh-qwen05b:v1` | `qwen2.5:0.5b`, `Modelfile.qwen05b` | H6, model size |
| `mesh-qwen05b-base:v1` | `modelfiles/h7-base-05b.Modelfile` | H7 control for the quantiser |
| `mesh-qwen05b-200:v1` | `modelfiles/h7-tuned-05b-200.Modelfile` | H7, LoRA on 200 examples |
| `mesh-qwen05b-1000:v1` | `modelfiles/h7-tuned-05b-1000.Modelfile` | H7, LoRA on 1 000 examples |
| `mesh-qwen05b-tuned:v1` | `modelfiles/h7-tuned-05b.Modelfile` | H7, LoRA on the full dataset |

Then point `.env` at the local server:

```
LLM_BACKEND=openai
LLM_BASE_URL=http://localhost:11434/v1
LLM_API_KEY=ollama
LLM_MODEL=mesh-qwen3b:v1
```

With `LLM_BACKEND=mock` the whole pipeline still runs end to end, in seconds instead of
hours, which is how the tests run.

The Ollama model store lives outside this repository. If you move it, set `OLLAMA_MODELS`
to the new location before starting the server.

## Run one scenario

The quickest way to watch the control loop work:

```bash
# a baseline: needs no model, finishes in seconds
python -m experiments.run --scenarios S4 --controllers rules --seeds 1 --force

# the agent team on the same fault: needs Ollama and mesh-qwen3b:v1, roughly 30 minutes
python -m experiments.run --scenarios S4 --controllers agents --seeds 1 --force
```

`--force` matters. The runner is resumable and **skips** any run whose output CSV already
exists, so without it a cell from the committed matrix prints `[skip]` and does nothing.
Use `--dry-run` to list what would run without running it.

Scenarios are `S1`–`S6` plus the no-fault control `N0`. Controllers are `fixed`, `rules`,
`best_static`, `agents`, `agents_no_validator`, `single_agent` and `agents_local`. Seeds
are a comma-separated list.

## Reproduce all results and figures

**From the committed raw data, with no model and no re-running** — this reproduces every
table, verdict and figure in the paper:

```bash
python -m experiments.analyze     # tables, verdicts, results/analysis/results.md
python -m experiments.figures     # the paper's figures, to results/figures/
```

Or in one step, which runs the whole derivation chain in dependency order and assembles a
complete package:

```bash
python -m experiments.final_package
```

**From scratch, re-running the experiments.** The non-LLM arms finish in minutes; the LLM
arms take roughly 58 hours of CPU on a machine without a discrete GPU.

```bash
python -m experiments.controls              # four control runs -- these must pass first
python -m experiments.run --all             # the confirmatory matrix
python -m experiments.analyze
python -m experiments.figures
```

Useful flags: `--controllers`, `--scenarios`, `--seeds`, `--topology`, `--packets`
(per-packet CSVs, needed for the PDR-over-time figure), `--dry-run`, `--limit`, `--force`.

**Seeds and models are fixed, not defaults to taste.** The confirmatory matrix uses seeds
**1–10**. The H6 and H7 arms use seeds **1–5** on scenarios S2, S4 and S6. The
fine-tuning dataset was generated from seeds **11–30**, disjoint from every evaluation
seed, so no training row shares a seed with any run that is scored. Run order is
randomised from a recorded order seed (2026), so a machine that slows down during the day
cannot bias one controller against another.

Runs are resumable: a configuration whose CSV already exists is skipped, so an
interrupted batch costs only the run it was in the middle of. Every run writes its own
environment record — OS, CPU, RAM, Python and library versions, git commit and whether
the working tree was clean, model id, date — into its own result row.

## Repository layout

| Path | Contents |
|---|---|
| `src/meshsim/` | the simulator: topology, OGM/TQ protocol, traffic, scenarios, metrics, digital twin |
| `src/controllers/` | the baselines `fixed`, `rules`, `best_static`, and the shared control loop |
| `src/agents/` | monitor, planner, validator, telemetry tools, LLM client, and the agents' prompt templates |
| `experiments/` | the run matrix, control runs, statistics, analysis, figures and packaging |
| `tests/` | the test suite, all of it on the mock backend |
| `results/raw/` | raw results, one CSV per run. Never edited and never deleted |
| `results/analysis/`, `results/figures/` | derived tables and figures, regenerated on demand |
| `results/dataset/` | the fine-tuning dataset archive and its datasheet |
| `logs/runs/` | the decision trail of every run: each diagnosis, plan, validator verdict and applied action |
| `logs/llm/` | every prompt and every model response, one JSONL file per run |
| `docs/` | the preregistration and its amendments, metric definitions, methodology notes, assumptions, threats to validity, the cost estimate and the pilot report |
| `modelfiles/`, `Modelfile*` | the frozen model definitions |
| `paper/` | the LaTeX source of the paper |

`docs/upload-2026-12-02/` and `docs/upload-final/` are frozen snapshots of material that
was submitted for the seminar; they are kept as they were handed in rather than updated.

Two directories hold data that is deliberately **excluded** from every result, and each
says so in its own README: `results/raw/pilot/` (pilot runs on the mock backend, which
measure nothing) and `results/raw/quarantine/` (three runs that completed correctly but
could not be tied to a commit hash, so no table counts them).

## Tags

| tag | what it marks |
|---|---|
| `upload-final` | the final submission. Cited by commit in the paper, so it is never moved |
| `upload-2026-12-02` | the preliminary-results upload of 02.12.2026 |

Commits after `upload-final` correct documentation and repository hygiene. The tagged
commit itself is left exactly as it was submitted, so anything cited against it still
resolves.

## Licence

None yet — all rights reserved for now.
