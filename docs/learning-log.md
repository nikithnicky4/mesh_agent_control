# Learning log

Short entries, written so I can explain the project without looking at the code.
Format per step: what we built, the concept behind it, one supervisor question + answer.

---

## Day 1, Step 1 — Repository skeleton and environment

- **Built:** the folder structure from the project plan (`src/meshsim`, `src/controllers`,
  `src/agents`, `experiments`, `results`, `logs/llm`, `docs`, `tests`), `requirements.txt`
  with pinned versions, `pyproject.toml` so `import meshsim` works from tests and scripts,
  and a `.gitignore` that keeps `.env` (API keys) out of git while **keeping** `results/raw`
  and `logs/llm` in git.
- **Concept — why pinned versions and a seed-based layout matter:** an experiment is only a
  result if someone else can re-run it and get the same numbers. Two things break that:
  library versions that change behaviour, and data that gets overwritten. So versions are
  pinned, raw CSVs are append-only and tracked, and every prompt/response is logged.
- **Concept — why the code mirrors Fig. 1:** each box of the architecture (telemetry,
  monitor, planner, validator, apply) is one file. When I write the paper, every box has
  exactly one place in the code to point at, and the validator being *plain Python* is
  visible in the layout itself, not just in the text.
- **Supervisor question:** "Why are secrets a design concern in a mesh-security paper?"
  **Answer:** the threat model says telemetry is untrusted, so the system must be safe to
  run against hostile input; leaking an API key into the repo would be the same class of
  mistake — trusting an environment that should not be trusted. Keys come from env vars
  only, `.env` is gitignored, and the provider/model id is recorded in every CSV instead.
- **Practical note:** versions were installed *first* and `requirements.txt` was then pinned
  to what pip actually resolved on Python 3.14.4 (networkx 3.7, simpy 4.1.2, pandas 3.1.1,
  matplotlib 3.11.2, numpy 2.5.4). Guessing version numbers would have pinned combinations
  that have no wheels for this Python and would fail on a clean clone.
