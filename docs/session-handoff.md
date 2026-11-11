# Session handoff — Day 1, 2026-11-11 (deadline 21.11.2026)

## Finished today
Step 1 of the 5-step Day-1 plan only: repo skeleton, pinned environment, docs scaffold. Steps 2-5
(network.py, protocol.py with OGM/TQ/routing, traffic+metrics, S1 run + PDR plot) **not started**,
so Day 1 is incomplete and the D1 milestone carries over.

## Current state
Works: `.venv` with all pinned libraries, `pip install -e .` done, `pytest -q` -> **3 passed**
(Python >=3.10, libraries import, `meshsim`/`agents`/`controllers` importable); folder structure
mirrors Fig. 1, one module per box of the control loop. Broken / missing:
- **No simulator code exists.** `src/meshsim/`, `src/controllers/`, `src/agents/` hold only
  `__init__.py` docstrings listing the planned modules. Nothing is runnable yet.
- `python` on PATH is the broken Microsoft Store alias (exit 49). Always use
  `.venv\Scripts\python.exe`; venv came from `%LOCALAPPDATA%\Python\pythoncore-3.14-64\python.exe`.
- `results/` and `logs/llm/` are empty except `.gitkeep` — correct, nothing has been run.

## Files changed and why
- `pyproject.toml` — src layout + pytest pythonpath, so `from meshsim.x import y` needs no path hacks.
- `requirements.txt` — pinned to what pip actually resolved on Python 3.14.4; guessed pins had no wheels.
- `.gitignore` + `.env.example` — keys only in gitignored `.env`; `results/raw` and `logs/llm` deliberately **tracked** (raw data is never deleted).
- `README.md` — setup incl. the broken-`python` workaround, layout table, reproduce commands.
- `docs/assumptions.md` — 16 assumptions (sim A1-A5, protocol B1-B4, threat C1-C4, agents D1-D4); `docs/methodology-notes.md` — past-tense text + parameter table started.
- `tests/test_environment.py` — proves a clean clone is set up before any simulator code runs.

## Exact next step
Write `src/meshsim/network.py`: `Node(id, x, y, tx_power, state)`, `MeshNetwork` wrapping a NetworkX
graph, `range_for(tx_power)`, link iff `distance < range` (unit disk, A3), symmetric links (A4),
per-link `loss = base_loss + interference_loss` (A5). Then `tests/test_network.py` on a fixed,
hand-checkable 4-node layout. Run `.venv\Scripts\python.exe -m pytest -q`, then mark A3/A4/A5
`implemented` in assumptions.md.

## Waiting on you
1. Step-1 check question unanswered: why `.env` is ignored but `results/raw` tracked, and which RQ breaks if reversed.
2. Steps 2-5 each need your "go" (you chose pause-after-each-step).
3. 4-node dev topology. Default unless you object: **line G-A-B-C** — killing A at t=100 s cuts B and
   C off entirely, so the first PDR plot is unambiguous; a square gives a re-route story but PDR
   barely drops, a weaker Day-1 figure.
4. Assumption B2 (simplified TQ, not batman-adv's real TQ arithmetic) is still `planned` and is the
   simplification a reviewer is most likely to challenge — confirm you accept it.
