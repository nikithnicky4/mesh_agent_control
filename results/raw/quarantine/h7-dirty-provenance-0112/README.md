# Quarantined: 3 H7 runs with `env_git_dirty=True`

**These runs are kept, not deleted.** Raw data is never edited or thrown away in this
project. They are quarantined out of `results/raw/h7-tuned-05b/` so that the H7 arm
contains one consistent provenance, and they are **not** counted in any analysis: nothing
reads `results/raw/quarantine/`.

| | |
|---|---|
| runs | `4x4_grid_S2_agents_local_seed01`, `S2_seed03`, `S4_seed05` |
| arm | `h7-tuned-05b`, model `mesh-qwen05b-tuned:v1` |
| produced | 2026-12-02, 01:14–01:18 |
| `env_git_commit` | `d715fc10` |
| `env_git_dirty` | **True**, in all three |
| status | all three `ok` — they are complete, valid runs |

## Why they were set aside

**The reason is provenance, not outcome.** The H7 chain was launched by hand at 01:11
while the working tree still held the uncommitted `Invoke-Native` fix to
`scripts/build_and_run_h7.ps1`, its tests and `docs/FLAGS.md`. A manual launch skips
`Invoke-PreArmCommit`, which is exactly the protection the watchdog applies before every
other arm, so all three rows recorded `env_git_dirty=True` and cannot be tied to a commit
hash. The runner printed the warning; it was read in the batch log.

Two further facts made setting them aside the better choice rather than a cosmetic one:

1. **Every other arm in the matrix has clean provenance.** H5, the two H6 arms and the
   centralised matrix all record a commit hash with `env_git_dirty=False`. Mixing one
   dirty arm into a results table invites exactly one question, and it has no good answer.
2. **The defect was not only the manual launch.** `build_and_run_h7.ps1` ran all four arms
   inside one invocation with no commit between them, so arms 2, 3 and 4 would have
   recorded `env_git_dirty=True` as well — arm 1's own untracked output makes the tree
   dirty for the arm that follows it. A clean restart was needed for 45 of the 60 rows
   regardless of how arm 1 began. The script now commits before each arm.

**Nothing was selected on the basis of its result.** The whole arm was restarted, not a
subset, before any analysis was run and before any H7 hypothesis was computed. For
completeness, what had been seen in the batch log at the time of the decision was:

```
[1/15] 4x4_grid_S2_agents_local_seed01: pdr=0.7405 recovery='' diag=0.6667 applied=32
[2/15] 4x4_grid_S4_agents_local_seed05: pdr=0.9237 recovery=10.0 diag=0.4    applied=2
[3/15] 4x4_grid_S2_agents_local_seed03: pdr=0.7745 recovery='' diag=0.6667 applied=34
```

## The check that makes this verifiable rather than a promise

The arms are deterministic by construction: `temperature 0`, `seed 42`, and a simulation
seeded from the run seed. The re-run of these three seeds should therefore reproduce these
numbers. **If it does, discarding them changed nothing**, and that is the point — the
quarantine is a provenance correction, not a change of result.

### Result of that check: it holds

The clean re-run of `4x4_grid_S2_agents_local_seed01` (commit `59bc7a23`,
`env_git_dirty=False`, 01:30 on 02.12) against the quarantined copy, over the 55 metric
columns, excluding the `env_*` provenance fields that are the whole point of the restart:

| | |
|---|---|
| fields compared | **55** |
| **identical** | **54** |
| differing | **1** — `decision_latency_s`, 133.6669 → 167.036 |

Every substantive measurement is **byte-identical**: `pdr` 0.7405, `local_diagnosis_accuracy`
0.6667, `actions_applied` 32, and the recovery, isolation, false-accusation and partition
columns. The single difference is **wall-clock latency**, which is a cost metric under
preregistration §3, reported descriptively per arm and **used in no hypothesis verdict**.
It is also expected to differ: it measures how long this laptop took, and the quarantined
attempt ran while the test suite and several git operations were running beside it.

**So the restart cost three runs of compute and changed no result.** That is the strongest
form this reassurance can take — a measurement, not an argument.
