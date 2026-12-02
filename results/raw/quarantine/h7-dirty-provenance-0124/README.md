# Quarantined: 1 H7 run with `env_git_dirty=True` (second attempt)

**Kept, not deleted**, and not counted in any analysis — nothing reads
`results/raw/quarantine/`. Same cause as
[`../h7-dirty-provenance-0112/`](../h7-dirty-provenance-0112/README.md); read that README
first.

| | |
|---|---|
| run | `4x4_grid_S2_agents_local_seed01` |
| arm | `h7-tuned-05b`, model `mesh-qwen05b-tuned:v1` |
| produced | 2026-12-02, 01:24–01:28 |
| `env_git_dirty` | **True** |
| status | `ok` — a complete, valid run |

## Why there was a second attempt at all

The 01:12 restart added `Invoke-PreArmCommit` to the chain, and at 01:24 the Scheduled
Task relaunched H7 by itself and that commit ran correctly (`d2618b0`). **It still was not
enough**, and the reason is worth recording because it is not obvious:

**The pre-arm commit is scoped to `results` and `logs/runs` on purpose** — it must never
sweep up work in progress. So it cannot clean a modified *script*. At 01:24 the tree still
held my uncommitted edits to `build_and_run_h7.ps1` and its tests, `git_state()` saw a
dirty tree, and the run was stamped `env_git_dirty=True` exactly as before. **A commit
that cannot clean the thing making the tree dirty is not a fix.**

## What now prevents a third attempt

`build_and_run_h7.ps1` **refuses to start an arm on an unclean tree** rather than
producing 15 unattributable runs. After its own pre-arm commit, anything still uncommitted
is by construction code, and code in flight during a confirmatory run is precisely what
must not happen. The refusal costs nothing: the Scheduled Task retries every ten minutes
and the arm starts by itself once the tree is clean.

Verified by running it against the dirty tree:

```
[01:29:20] REFUSING to run h7-tuned-05b: the working tree is not clean, so every row
           would record env_git_dirty=True.
```

Two further defects of the same family were found and fixed in the same pass, both
recorded in `docs/FLAGS.md`:

- **`git status` was read without guarding stderr** in *both* scripts. It writes
  "LF will be replaced by CRLF" to stderr, and under PowerShell 5.1 with
  `ErrorActionPreference = 'Stop'` that is a terminating error — it is what made the
  watchdog log `pre-arm commit failed` at 01:24 **over a line-ending notice**. A
  protection that silently does nothing is worse than none, because it is trusted.
- **The batch log was being written as UTF-16LE** by `*> file` under 5.1, so
  `logs/h7-tuned-05b_batch.log` read as `1 5   r u n s` and could not be grepped. It is
  streamed through `Out-File -Encoding utf8` now — streamed rather than collected, or a
  40-minute arm would write nothing until it finished.
