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

Telemetry is treated as **untrusted data**: a node in the mesh may be malicious.

## Layout

| Path | Contents |
|---|---|
| `src/meshsim/` | simulator: topology, OGM/TQ protocol, traffic, scenarios, metrics, digital twin |
| `src/controllers/` | baselines: `fixed`, `rules`, `best_static` |
| `src/agents/` | monitor, planner, validator, telemetry tools, LLM client, prompts |
| `experiments/` | run matrix (scenario x controller x seed) and analysis |
| `results/raw/`, `results/figures/` | CSV results (never deleted) and figures |
| `logs/llm/` | every prompt and response, JSONL |
| `docs/` | learning log, assumptions, methodology notes |

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
pip install -e .                 # makes `import meshsim` work everywhere
copy .env.example .env           # then edit; .env is gitignored
pytest -q                        # expect: 3 passed
```

Developed with Python 3.14.4. On this Windows machine the `python` on `PATH` is the broken
Microsoft Store alias, so the venv was created with the real interpreter:
`%LOCALAPPDATA%\Python\pythoncore-3.14-64\python.exe -m venv .venv`.

## Reproduce everything

```bash
python -m experiments.run --all
python -m experiments.analyze
```

Runs are resumable: a configuration whose CSV already exists is skipped, so the matrix can
be spread over several days (free LLM tiers have daily caps).

## Status

Day 1 — repository and environment. Day-by-day progress notes are kept in a local
working journal that is not tracked in this repository.
