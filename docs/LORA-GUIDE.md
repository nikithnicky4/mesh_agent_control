# Fine-tuning the small model on a free GPU — step by step

For hypothesis **H7**: does a LoRA-fine-tuned 0.5B beat the *same* model untuned? This
guide is written so you can run it without reading the project's code.

**You cannot start this until the dataset is frozen.** I will write
*"LORA-GUIDE ready — Nikith: run it"* in `docs/STATUS.md`, and the file
`results/dataset/dataset_v1.jsonl` plus its SHA-256 in `results/dataset/DATASHEET.md` will
exist and be committed. If that sentence is not in STATUS.md yet, this guide is not ready
for you and the numbers in it are not final.

**Why a GPU.** On this laptop (no CUDA device) three epochs over ~4 000 examples would take
about **107 hours** for the 0.5B. On a free T4 it is **40–60 minutes**. Measured, not
guessed — the arithmetic is in `docs/decentralised-plan.md` §10.2.

---

## What must not change, and why

A11 §A11.4 fixes three things that make H7 interpretable. If any of them slips, H7 stops
measuring the tuning and starts measuring something else, so the notebook below pins all
three and you should not edit those lines:

1. **Export at Q4_K_M.** Every model in the project is Q4_K_M. If the tuned model were
   served at fp16, H7 would compare a tuning effect against a quantisation effect.
2. **Serve through the same Modelfile** — `num_ctx` 8192, temperature 0, seed 42.
3. **Train on seeds 11–30 only.** H7 is evaluated on seeds 1–5. The dataset I freeze
   already enforces this split, and the notebook never sees the evaluation seeds.

A11 also fixes the hyperparameters — rank 16, alpha 32, dropout 0.05, 3 epochs, effective
batch 16, lr 2e-4 cosine with 3 % warm-up, max sequence 1024, loss on the completion only
— and says **exactly one training configuration is run**. If it fails, that is the result.
Please do not sweep them to get a nicer number; that would turn H7 into a hyperparameter
search reported as a single test.

---

## Step 1 — upload the dataset (2 min)

**First expand the dataset**, because the repo carries it gzipped (1.56 MB instead of
58.6 MB). In the project folder:

```
.venv\Scripts\python.exe -m experiments.dataset_unpack
```

It prints the SHA-256 and **refuses to write** anything that is not the frozen dataset, so
if it succeeds you are holding the right file. Then:

1. <https://www.kaggle.com/datasets> → **New Dataset**.
2. Drag in **`results/dataset/dataset_v1.jsonl`** (the file just expanded, not the `.gz`).
3. Title it **`mesh-local-dataset`**. Private. **Create**.

## Step 2 — notebook with a GPU (2 min)

1. <https://www.kaggle.com/code> → **New Notebook**.
2. **Accelerator → GPU T4 x2**. **Internet → On**.
3. **+ Add Input** → your `mesh-local-dataset`.

## Step 3 — install (3 min). **The versions are pinned. Do not relax them.**

```python
# MUST come before torch is imported anywhere in the session.
# Kaggle gives you TWO T4s. Left alone, Trainer wraps the model in DataParallel across
# both -- which crashed on the first scatter, and would also have doubled the effective
# batch from 16 to 32. A11 fixes the effective batch at 16, so one GPU it is.
import os
os.environ["CUDA_VISIBLE_DEVICES"] = "0"

!pip -q install "trl==0.11.4" "transformers==4.46.3" "peft==0.13.2" \
                "datasets==3.1.0" "accelerate==1.1.1"

import torch
major, _ = torch.cuda.get_device_capability(0)
DTYPE = torch.bfloat16 if major >= 8 else torch.float16
print(torch.cuda.get_device_name(0), "| compute", major, "| dtype", DTYPE)
print("visible GPUs:", torch.cuda.device_count(), "(must be 1)")
```

**`bitsandbytes` is deliberately not installed.** Version 0.44.1 is incompatible with the
Triton that Kaggle ships and fails at import with `No module named 'triton.ops'`. It is a
quantised-training library and **this is an fp16 LoRA — nothing here uses it**, so the fix
is to remove it, not to pin a different version.

**The dtype is chosen by compute capability, not by `is_bf16_supported()`.** On a T4 torch
reports bf16 as "supported" because it can *emulate* it, which is slow and not what you
want. Compute capability ≥ 8 (Ampere and later) has real bf16 hardware; a T4 is 7.5, so it
takes fp16. **The recorded runs use fp16.**

**Why exact pins and not `>=`.** The guide used to say `trl>=0.9`, which today installs
trl 0.2x — and in those versions the training cell below **cannot run**: `SFTTrainer` no
longer accepts `dataset_text_field` or `max_seq_length` (they moved into `SFTConfig`), and
`DataCollatorForCompletionOnlyLM` was removed. You would have hit a `TypeError` on a Kaggle
session with the clock running, and no way to tell whether the recipe or the library was
wrong.

**What I verified on 2026-12-01, against the actual package sources** rather than from
memory — I downloaded the wheels and read the signatures out of them:

| checked | result |
|---|---|
| `trl==0.11.4` exports `SFTTrainer`, `SFTConfig`, `DataCollatorForCompletionOnlyLM` | yes, all three from the top level |
| `SFTConfig` has `dataset_text_field`, `max_seq_length`, `packing`, `dataset_kwargs` | yes — so the cell below uses `SFTConfig` and raises **no deprecation warning** |
| `DataCollatorForCompletionOnlyLM(response_template, instruction_template=None, *args, mlm=False, …)` | matches the call below; `tokenizer=` passes through `**kwargs` |
| the 11 names trl 0.11.4 imports from `transformers` | all present in `transformers==4.46.3` |
| `LoraConfig`, `get_peft_model`, `PeftModel` | all present in `peft==0.13.2` |

If it prints **compute 7** you are on a T4 and the run uses fp16, which is the normal case.
Compute 8 or higher means an L4 or A100 and bf16. Either is fine — the cell picks.

**`visible GPUs` must print `1`.** If it prints 2, the `CUDA_VISIBLE_DEVICES` line ran
after torch was already imported: restart the kernel and run this cell first.

### Step 3b — prove the signatures before spending an hour on training

Run this. It takes 10 seconds and it fails *now* rather than 40 minutes into step 4.

```python
import inspect, trl, transformers, peft
from trl import SFTTrainer, SFTConfig, DataCollatorForCompletionOnlyLM

print("trl", trl.__version__, "| transformers", transformers.__version__,
      "| peft", peft.__version__)

cfg = set(inspect.signature(SFTConfig.__init__).parameters)
assert {"dataset_text_field", "max_seq_length", "packing"} <= cfg, sorted(cfg)

col = inspect.signature(DataCollatorForCompletionOnlyLM.__init__).parameters
assert "response_template" in col, list(col)

sft = set(inspect.signature(SFTTrainer.__init__).parameters)
assert {"model", "args", "train_dataset", "data_collator", "tokenizer"} <= sft, sorted(sft)
print("signatures OK -- step 4 will run")
```

If any assertion fails, **stop and tell me the printed versions.** It means pip resolved
something other than the pins, which it does when another installed package conflicts, and
I would rather fix the pin than have you guess at the call.

## Step 4 — train (40–60 min, unattended)

Paste and run. It trains **three** adapters — on 200, 1 000 and all examples — because the
data-size curve is one of the exploratory results. If you are short of time, run only the
`"all"` one: it is the one H7 needs, and the curve is first on the cut list.

**The subsets are not chosen here.** Every train row in the frozen dataset carries a
`subset_rank`, assigned by shuffling the train split **once** with seed `20261201` inside
`experiments/build_dataset.py`. The 200-example subset *is* `subset_rank < 200`.

This matters more than it looks. The rows are generated sorted by scenario, so an
unshuffled `train[:200]` would contain only the first few scenarios — and the data-size
curve would then measure *which scenarios a prefix happened to contain* rather than how
much data the model needs. Doing the shuffle in the generator instead of here also means
"the 200-example subset" names one reproducible set of rows, hashed into the frozen dataset
before any training, rather than whatever the notebook's library version drew.

```python
import json, pathlib, torch
from datasets import Dataset
from transformers import AutoModelForCausalLM, AutoTokenizer
from peft import LoraConfig, get_peft_model
from trl import SFTTrainer, SFTConfig, DataCollatorForCompletionOnlyLM

SRC   = next(pathlib.Path('/kaggle/input').rglob('dataset_v1.jsonl'))
BASE  = "Qwen/Qwen2.5-0.5B-Instruct"
# DTYPE comes from step 3: real bf16 hardware (compute >= 8) or fp16 on a T4.

rows  = [json.loads(l) for l in open(SRC, encoding='utf-8')]
train = sorted((r for r in rows if r["split"] == "train"), key=lambda r: r["subset_rank"])
assert [r["subset_rank"] for r in train] == list(range(len(train))), "dataset not frozen?"
print(f"{len(rows)} examples, {len(train)} in the training split (frozen shuffled order)")

tok = AutoTokenizer.from_pretrained(BASE)

def to_text(r):
    # The same shape the agent sees at run time: system + user -> assistant JSON.
    return tok.apply_chat_template(
        [{"role": "system",    "content": r["system"]},
         {"role": "user",      "content": r["user"]},
         {"role": "assistant", "content": json.dumps(r["answer"], separators=(",", ":"))}],
        tokenize=False)

for size in (200, 1000, len(train)):
    name   = "all" if size == len(train) else str(size)
    subset = train[:size]              # == subset_rank < size, guaranteed by the assert
    ds     = Dataset.from_dict({"text": [to_text(r) for r in subset]})

    # device_map={"": 0}, not "auto": with one visible GPU "auto" can still produce a
    # sharded/offloaded placement that Trainer then wraps awkwardly. Pin it to device 0.
    model = AutoModelForCausalLM.from_pretrained(
        BASE, torch_dtype=DTYPE, device_map={"": 0}
    )
    # Required BEFORE get_peft_model when gradient checkpointing is on with LoRA: the
    # base weights are frozen, so without this the checkpointed inputs carry no
    # requires_grad and the backward pass has nothing to attach to.
    model.enable_input_require_grads()
    model = get_peft_model(model, LoraConfig(
        r=16, lora_alpha=32, lora_dropout=0.05, bias="none", task_type="CAUSAL_LM",
        target_modules=["q_proj","k_proj","v_proj","o_proj",
                        "gate_proj","up_proj","down_proj"]))
    model.print_trainable_parameters()

    trainer = SFTTrainer(
        model=model,
        train_dataset=ds,
        tokenizer=tok,
        # Loss on the assistant's JSON only, never on the prompt. Qwen's chat template
        # opens the answer with "<|im_start|>assistant".
        data_collator=DataCollatorForCompletionOnlyLM("<|im_start|>assistant", tokenizer=tok),
        args=SFTConfig(
            output_dir=f"/kaggle/working/lora_{name}",
            dataset_text_field="text",      # in SFTConfig, not SFTTrainer, since trl 0.11
            max_seq_length=1024,
            packing=False,                  # packing would cross example boundaries
            dataset_kwargs={"add_special_tokens": False},  # the template already added them
            num_train_epochs=3,
            per_device_train_batch_size=2,
            gradient_accumulation_steps=8,  # effective batch 16, as A11 fixes
            learning_rate=2e-4, lr_scheduler_type="cosine", warmup_ratio=0.03,
            logging_steps=20, save_strategy="no",
            fp16=(DTYPE is torch.float16), bf16=(DTYPE is torch.bfloat16),
            gradient_checkpointing=True, report_to=[]))
    trainer.train()
    trainer.model.save_pretrained(f"/kaggle/working/adapter_{name}")
    del model, trainer; torch.cuda.empty_cache()
    print("done:", name)
```

**Sanity check before you move on.** The training loss should *fall* — roughly 2 or above
at the start, well under 1 by the end. If it sits flat near zero from step 1, the
completion-only collator masked everything and the model learned nothing. Tell me and I
will fix the marker string; that is the one line here most likely to need a tweak.

### `max_seq_length = 1024` fits every example — with 6 tokens to spare

Measured on 2026-12-01 with Qwen2.5's **own** tokenizer and its **own** chat template
(both pulled from `Qwen/Qwen2.5-0.5B-Instruct`), over the frozen dataset:

| split | median | p95 | p99 | **max** | over 1024 |
|---|---|---|---|---|---|
| train (all 11 748) | 951 | 1 003 | 1 011 | **1 018** | **0** |
| train, `subset_rank < 200` | 949 | 1 003 | 1 011 | 1 011 | **0** |
| train, `subset_rank < 1000` | 950 | 1 003 | 1 011 | 1 011 | **0** |
| test (2 595) | 951 | 1 003 | 1 011 | 1 011 | **0** |

**Nothing is truncated and nothing is silently masked, so the run is sound.** The check
exists because the failure would be invisible: `SFTTrainer` truncates at
`max_seq_length`, and if truncation cut the sequence before `<|im_start|>assistant`, the
completion-only collator would find no response template and mask the **entire** example —
which then contributes nothing to the loss, with no error and no warning you would notice.

**Where the budget goes** (approximate; BPE merges across boundaries, so the parts do not
sum exactly to the whole):

- **595 tokens — the system prompt**, identical in every example. 58 % of the budget is
  spent before the node's own view is even mentioned.
- ~320 median / **387 max** — the local view, which is what actually varies.
- ~21 — the answer. ~13 — role markers and newlines.

**The margin is 6 tokens, and A11 fixes `max_seq_length` at 1024, so it stays at 1024.**
This is recorded as a risk, not acted on: any future growth in the system prompt or the
local view would start truncating, and the first symptom would be a quietly lower loss
rather than an error. If the prompt is ever edited, re-run this check **before** training.

## Step 5 — merge and export as Q4_K_M (15 min)

**llama.cpp is built with CMake.** The old `make llama-quantize` no longer works — upstream
removed the Makefile — and the previous version of this guide still said `make`, with
`2>/dev/null` hiding the failure. You would have reached the quantise step and got "file
not found" with no clue why.

```python
!git clone -q https://github.com/ggerganov/llama.cpp /kaggle/working/llama.cpp
!pip -q install -r /kaggle/working/llama.cpp/requirements.txt
# CMake, CPU-only: we need the quantiser, not inference.
!cmake -S /kaggle/working/llama.cpp -B /kaggle/working/llama.cpp/build \
       -DCMAKE_BUILD_TYPE=Release -DLLAMA_CURL=OFF -DGGML_CUDA=OFF > /tmp/cmake.log 2>&1 \
       || tail -30 /tmp/cmake.log
!cmake --build /kaggle/working/llama.cpp/build --config Release \
       -t llama-quantize -j4 > /tmp/build.log 2>&1 || tail -30 /tmp/build.log

# Find the binary rather than assume where CMake put it -- the path has moved before.
import glob
QUANT = next(iter(glob.glob('/kaggle/working/llama.cpp/build/**/llama-quantize',
                            recursive=True)), None)
print("quantiser:", QUANT)
assert QUANT, "llama-quantize was not built -- paste /tmp/build.log here and stop"
```

Then merge, convert and quantise. **Note the extra `base` entry** — the untuned model goes
through the *same* pipeline, for the reason below.

```python
import torch, subprocess
from transformers import AutoModelForCausalLM, AutoTokenizer
from peft import PeftModel

for name in ("base", "200", "1000", "all"):
    m = AutoModelForCausalLM.from_pretrained(BASE, torch_dtype=torch.float16)
    if name != "base":                     # "base" is the untuned model: no adapter
        m = PeftModel.from_pretrained(m, f"/kaggle/working/adapter_{name}").merge_and_unload()
    out = f"/kaggle/working/merged_{name}"
    m.save_pretrained(out); AutoTokenizer.from_pretrained(BASE).save_pretrained(out)
    subprocess.run(f"python /kaggle/working/llama.cpp/convert_hf_to_gguf.py {out} "
                   f"--outfile /kaggle/working/{name}-f16.gguf --outtype f16",
                   shell=True, check=True)
    # Q4_K_M -- the same quantisation as every other model in the project
    subprocess.run(f"{QUANT} /kaggle/working/{name}-f16.gguf "
                   f"/kaggle/working/mesh-qwen05b-{name}-q4km.gguf Q4_K_M",
                   shell=True, check=True)
    del m; torch.cuda.empty_cache()

!ls -la /kaggle/working/*q4km.gguf
```

Four files, each roughly **0.4 GB**: `mesh-qwen05b-base-q4km.gguf`, and `-200-`, `-1000-`,
`-all-`.

### Why the untuned model is exported too

**H7 itself does not change.** A11.4 compares the tuned 0.5B against **Ollama's own
`qwen2.5:0.5b`** — which is the 0.5B arm of H6 — and that is exactly how it will be
reported, with the same metrics and the same verdict rule.

But Ollama's `qwen2.5:0.5b` was quantised to Q4_K_M by whoever built that Ollama model, and
ours is quantised by the llama.cpp commit you just cloned. Both are called "Q4_K_M" and they
are not guaranteed to be the same bytes. So if the tuned model wins, a sceptic can ask
whether it won because of the tuning or because of the quantiser — and A11.4 names closing
exactly that kind of gap as confound 1.

`mesh-qwen05b-base-q4km.gguf` closes it. Same weights as Ollama's 0.5B, through **our**
merge → convert → quantise path, with no adapter:

- **tuned vs pipeline-base** isolates the tuning with the quantiser held fixed;
- **pipeline-base vs Ollama's 0.5B** measures what the quantiser alone is worth.

Both are reported as extra checks **beside** the preregistered H7, never in place of it. No
amendment is needed: adding a descriptive control changes no hypothesis, no metric and no
threshold.

## Step 6 — download and tell me

Download **all four** `*-q4km.gguf` files from the Output panel on the right and put them
on your Desktop. Then tell me they are there.

The `base` one matters as much as the tuned ones — it is the control that separates the
tuning effect from the quantiser, and without it a sceptic can explain away any H7 result.

I will do the rest: build each into Ollama with the project's own Modelfile settings, run
the offline accuracy check on the frozen test set, and then the H7 simulation runs. You do
not need to touch the laptop side.

---

## If something goes wrong

- **Out of memory.** Lower `per_device_train_batch_size` to 1 and raise
  `gradient_accumulation_steps` to 16. The effective batch stays 16, which is what A11
  fixes; the batch *split* is a hardware detail and changing it is fine.
- **`No module named 'triton.ops'`.** `bitsandbytes` is being installed by something.
  It is not needed — see step 3 — and 0.44.1 is incompatible with Kaggle's Triton.
- **A crash inside `DataParallel`, or a scatter error.** `CUDA_VISIBLE_DEVICES` was not
  set before torch was imported, so Trainer is using both T4s. Restart the kernel and run
  step 3 first. This also matters for the result, not just for the crash: two GPUs would
  double the effective batch to 32, and A11 fixes it at 16.
- **A crash at `get_peft_model`, or "element 0 of tensors does not require grad".**
  `model.enable_input_require_grads()` is missing or ran after `get_peft_model`.
- **The session dies mid-training.** Re-run step 4. Nothing is lost but time.
- **Step 3b's assertions fail.** pip resolved something other than the pins. Paste the
  printed versions and stop. Do not "fix" the call to match whatever got installed: the
  cell is written against trl 0.11.4, whose signatures I verified from the wheel, and a
  newer trl needs a different recipe rather than a tweaked line.
- **`DataCollatorForCompletionOnlyLM` complains about the template, or the loss is flat at
  zero.** Both are the same cause: the marker string did not match Qwen's chat template, so
  every token got masked. Tell me and I will adjust it — that is the one line here most
  likely to need a tweak.
- **`llama-quantize` not found after step 5.** The CMake build failed. Paste the tail of
  `/tmp/build.log`. Do not fall back to `make`: upstream removed the Makefile, so it cannot
  work.
- **Anything else.** Stop and tell me rather than changing hyperparameters. A11 allows
  exactly one configuration, and a second one chosen after seeing the first one's result
  would not be reportable.
