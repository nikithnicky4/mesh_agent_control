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

## Step 4 — THE VERIFICATION. Do not skip this. (2 min)

This is the step that decides whether the GPU data can be used at all. It asks all four
models one fixed question and compares the answers with what the **laptop** produced.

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

## The decision this guide needs from you

Amendment A11 fixes the serving conditions as *"served by Ollama on the same machine"*. A
GPU is a different machine, so there are exactly two clean options and **both are
defensible**:

**Option A — laptop only.** Nothing in the preregistration changes. H5 takes ~21 h and
finishes before Wednesday with little slack. This is the conservative choice and it needs no
decision from you at all: it is what I am already doing.

**Option B — use the GPU.** This needs a new amendment (**A12**), dated and committed
*before* the H5 runs, recording that the hardware changed and why it cannot affect a
behavioural result: the code evidence that simulated time does not advance during a call,
plus the step-4 verification showing the models give identical answers on both machines.
The one column that genuinely differs is `decision_latency_s`, which is a cost measurement,
and the paper would say so.

I have **not** written A12 and will not write it on my own initiative, because the
preregistration is yours and the rule we agreed is that I do not amend it to make my own
work easier. Tell me "do option B" and I will write A12 before any GPU row is used.

**Either way, no single cell is ever split across two machines.** If the GPU produces S4
seeds 1–10 and the laptop has already produced S4 seed 3, I keep one of them and discard
the other — I do not blend them — and I record which machine every row came from.
