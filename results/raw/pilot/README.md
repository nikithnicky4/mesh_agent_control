# Pilot runs — **not results**

These rows exist to show that the pipeline runs end to end. They must never appear in a
figure, a table or a claim in the paper. Three reasons, any one of which is enough:

1. **The LLM arm used the deterministic mock backend** (`env_llm_model = mock`), which is
   a test double for the plumbing, not a model. It reasons only about which probes failed
   and ignores the TQ evidence entirely, so its diagnoses are not a measurement of
   anything. The frozen real model has not been run yet.
2. **Two of the six arms do not exist yet.** `agents` and `agents_no_validator` are the
   monitor + planner pipeline, built on D5. Without them H1 and H4 cannot be evaluated.
3. **Three seeds, not ten** (preregistration §4 fixes ten for the confirmatory runs).

The preregistration (§8) also reserves this directory for the pilot proper — 2 scenarios ×
3 seeds × a shortened duration, with the mock and then with the frozen real model, run
before the main runs and excluded from every analysis. That pilot is a D6 task; what is
here now is the D4 pipeline smoke, kept because it is real output of the real runner and
because the numbers in `docs/learning-log.md` for 15 November come from it.

Produced by:

```
python -m experiments.run --controllers fixed,rules,best_static,single_agent \
                          --scenarios S1,S2,S4,S5,N0 --seeds 1,2,3 \
                          --out results/raw/pilot/runs
```

`runs/` holds one CSV per run, `logs/` the full decision trail of each run (every
observation point, diagnosis, plan, validator verdict and applied action),
`manifest.jsonl` the order the runs were executed in, and `all_runs.csv` the
concatenation of `runs/`.
