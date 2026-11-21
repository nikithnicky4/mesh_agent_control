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
refutation rules, the metric definitions, the statistics and ten amendments are fixed in
[`docs/preregistration.md`](docs/preregistration.md), which was frozen before the runs.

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
pytest -q                        # expect: 334 passed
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

Point `.env` at it:

```
LLM_BACKEND=openai
LLM_BASE_URL=http://localhost:11434/v1
LLM_API_KEY=ollama
LLM_MODEL=mesh-qwen3b:v1
```

With `LLM_BACKEND=mock` everything still runs end to end, in seconds instead of hours.

## Reproduce everything

```bash
python -m experiments.controls                 # the four control runs -- must pass first
python -m experiments.run --all                # the confirmatory matrix
python -m experiments.analyze                  # tables, verdicts, results.md
python -m experiments.figures                  # the paper's figures
```

Useful flags: `--controllers`, `--scenarios`, `--seeds`, `--topology`, `--packets`
(per-packet CSVs, needed for the PDR-over-time figure), `--dry-run`, `--limit`.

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

Simulator, six controllers, the two-agent pipeline with its validator and digital twin,
the control runs, the pilot, the statistics, the analysis and the figures are built and
tested (334 tests). The preregistration is frozen with ten amendments, all filed before
the confirmatory runs. Day-by-day progress notes are kept in a local working journal
that is not tracked in this repository.
