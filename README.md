# LLM Agents for Secure, Adaptive Mesh Network Control

Experimental part of the seminar paper *Control of mesh networks using agents*
(5766S Masterseminar Security Engineering, University of Passau).

**Research question.** Can an LLM agent team that diagnoses the *cause* of degradation in a
batman-adv-like mesh restore packet delivery ratio (PDR) faster than fixed and rule-based
controllers, without applying unsafe changes?

## Control loop (Fig. 1 of the paper)

```
Mesh --> (1) telemetry tools --> (2) Monitor agent (LLM, diagnosis)
     --> (3) Planner agent (LLM, action TYPE) --> (4) Validator (plain Python + digital twin)
     --> approved --> (5) Apply --> Mesh
                  \-> rejected --> back to planner with a reason
```

Telemetry is treated as **untrusted data**: a node in the mesh may be malicious. The
monitor has no action menu, so it can only be right or wrong about the *cause*; the
planner picks an action *type* and bounded rules pick every number.

## What is measured

Six controllers -- `fixed`, `rules`, `best_static`, `agents`, `agents_no_validator`,
`single_agent` -- across six scenarios: S1 node failure, S2 interference, S3 mobility,
S4 blackhole, S5 grayhole, S6 interference and grayhole at once. Four hypotheses, their
refutation rules, the metric definitions, the statistics and eleven amendments are fixed
in [`docs/preregistration.md`](docs/preregistration.md), which was frozen before the runs.
Amendment **A11** adds the decentralised phase (H5, H6, H7) and was frozen on 2026-12-01,
before any decentralised code ran.

Nothing is called "better" or "faster" without a two-sided Mann-Whitney U test and a
Vargha-Delaney A12 effect size beside it, Holm-corrected within each hypothesis family.

## Layout

| Path | Contents |
|---|---|
| `src/meshsim/` | simulator: topology, OGM/TQ protocol, traffic, scenarios, metrics, digital twin |
| `src/controllers/` | baselines `fixed`, `rules`, `best_static`, and the shared control loop |
| `src/agents/` | monitor, planner, validator, telemetry tools, LLM client, prompts |
| `experiments/` | run matrix, control runs, statistics, analysis, figures |
| `results/raw/` | CSV results, never edited or deleted |
| `results/analysis/`, `results/figures/` | derived tables and figures, regenerated on demand |
| `logs/llm/` | every prompt and response, JSONL |
| `docs/` | preregistration, methodology notes, assumptions, threats, cost estimate, learning log |
| `paper/` | the LaTeX paper |

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
pip install -e .                 # makes `import meshsim` work everywhere
copy .env.example .env           # then edit; .env is gitignored
pytest -q                        # expect: 346 passed
```

Developed with Python 3.14.4. On this Windows machine the `python` on `PATH` is the broken
Microsoft Store alias, so the venv was created with the real interpreter:
`%LOCALAPPDATA%\Python\pythoncore-3.14-64\python.exe -m venv .venv`.

The whole test suite runs on a **mock** LLM: no model, no network and no API key.

## The frozen model

Every LLM run in the paper uses one model, built locally so that it is reproducible and
has no daily cap:

```bash
ollama pull qwen2.5:3b
ollama create mesh-qwen3b:v1 -f Modelfile     # num_ctx 8192, temperature 0, seed 42
```

The explicit 8192-token context matters: Ollama's default is 4096 and the longest prompt
here is about 4 900 real tokens, so the default would silently truncate it. Measured on
this machine (CPU only, no discrete GPU) the model does 39-45 prompt tokens/s, which is
96 s per call -- see [`docs/cost-estimate.md`](docs/cost-estimate.md) for the full
arithmetic and what it means for the schedule.

The model store lives outside the repository. On this machine it was moved to `D:` to
free space on `C:`, with `OLLAMA_MODELS=D:\ollama\models` set as a user environment
variable; all four models were verified to give byte-identical answers to a fixed prompt
after the move. Set that variable before starting Ollama, or leave it unset to use the
default location.

Point `.env` at it:

```
LLM_BACKEND=openai
LLM_BASE_URL=http://localhost:11434/v1
LLM_API_KEY=ollama
LLM_MODEL=mesh-qwen3b:v1
```

With `LLM_BACKEND=mock` everything still runs end to end, in seconds instead of hours.

## Run one scenario

One run of one controller on one seed -- the quickest way to see the loop work:

```bash
# a baseline: no model needed, finishes in seconds
python -m experiments.run --scenarios S4 --controllers rules --seeds 1 --force

# the agents on the same fault: needs Ollama and the frozen model, ~30 min
python -m experiments.run --scenarios S4 --controllers agents --seeds 1 --force
```

`--force` matters: the runner is resumable and **skips** any run whose CSV already
exists, so without it a cell from the committed matrix prints `[skip]` and does nothing.
Drop `--force` and add `--dry-run` to list what would run without running it.

Scenarios are `S1`..`S6` and `N0`; controllers are `fixed`, `rules`, `best_static`,
`agents`, `agents_no_validator`, `single_agent`; seeds are given as a comma-separated
list.

## Reproduce everything

```bash
python -m experiments.controls                 # the four control runs -- must pass first
python -m experiments.run --all                # the confirmatory matrix
python -m experiments.analyze                  # tables, verdicts, results.md
python -m experiments.figures                  # the paper's figures
python -m experiments.upload_tables            # the 02.12 upload tables
```

Useful flags: `--controllers`, `--scenarios`, `--seeds`, `--topology`, `--packets`
(per-packet CSVs, needed for the PDR-over-time figure), `--dry-run`, `--limit`,
`--force`.

**Seeds and model are fixed, not defaults to taste.** The confirmatory matrix is seeds
**1-10**; the secondary generalisation batch is seeds **1-5**; any fine-tuning data comes
from seeds **11-30**, disjoint from both. Every LLM run in the paper uses the single model
`mesh-qwen3b:v1` and no other. Run order is randomised with a recorded order seed (2026).

Reproducing the LLM arms takes about **58 hours** of CPU on a machine like the one above.
The non-LLM arms finish in minutes. `python -m experiments.analyze` alone reproduces every
table and verdict from the committed `results/raw/` without running any model.

Runs are **resumable**: a configuration whose CSV already exists is skipped, so the
matrix can be interrupted and continued, and a batch that dies overnight costs only the
run it was in the middle of. Run order is randomised with a recorded order seed, so a
machine that slows down during the day cannot bias one controller.

Every run writes an environment record -- OS, CPU, RAM, Python and library versions, git
commit, LLM provider and model id, date -- into its own CSV row.

## With Docker

```bash
docker build -t mesh-agent-control .
docker run --rm mesh-agent-control             # the suite, on the mock backend
```

The image contains no model. For the LLM arms it talks to an Ollama server on the host;
the command is in the [`Dockerfile`](Dockerfile) header.

## Status

**Centralised phase: complete.** Simulator, six controllers, the two-agent pipeline with
its validator and digital twin, the control runs, the pilot, the statistics, the analysis
and the figures are built and tested (**346 tests**). The confirmatory matrix is 413
completed runs of 420 attempted; the 7 that crashed are reported rather than re-run, which
is why some cells hold fewer than 10 seeds. H1 and H4 are supported, H2 and H3 refuted.

The preliminary-results upload, with the raw results table and the per-hypothesis
statistics, is in [`docs/upload-2026-12-02/`](docs/upload-2026-12-02/) and is tagged
`upload-2026-12-02`. Plain-English results, one page per verdict, are in
[`docs/results-plain.md`](docs/results-plain.md).

**Decentralised phase: planned and preregistered, not built.** One small LLM agent per
node with no coordinator, a distilled dataset, and a LoRA-fine-tuned small model.
Hypotheses H5-H7 are frozen in `docs/preregistration.md` §9 (amendment A11); the design
and the build order are in
[`docs/decentralised-plan.md`](docs/decentralised-plan.md). No file under `src/` has
changed since `ff6cb5e`, and no decentralised run exists.

Day-by-day progress notes are kept in a local working journal that is not tracked in this
repository.
