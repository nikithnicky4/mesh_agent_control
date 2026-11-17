# Pilot runs — **not results**

These rows exist to show that the pipeline runs end to end. They must never appear in a
figure, a table or a claim in the paper. Four reasons, any one of which is enough:

1. **The LLM arms used the deterministic mock backend** (`env_llm_model = mock`), which
   is a test double for the plumbing, not a model. It reasons only about which probes
   failed and ignores the TQ evidence entirely, so its diagnoses are not a measurement of
   anything. The frozen real model has not been run yet.
2. **Three seeds, not ten** (preregistration §4 fixes ten for the confirmatory runs).
3. **S3 and S6 are missing**, so H1 — which is judged on S6 alone — has nothing to be
   evaluated on here.
4. **The `runs/` batch predates amendment A5** (the per-hop TQ penalty, 2026-11-17). Its
   numbers were produced by a different routing metric and are **not comparable** with
   anything produced after it, including the `d5/` batch. They are kept because raw data
   is never deleted, not because they mean anything now.

The preregistration (§8) also reserves this directory for the pilot proper — 2 scenarios ×
3 seeds × a shortened duration, with the mock and then with the frozen real model, run
before the main runs and excluded from every analysis. That pilot is a D6 task.

## Batches

Each batch writes its per-run CSVs to `<batch>/`, its decision trails to
`logs/<batch>/`, its execution order to `<batch>_manifest.jsonl` and the concatenation
of its CSVs to `<batch>_all_runs.csv`. The names carry the batch because otherwise a
later batch would overwrite an earlier batch's logs — the runner skips a run whose CSV
exists, but nothing protected the logs.

### `runs/` — 2026-11-15, the D4 pipeline smoke (superseded by A5)

```
python -m experiments.run --controllers fixed,rules,best_static,single_agent \
                          --scenarios S1,S2,S4,S5,N0 --seeds 1,2,3 \
                          --out results/raw/pilot/runs
```

Four arms: `agents` and `agents_no_validator` did not exist yet. The numbers quoted in
`docs/learning-log.md` for 15 November come from this batch.

### `d5/` — 2026-11-17, all six arms, after the hop penalty

```
python -m experiments.run --controllers fixed,rules,best_static,single_agent,agents,agents_no_validator \
                          --scenarios S1,S2,S4,S5,N0 --seeds 1,2,3 \
                          --out results/raw/pilot/d5
```

What it was run to check, and what it showed:

- the two-agent pipeline closes the loop through the shared runner — 90 runs, 0 failed;
- the call budget holds: 2 calls per invocation plus one per retry, 35 calls in the
  busiest run against a ceiling of 3 × 12 = 36 (amendment A4);
- the H4 contrast is measurable: `agents` blocked 34 plans and applied 0 unsafe changes,
  `agents_no_validator` blocked none and applied 6;
- `best_static` applied 12 unsafe changes across 15 runs, which is the hindsight ceiling
  exceeding the overhead budget, exactly as A5 predicts.

### `d6/` — 2026-11-17, the pilot proper (preregistration §8)

```
python -m experiments.run \
  --controllers fixed,rules,best_static,single_agent,agents,agents_no_validator \
  --scenarios S4,S6 --seeds 1,2,3 --duration 150 \
  --out results/raw/pilot/d6
```

2 scenarios x 3 seeds x a shortened duration, all six arms, as §8 prescribes. Its
findings are written up in `docs/pilot-report.md`: the pipeline runs end to end, the
call budget holds (29 of a permitted 36 in the busiest run), and the observed spread
leaves n = 10 sufficient while confirming that n = 3 can support nothing. The real-model
half of the pilot is a D7 task.

### Artefacts of the mock in `runs/` and `d5/`, not findings

**Two things that are artefacts of the mock and not findings.** The
`agents` arm's diagnosis accuracy is 0.0 where `rules` reaches 1.0: the mock ignores TQ
by construction, so it cannot distinguish a grayhole from interference. And every one of
the 34 retries was still rejected, because the mock's answer depends only on the
observation — it cannot revise. Whether a real model revises usefully when told why its
plan was rejected is an open question that only the frozen model can answer, and it is
one of the things the D7 smoke test has to look at.
