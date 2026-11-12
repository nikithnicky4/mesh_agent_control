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

## Mesh and link model

Nodes were placed on a 2D plane and described by a position, a transmit power, a Wi-Fi
channel and an operational state. A radio link was taken to exist between two live nodes
when they used the same channel and their distance was below the radio range implied by
their transmit power, where the range followed the log-distance path loss model with
exponent n = 3 and a reference of 100 m at 20 dBm. Where two nodes differed in transmit
power, the smaller of the two ranges was used, which made links symmetric by construction.
Each link carried a packet loss probability composed of a base loss and an additional loss
contributed by any circular interference zone covering either endpoint; a zone applied to a
single channel, or to all channels when a broadband emitter was modelled. A node that failed
stopped transmitting and was removed from the link graph entirely.

The link graph was treated as derived state and recomputed from the node configuration after
every change, so that a configuration change applied by a controller and a copy of the
network taken by the validator could never disagree about connectivity. The same deep copy
mechanism later served as the digital twin.

## Simulation parameters (filled in as they are implemented)

| Parameter | Value | Source |
|---|---|---|
| Transmit power (default / range) | 20 dBm / 5-20 dBm | EU regulatory ceiling of 100 mW for 2.4 GHz Wi-Fi (to cite) |
| Radio range at 20 dBm | 100 m | reference point of the range model |
| Path loss exponent n | 3.0 | typical outdoor/suburban value (free space 2.0) (to cite) |
| Wi-Fi channels | {1, 6, 11} | non-overlapping 2.4 GHz channels |
| Base packet loss per link | 0.02 | chosen so that a healthy mesh has PDR < 1 |
| Node spacing | 80 m | below the 100 m range, above half of it: neighbours link, next-but-one does not |
| Development topology | line G-A-B-C (4 nodes) | failure of A isolates B and C, giving an unambiguous first PDR figure |
| Results topology | 4x4 grid, 16 nodes, gateway at corner `n00` | diagonal 113 m > 100 m range, so every node has 2-4 neighbours |
| OGM interval (default) | 1.0 s | batman-adv `orig_interval` default (to cite) |
| Simulated run length | 300 s | project plan |
| Fault injection time | t = 100 s | project plan |
| Topology sizes | 4 nodes (development), 16 nodes (results) | project plan |
| Seeds per configuration | 10 | project plan |
| LLM temperature | 0 | project plan |
