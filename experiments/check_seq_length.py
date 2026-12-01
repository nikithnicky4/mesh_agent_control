"""Does any dataset example overflow the fine-tune's max_seq_length?

    python -m experiments.check_seq_length
    python -m experiments.check_seq_length --max-seq 1024 --tokenizer <path to tokenizer.json>

**Run this before any training run, and again after any edit to the local-agent prompt.**

The failure it guards against is silent. `SFTTrainer` truncates at `max_seq_length`, and
`DataCollatorForCompletionOnlyLM` masks everything before the response template
`<|im_start|>assistant`. If truncation cuts a sequence *before* that marker, the collator
finds no marker at all and masks the **entire** example: it contributes nothing to the
loss, with no error and no warning. The model then trains on fewer examples than the paper
claims, and the only symptom is a loss curve that looks slightly better than it should.

**Measured, not estimated.** Each example is rendered through Qwen2.5's own chat template
and tokenized as one string with Qwen2.5's own tokenizer. Summing the parts would be wrong:
BPE merges across the boundaries between system, user and answer.

The tokenizer is not vendored -- it is ~7 MB -- so the first run downloads
`tokenizer.json` from `Qwen/Qwen2.5-0.5B-Instruct` into the cache directory and reuses it.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATASET = ROOT / "results" / "dataset" / "dataset_v1.jsonl"
CACHE = ROOT / ".cache" / "qwen25-tokenizer.json"
TOKENIZER_URL = (
    "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/resolve/main/tokenizer.json"
)

#: A11 fixes this. The check reports against it; it never changes it.
MAX_SEQ_DEFAULT = 1024
MARKER = "<|im_start|>assistant"

#: The subsets the exploratory data-size curve trains on, by `subset_rank`.
CURVE_POINTS = (200, 1000)


def chat_text(row: dict) -> str:
    """Qwen2.5's ChatML rendering of system + user + assistant.

    Verified against the `chat_template` in the model's own `tokenizer_config.json`: the
    system message is emitted once before the loop, and the loop then emits user and
    assistant as `<|im_start|>{role}\\n{content}<|im_end|>\\n`.
    """
    answer = json.dumps(row["answer"], separators=(",", ":"))
    return (
        f"<|im_start|>system\n{row['system']}<|im_end|>\n"
        f"<|im_start|>user\n{row['user']}<|im_end|>\n"
        f"<|im_start|>assistant\n{answer}<|im_end|>\n"
    )


def tokenizer(path: Path | None = None):
    try:
        from tokenizers import Tokenizer
    except ImportError:
        raise SystemExit("pip install tokenizers  (a few MB; no torch needed)")
    if path is not None:
        return Tokenizer.from_file(str(path))
    if not CACHE.exists():
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        print(f"downloading the Qwen2.5 tokenizer to {CACHE} (once)")
        with urllib.request.urlopen(TOKENIZER_URL, timeout=120) as response:  # noqa: S310
            CACHE.write_bytes(response.read())
    return Tokenizer.from_file(str(CACHE))


def analyse(name: str, rows: list[dict], tok, max_seq: int) -> dict:
    marker_ids = tok.encode(MARKER, add_special_tokens=False).ids
    width = len(marker_ids)
    lengths: list[int] = []
    over = fully_masked = answer_cut = 0
    for row in rows:
        ids = tok.encode(chat_text(row), add_special_tokens=False).ids
        lengths.append(len(ids))
        if len(ids) <= max_seq:
            continue
        over += 1
        start = next(
            (i for i in range(len(ids) - width + 1) if ids[i : i + width] == marker_ids),
            -1,
        )
        if start < 0 or start + width > max_seq:
            fully_masked += 1
        else:
            answer_cut += 1
    lengths.sort()

    def pct(q: float) -> int:
        return lengths[min(len(lengths) - 1, int(q * len(lengths)))] if lengths else 0

    return {
        "name": name,
        "n": len(rows),
        "median": pct(0.5),
        "p95": pct(0.95),
        "p99": pct(0.99),
        "max": lengths[-1] if lengths else 0,
        "over": over,
        "fully_masked": fully_masked,
        "answer_truncated": answer_cut,
        "headroom": max_seq - (lengths[-1] if lengths else 0),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--max-seq", type=int, default=MAX_SEQ_DEFAULT)
    parser.add_argument("--tokenizer", default=None)
    parser.add_argument("--dataset", default=str(DATASET))
    args = parser.parse_args(argv)

    data = Path(args.dataset)
    if not data.exists():
        raise SystemExit(
            f"{data} is not expanded. Run: python -m experiments.dataset_unpack"
        )

    tok = tokenizer(Path(args.tokenizer) if args.tokenizer else None)
    rows = [json.loads(line) for line in data.read_text(encoding="utf-8").splitlines() if line]
    train = sorted((r for r in rows if r["split"] == "train"), key=lambda r: r["subset_rank"])
    test = [r for r in rows if r["split"] == "test"]

    reports = [analyse("train (all)", train, tok, args.max_seq)]
    reports += [
        analyse(f"train, subset_rank < {n}", train[:n], tok, args.max_seq)
        for n in CURVE_POINTS
    ]
    reports.append(analyse("test", test, tok, args.max_seq))

    print(f"max_seq_length = {args.max_seq}  (fixed by amendment A11)\n")
    print(f"  {'split':28}{'n':>7}{'median':>8}{'p95':>7}{'p99':>7}{'max':>7}{'over':>7}")
    for r in reports:
        print(
            f"  {r['name']:28}{r['n']:7}{r['median']:8}{r['p95']:7}"
            f"{r['p99']:7}{r['max']:7}{r['over']:7}"
        )

    worst = max(reports, key=lambda r: r["over"])
    total_masked = sum(r["fully_masked"] for r in reports)
    print()
    if worst["over"] == 0:
        headroom = min(r["headroom"] for r in reports)
        print(f"OK: nothing is truncated. Smallest headroom: {headroom} tokens.")
        if headroom <= 32:
            print(
                f"WARNING: only {headroom} tokens of margin. Any growth in the system "
                "prompt or the local view will start truncating, and the first symptom "
                "is a quietly lower loss rather than an error."
            )
        return 0

    print(f"PROBLEM: {worst['over']} example(s) exceed max_seq_length.")
    if total_masked:
        print(
            f"  {total_masked} of them lose the response template entirely and would be "
            "FULLY MASKED -- they contribute nothing to the loss, silently."
        )
    print(
        "  A11 fixes max_seq_length at 1024, so the fix is NOT to raise it after seeing "
        "data. Report this before training and decide deliberately."
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
