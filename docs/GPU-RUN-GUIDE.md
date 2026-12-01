# Running the experiments on a free GPU — step by step

Written for you to follow without reading any of the project's code. About 15 minutes of
your attention, then it runs on its own.

**Why this is worth doing.** On the laptop CPU one 3B call takes ~34 s, so the 70-run H5
batch takes **about 21 hours**. On a free T4 the same batch is roughly **1 hour**. That is
the difference between "finishes with no slack before Wednesday" and "finishes tonight with
room to redo something".

**Why it is scientifically allowed — and the one catch.** I verified in the code that the
simulator's clock does **not** advance while the model is thinking, so a faster machine
cannot change any result (the evidence is in `docs/FLAGS.md`). **But** amendment A11 says
the models are *"served by Ollama on the same machine"*, so using a GPU is a deviation from
the preregistration as written. **That is your decision, not mine** — see the end of this
guide. Everything here is prepared so you can decide in a minute either way.

---

## Before you start

- A **Kaggle** account (preferred — 30 GPU-hours a week, sessions up to 12 h, and it does
  not disconnect when you close the tab). A Google account works for Colab instead, but
  Colab sessions die when idle.
- The code zip: **`mesh_agent_control_gpu.zip`** on your Desktop, next to the repo. I build
  it for you; if it is missing, tell me and I will rebuild it.

---

## Step 1 — upload the code (3 min)

1. Go to <https://www.kaggle.com/datasets> → **New Dataset**.
2. Drag in `mesh_agent_control_gpu.zip`.
3. Title it exactly **`mesh-agent-control`**. Leave it **Private**.
4. **Create**.

*Why a dataset and not a git clone:* the repo is private, and this way you never have to
put a GitHub token into a notebook.

## Step 2 — make a notebook with a GPU (2 min)

1. <https://www.kaggle.com/code> → **New Notebook**.
2. Right-hand panel → **Accelerator** → **GPU T4 x2** (or P100; either is fine).
3. Same panel → **Internet** → **On**. *(Kaggle may ask you to verify your phone number
   once. It is required — the notebook has to download Ollama.)*
4. **+ Add Input** → **Datasets** → your `mesh-agent-control`.

## Step 3 — paste and run the setup cell (5 min, mostly waiting)

Paste this into the first cell and run it. It installs Ollama, starts it, fetches the three
models at the **same Q4_K_M quantisation the laptop used**, and rebuilds the frozen
`mesh-qwen3b:v1` from the project's own committed `Modelfile`.

```python
import os, subprocess, time, zipfile, pathlib, shutil

# 1. the code
src = next(pathlib.Path('/kaggle/input').rglob('mesh_agent_control_gpu.zip'))
zipfile.ZipFile(src).extractall('/kaggle/working/code')
REPO = next(pathlib.Path('/kaggle/working/code').rglob('pyproject.toml')).parent
print('repo at', REPO)

# 2. Ollama
subprocess.run('curl -fsSL https://ollama.com/install.sh | sh', shell=True, check=True)
subprocess.Popen('ollama serve', shell=True,
                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(8)

# 3. the models, at the same quantisation as the laptop
for tag in ('qwen2.5:0.5b', 'qwen2.5:1.5b', 'qwen2.5:3b'):
    subprocess.run(f'ollama pull {tag}', shell=True, check=True)

# 4. the frozen model, from the project's own Modelfile (num_ctx 8192, temp 0, seed 42)
subprocess.run(f'ollama create mesh-qwen3b:v1 -f {REPO}/Modelfile',
               shell=True, check=True)
print(subprocess.run('ollama list', shell=True, capture_output=True, text=True).stdout)

# 5. python deps
subprocess.run(f'pip -q install -r {REPO}/requirements.txt', shell=True, check=True)
subprocess.run(f'pip -q install -e {REPO}', shell=True, check=True)

# 6. point the code at the local Ollama
os.environ.update(LLM_BACKEND='openai', LLM_BASE_URL='http://localhost:11434/v1',
                  LLM_API_KEY='ollama', LLM_MODEL='mesh-qwen3b:v1', LLM_TEMPERATURE='0')
print('nvidia-smi:')
print(subprocess.run('nvidia-smi --query-gpu=name,memory.total --format=csv',
                     shell=True, capture_output=True, text=True).stdout)
```

Check the output says all four models are present (`qwen2.5:0.5b`, `qwen2.5:1.5b`,
`qwen2.5:3b`, `mesh-qwen3b:v1`) and that the quantization column reads **Q4_K_M**.

## Step 4 — THE VERIFICATION. Do not skip this. (3 min)

This is the step that decides whether the GPU data can be used at all. **Amendment A12
(preregistration §9) requires both halves below to pass for all four models.** Half 4a asks
every model one fixed question and compares the answers with the laptop's. Half 4b compares
the SHA-256 of the weight blob Ollama is actually serving.

Why both, in one sentence each: a **digest** match proves the weights are the same bytes but
says nothing about how the runtime decodes them; an **answer** match is evidence the runtime
behaves the same but is one sample of one output distribution. A12 requires both because
either one alone leaves a real way for the two machines to differ.

### Step 4a — identical answers to the fixed prompt

```python
import subprocess, sys
out = subprocess.run(
    [sys.executable, f'{REPO}/experiments/verify_models.py', 'capture',
     '/kaggle/working/gpu_fixed_prompt.json'],
    capture_output=True, text=True)
print(out.stdout, out.stderr)

cmp = subprocess.run(
    [sys.executable, f'{REPO}/experiments/verify_models.py', 'compare',
     f'{REPO}/results/raw/fixed_prompt_reference_laptop.json',
     '/kaggle/working/gpu_fixed_prompt.json'],
    capture_output=True, text=True)
print(cmp.stdout, cmp.stderr)
```

**Read the last line.**

- **`ALL FOUR IDENTICAL`** → the GPU gives the same answers as the laptop. Go to step 5.
- **`MISMATCH -- do not proceed`** → **stop and tell me.** GPU and CPU numerics have
  diverged, which means GPU runs could not be compared against the laptop-produced
  centralised arm. This is not a failure of the setup; it is exactly what the check is for.
  I will continue on the laptop and we lose nothing but the speed-up.

For reference, the laptop's answers were:

| model | answer |
|---|---|
| `qwen2.5:0.5b` | `Network congestion` |
| `qwen2.5:1.5b` | `Configuration mismatch.` |
| `qwen2.5:3b` | `Misconfiguration.` |
| `mesh-qwen3b:v1` | `Misconfiguration.` |

### Step 4b — identical model digests

Same shape, different evidence. This one reads what `ollama show` reports for each model and
extracts the SHA-256 of the weight blob, so a model that was re-pulled at a different
revision is caught even if it happens to answer the fixed prompt the same way.

```python
import subprocess, sys
out = subprocess.run(
    [sys.executable, '-m', 'experiments.model_digests', 'capture',
     '/kaggle/working/gpu_model_digests.json'],
    capture_output=True, text=True, cwd=REPO)
print(out.stdout, out.stderr)

cmp = subprocess.run(
    [sys.executable, '-m', 'experiments.model_digests', 'compare',
     f'{REPO}/results/raw/model_digests_laptop.json',
     '/kaggle/working/gpu_model_digests.json'],
    capture_output=True, text=True, cwd=REPO)
print(cmp.stdout, cmp.stderr)
```

**Read the last line.**

- **`ALL FOUR MODELS BYTE-IDENTICAL`** → half 4b passes.
- **`MISMATCH -- the gate FAILS, stay on the laptop (amendment A12)`** → **stop and tell
  me**, and paste the table it prints. It
  names which model differs and in which field. Everything stays on the laptop; A12 forbids
  re-running the gate with a relaxed comparison.

For reference, the laptop's digests (recorded 2026-12-01 02:50, committed before A12):

| model | manifest id | weight SHA-256 (first 16) |
|---|---|---|
| `qwen2.5:0.5b` | `a8b0c5157701` | `c5396e06af294bd1` |
| `qwen2.5:1.5b` | `65ec06548149` | `183715c435899236` |
| `qwen2.5:3b` | `357c53fb659c` | `5ee4f07cdb9beadb` |
| `mesh-qwen3b:v1` | `78ddecdf6a04` | `5ee4f07cdb9beadb` |

`qwen2.5:3b` and `mesh-qwen3b:v1` share a weight digest **on purpose**: the frozen model is
the same weights with `num_ctx 8192`, `temperature 0` and `seed 42` baked into the Modelfile.
The digest check also prints those three `PARAMETER` lines, and they must match too — if the
Modelfile were built differently on the GPU machine, that is where it shows up.

### Step 4c — label the machine, before any run

A12 requires every row to record which machine produced it. One line, and it must come
**before** step 5:

```python
os.environ['MESH_MACHINE'] = 'kaggle-t4'   # or whatever nvidia-smi named in step 3
```

If you forget this, the rows claim to be laptop rows and I would have to throw them away.

## Step 5 — run the experiments (then leave it alone)

```python
import subprocess, sys
# H5: the decentralised arm at 3B -- the priority batch
subprocess.run([sys.executable, '-m', 'experiments.run',
                '--scenarios', 'S1,S2,S3,S4,S5,S6,N0',
                '--controllers', 'agents_local',
                '--seeds', '1,2,3,4,5,6,7,8,9,10',
                '--out', '/kaggle/working/out/raw'],
               cwd=REPO, check=False)
```

It prints one line per run. It is **resumable**: if the session dies, re-run the same cell
and it skips whatever is already done.

When it finishes, add a second cell for H6:

```python
subprocess.run([sys.executable, '-m', 'experiments.run',
                '--scenarios', 'S2,S4,S6', '--controllers', 'agents_local',
                '--seeds', '1,2,3,4,5', '--out', '/kaggle/working/out/raw_05b'],
               cwd=REPO, check=False,
               env={**os.environ, 'LLM_MODEL': 'qwen2.5:0.5b'})
subprocess.run([sys.executable, '-m', 'experiments.run',
                '--scenarios', 'S2,S4,S6', '--controllers', 'agents_local',
                '--seeds', '1,2,3,4,5', '--out', '/kaggle/working/out/raw_15b'],
               cwd=REPO, check=False,
               env={**os.environ, 'LLM_MODEL': 'qwen2.5:1.5b'})
```

## Step 6 — get the results back to me

```python
import shutil
shutil.make_archive('/kaggle/working/gpu_results', 'zip', '/kaggle/working/out')
print('download /kaggle/working/gpu_results.zip from the Output panel on the right')
```

Download that zip and put it on your Desktop. Tell me it is there and I will take it from
there — I will check every row's recorded environment, confirm no cell is split across two
machines, and fold it into the results.

---

## The status of this guide — amendment A12 is now committed

**Updated 2026-12-01 12:10.** Amendment **A12** is written and committed
(`docs/preregistration.md` §9), so the decision this section used to ask for has been
made in the only way it could be made legitimately: **before any H5, H6 or H7 row
existed**. Verified at the time of writing — zero `agents_local` rows in
`results/raw/all_runs.csv`.

**What A12 permits.** A Kaggle GPU may produce evaluation rows **only** if the step-4 gate
passes in both halves — identical fixed-prompt answers **and** identical weight digests, for
all four models. If either half fails for any one model, everything stays on the laptop and
the gate is not re-run under relaxed terms.

**What A12 does not do.** It does not move the work to a GPU, and it is not a request for
you to open Kaggle. **The laptop runs are already going** and the laptop is expected to
finish; the current estimate is ~15 h for H5 plus H6, which lands overnight before the
Wednesday deadline. A12 exists so that *if* the laptop falls behind, a second machine is a
gate to pass rather than a rule to bend at 03:00.

**So the only thing you might be asked for later** is to run the setup and verification
cells above, and only if I flag that the laptop will not finish in time. Until such a flag
appears in `docs/FLAGS.md`, ignore this guide.

**The four conditions that hold either way** (A12.3, restated here so this guide is
self-contained):

1. **No cell is ever split across machines.** If the GPU produces S4 seeds 1–10 and the
   laptop has already produced S4 seed 3, one of them is kept and the other discarded — they
   are never blended — and the restart is recorded.
2. **Every row records its machine**, via `MESH_MACHINE` (step 4c), defaulting to `laptop`.
3. **`decision_latency_s` is never compared across machines.** It is reported per machine,
   and no hypothesis is judged on it.
4. **Cost across arms is calls and tokens per run**, never seconds — `llm_calls`,
   `prompt_tokens`, `completion_tokens`. That is already how H5d is written in A11.
