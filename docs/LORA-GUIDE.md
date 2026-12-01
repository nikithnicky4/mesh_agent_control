# Fine-tuning the small model on a free GPU — step by step

For hypothesis **H7**: does a LoRA-fine-tuned 0.5B beat the *same* model untuned? This
guide is written so you can run it without reading the project's code.

**You cannot start this until the dataset is frozen.** I will say so in
`docs/STATUS.md`, and the file `results/dataset/dataset_v1.jsonl` plus its hash in
`results/dataset/DATASHEET.md` will exist. If they are not there yet, this guide is not
ready for you.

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

1. <https://www.kaggle.com/datasets> → **New Dataset**.
2. Drag in **`results/dataset/dataset_v1.jsonl`** from the repo.
3. Title it **`mesh-local-dataset`**. Private. **Create**.

## Step 2 — notebook with a GPU (2 min)

1. <https://www.kaggle.com/code> → **New Notebook**.
2. **Accelerator → GPU T4 x2**. **Internet → On**.
3. **+ Add Input** → your `mesh-local-dataset`.

## Step 3 — install (3 min)

```python
!pip -q install -U "transformers>=4.44" "peft>=0.12" "trl>=0.9" datasets accelerate bitsandbytes
import torch
print(torch.cuda.get_device_name(0), torch.cuda.is_bf16_supported())
```

If the second value prints `False` you are on a **T4**, which is normal: the notebook uses
fp16 automatically. If it prints `True` you got an L4 or A100 and it uses bf16, which is
slightly more stable. Either is fine; the script picks for you.

## Step 4 — train (40–60 min, unattended)

Paste and run. It trains **three** adapters — on 200, 1 000 and all examples — because the
data-size curve is one of the exploratory results. If you are short of time, run only the
`"all"` one: it is the one H7 needs.

```python
import json, pathlib, torch
from datasets import Dataset
from transformers import AutoModelForCausalLM, AutoTokenizer, TrainingArguments
from peft import LoraConfig, get_peft_model
from trl import SFTTrainer, DataCollatorForCompletionOnlyLM

SRC   = next(pathlib.Path('/kaggle/input').rglob('dataset_v1.jsonl'))
BASE  = "Qwen/Qwen2.5-0.5B-Instruct"
DTYPE = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16

rows = [json.loads(l) for l in open(SRC, encoding='utf-8')]
train = [r for r in rows if r["split"] == "train"]
print(f"{len(rows)} examples, {len(train)} in the training split")

tok = AutoTokenizer.from_pretrained(BASE)

def to_text(r):
    # The same shape the agent sees at run time: system + user -> assistant JSON.
    return tok.apply_chat_template(
        [{"role": "system",    "content": r["system"]},
         {"role": "user",      "content": r["user"]},
         {"role": "assistant", "content": json.dumps(r["answer"], separators=(",", ":"))}],
        tokenize=False)

for size in (200, 1000, len(train)):
    name = "all" if size == len(train) else str(size)
    subset = train[:size]
    ds = Dataset.from_dict({"text": [to_text(r) for r in subset]})

    model = AutoModelForCausalLM.from_pretrained(BASE, torch_dtype=DTYPE, device_map="auto")
    model = get_peft_model(model, LoraConfig(
        r=16, lora_alpha=32, lora_dropout=0.05, bias="none", task_type="CAUSAL_LM",
        target_modules=["q_proj","k_proj","v_proj","o_proj",
                        "gate_proj","up_proj","down_proj"]))
    model.print_trainable_parameters()

    trainer = SFTTrainer(
        model=model, train_dataset=ds, dataset_text_field="text", max_seq_length=1024,
        data_collator=DataCollatorForCompletionOnlyLM("<|im_start|>assistant", tokenizer=tok),
        args=TrainingArguments(
            output_dir=f"/kaggle/working/lora_{name}",
            num_train_epochs=3, per_device_train_batch_size=2,
            gradient_accumulation_steps=8,          # effective batch 16, as A11 fixes
            learning_rate=2e-4, lr_scheduler_type="cosine", warmup_ratio=0.03,
            logging_steps=20, save_strategy="no",
            fp16=(DTYPE is torch.float16), bf16=(DTYPE is torch.bfloat16),
            gradient_checkpointing=True, report_to=[]))
    trainer.train()
    trainer.model.save_pretrained(f"/kaggle/working/adapter_{name}")
    del model, trainer; torch.cuda.empty_cache()
    print("done:", name)
```

## Step 5 — merge and export as Q4_K_M (10 min)

```python
!git clone -q https://github.com/ggerganov/llama.cpp /kaggle/working/llama.cpp
!pip -q install -r /kaggle/working/llama.cpp/requirements.txt
!cd /kaggle/working/llama.cpp && make -j4 llama-quantize 2>/dev/null | tail -2

import torch, subprocess
from transformers import AutoModelForCausalLM, AutoTokenizer
from peft import PeftModel

for name in ("200", "1000", "all"):
    m = AutoModelForCausalLM.from_pretrained(BASE, torch_dtype=torch.float16)
    m = PeftModel.from_pretrained(m, f"/kaggle/working/adapter_{name}").merge_and_unload()
    out = f"/kaggle/working/merged_{name}"
    m.save_pretrained(out); AutoTokenizer.from_pretrained(BASE).save_pretrained(out)
    subprocess.run(f"python /kaggle/working/llama.cpp/convert_hf_to_gguf.py {out} "
                   f"--outfile /kaggle/working/{name}-f16.gguf --outtype f16",
                   shell=True, check=True)
    # Q4_K_M -- the same quantisation as every other model in the project
    subprocess.run(f"/kaggle/working/llama.cpp/llama-quantize "
                   f"/kaggle/working/{name}-f16.gguf "
                   f"/kaggle/working/mesh-qwen05b-{name}-q4km.gguf Q4_K_M",
                   shell=True, check=True)
    del m; torch.cuda.empty_cache()

!ls -la /kaggle/working/*q4km.gguf
```

Each file should be roughly **0.4 GB**.

## Step 6 — download and tell me

Download the `*-q4km.gguf` files from the Output panel on the right and put them on your
Desktop. Then tell me they are there.

I will do the rest: build each into Ollama with the project's own Modelfile settings, run
the offline accuracy check on the frozen test set, and then the H7 simulation runs. You do
not need to touch the laptop side.

---

## If something goes wrong

- **Out of memory.** Lower `per_device_train_batch_size` to 1 and raise
  `gradient_accumulation_steps` to 16. The effective batch stays 16, which is what A11
  fixes; the batch *split* is a hardware detail and changing it is fine.
- **The session dies mid-training.** Re-run step 4. Nothing is lost but time.
- **`DataCollatorForCompletionOnlyLM` complains about the template.** Tell me and I will
  adjust the marker string — it depends on Qwen's chat template and is the one line here
  most likely to need a tweak.
- **Anything else.** Stop and tell me rather than changing hyperparameters. A11 allows
  exactly one configuration, and a second one chosen after seeing the first one's result
  would not be reportable.
