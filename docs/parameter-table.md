# Parameter table

Generated from the code by
`python -m experiments.parameters_table`; never edited by hand.

## Radio

| Parameter | Value | Unit | Source |
|---|---|---|---|
| Transmit power, default | 20 | dBm | EU regulatory ceiling of 100 mW for 2.4 GHz Wi-Fi (to cite) |
| Transmit power, minimum | 5 | dBm | lower bound of the set_tx_power action |
| Transmit power, maximum | 20 | dBm | upper bound of the set_tx_power action |
| Range at reference power | 100 | m | reference point of the log-distance range model (A3) |
| Reference power of the range model | 20 | dBm | reference point of the range model (A3) |
| Path loss exponent n | 3 | - | typical outdoor/suburban value; free space is 2.0 (to cite) |
| Wi-Fi channels | {1, 6, 11} | - | non-overlapping 2.4 GHz channels |
| Wi-Fi channel, default | 1 | - | all nodes start on the same channel |
| Base packet loss per link | 0.02 | - | chosen so a healthy mesh has PDR < 1 (A5) |

## Topology

| Parameter | Value | Unit | Source |
|---|---|---|---|
| Random layout seed | 2026 | - | fixed once; the random secondary topology must not vary with the run seed |
| Random layout area | 340 | m | side of the square; 340 m matches the 4x4 grid's mean degree of 3.0 |
| Node spacing | 80 | m | below the 100 m range, above half of it: neighbours link, next-but-one does not |

## Protocol

| Parameter | Value | Unit | Source |
|---|---|---|---|
| OGM interval, default | 1 | s | batman-adv orig_interval default (to cite) |
| OGM interval, minimum | 0.5 | s | lower bound of the set_ogm_interval action |
| OGM interval, maximum | 5 | s | upper bound of the set_ogm_interval action |
| OGM size | 52 | B | batman-adv OGM 26 B plus 802.11 and batman-adv headers (to cite) |
| TQ sliding window | 10 | s | 10 OGMs at the default interval; TQ resolves to steps of 0.1 (B2) |
| Minimum usable TQ | 0 | - | 0 = any OGM heard inside the window makes a link usable |
| TQ maximum value | 255 | - | batman-adv TQ_MAX_VALUE; we keep TQ in [0,1] and use it only for the penalty |
| TQ hop penalty | 15 | - | batman-adv TQ_HOP_PENALTY default (to cite); charged per forwarding |
| Hop penalty factor | 0.941176 | - | (255-15)/255 = 0.9412: what one extra hop costs in path TQ (B2, B3) |

## Scenarios

| Parameter | Value | Unit | Source |
|---|---|---|---|
| S3 mobility step length | 29 | m | how far the mobile node moves outwards per step |
| S3 mobility step | 5 | - | number of moves the mobile node makes from the fault time |
| S3 mobility step interval | 4 | s | 4 s per 28 m step = about 7 m/s, a vehicle driving away |

## Traffic

| Parameter | Value | Unit | Source |
|---|---|---|---|
| Data packet size | 512 | B | project plan |
| Per-hop delay | 0.01 | s | constant per hop; no queueing (A2, A8) |

## Telemetry

| Parameter | Value | Unit | Source |
|---|---|---|---|
| Probes per telemetry call | 5 | - | a 40 % grayhole is visible: p(all 5 arrive) = 0.08 (T1) |
| Probe packet size | 64 | B | reported separately from control overhead (T2) |
| Probe RNG seed offset | 10000 | - | separate random stream, so measuring cannot perturb the run (T6) |

## Metrics

| Parameter | Value | Unit | Source |
|---|---|---|---|
| PDR bucket width | 5 | s | one point per bucket in the PDR-over-time figure |
| Recovery threshold | 0.95 | - | PDR back to 95 % of the pre-fault level (project plan) |
| Recovery sustained for | 2 | buckets | preregistration amendment A1, calibrated on the negative control |

## Scenario

| Parameter | Value | Unit | Source |
|---|---|---|---|
| Run length | 300 | s | project plan |
| Fault injection time | 100 | s | project plan |
| Attacker node (S4, S5) | n10 | - | a gateway neighbour: carries much traffic, leaves an alternative path |
| Grayhole drop fraction | 0.4 | - | inside the 30-50 % band of assumption C2 |
| Interference zone radius | 100 | m | one area of a 240 m grid; 120 m would cover most of it |
| Interference extra loss | 0.4 | - | degrades paths through the zone without cutting them |

## Control

| Parameter | Value | Unit | Source |
|---|---|---|---|
| Controller check interval | 5 | s | one metrics bucket (D2: event-triggered, not every second) |
| Anomaly trigger: relative PDR drop | 0.1 | - | calibrated on the negative control, tuning seeds |
| Anomaly trigger: minimum packets | 10 | - | below this a single loss is a large ratio |
| Anomaly baseline smoothing | 0.2 | - | baseline updated only while no anomaly is active, so an outage cannot redefine normal |
| Decision opportunities per run | 12 | per run | same cap for every controller (amendment A2) |
| Max changes per approved plan | 2 | - | validator property; keeps effects attributable |
| Control overhead budget | 1.5 | x default | validator property; 2.0 would allow halving the interval mesh-wide |
| Digital twin replay horizon | 20 | s | two TQ windows: long enough for routing to react |
| Digital twin sample interval | 1 | s | the worst instant over the horizon decides, not the final one |
| Digital twin RNG seed offset | 20000 | - | separate stream, so validating a plan cannot perturb the run |

## Rules

| Parameter | Value | Unit | Source |
|---|---|---|---|
| Rules: TQ at or below which a neighbour is gone | 0.5 | - | grid-searched on the tuning seeds |
| Rules: TQ at or above which a link is healthy | 0.9 | - | grid-searched on the tuning seeds |
| Rules: failing-probe delivery ratio | 0.2 | - | grid-searched on the tuning seeds |
| Rules: cooldown after a change | 3 | rounds | one action needs time to show its effect before the next |
| Rules: failing paths needed to accuse | 3 | paths | corroboration: one failing path is noise, not an attacker |
| Rules: action on a diagnosed failure | none | - | grid-searched; 'none' means re-routing is left to recover by itself |

## Experiment

| Parameter | Value | Unit | Source |
|---|---|---|---|
| Agent invocation budget | 12 | per run | preregistration §4 |
| LLM temperature | 0 | - | project plan; determinism as far as the provider allows (D4) |
| Seeds, confirmatory runs | {1, 2, 3, 4, 5, 6, 7, 8, 9, 10} | - | preregistration §4 |
| Seeds, secondary runs | {1, 2, 3, 4, 5} | - | preregistration §4 |
| Seeds, tuning only | {11, 12, 13, 14, 15} | - | disjoint from the measured seeds, so no baseline is tuned on its own test set |
| Run order seed | 2026 | - | reproducible randomisation of the run order (threat I6) |

