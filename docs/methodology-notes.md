# Methodology notes

Raw material for the Methodology section of the paper. Written in **past tense**, recording
tools, parameters and settings as they are actually used. No results here - results come only
from `results/raw/`.

## Implementation environment

The experiment was implemented in Python (3.10+; developed on 3.14) on Windows 11. The mesh
topology was represented as a graph with **NetworkX**, and time was advanced by the
discrete-event framework **SimPy**, which allowed simulated time to be paused while the LLM
agents were queried. Figures were produced with **matplotlib** and result tables with
**pandas**. Library versions were pinned in `requirements.txt` so that runs remained
comparable across days.

## Repository and reproducibility

The code was organised so that each component of the control loop corresponded to one module:
telemetry tools, monitor agent, planner agent, validator and the simulator itself. Raw
per-run CSV files were written to `results/raw/` and were never overwritten or deleted; the
experiment runner skipped configurations whose CSV already existed, which made the run matrix
resumable across several days (relevant because the free LLM tiers used had daily request
caps). Every prompt and model response was appended to `logs/llm/*.jsonl`. API credentials
were read from environment variables only and the `.env` file was excluded from version
control.

## Simulation parameters (filled in as they are implemented)

| Parameter | Value | Source |
|---|---|---|
| OGM interval (default) | 1.0 s | batman-adv `orig_interval` default (to cite) |
| Simulated run length | 300 s | project plan |
| Fault injection time | t = 100 s | project plan |
| Topology sizes | 4 nodes (development), 16 nodes (results) | project plan |
| Seeds per configuration | 10 | project plan |
| LLM temperature | 0 | project plan |
