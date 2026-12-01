"""Expand the committed dataset archive, and verify it against the frozen hash.

    python -m experiments.dataset_unpack            # expand and verify
    python -m experiments.dataset_unpack --check    # verify only, expand nothing

``results/dataset/dataset_v1.jsonl`` is 58.6 MB of which most is the system prompt
repeated once per row; gzip takes it to 1.6 MB. The archive is what the repository
carries, and the expanded file is a build product.

**Why the hash check is not decoration.** The dataset's identity is the SHA-256 of the
*uncompressed* bytes -- that is the number in ``DATASHEET.md``, the number the
preregistration's freeze refers to, and the number that makes "trained on dataset v1" a
checkable claim rather than a promise. gzip output is not byte-stable across zlib versions,
so the archive's own hash can change while the content does not; the uncompressed hash
cannot. Every expansion is therefore checked against it, and a mismatch is an error rather
than a warning, because a fine-tune or an evaluation on silently different data would be
worse than no result at all.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DATASET_DIR = REPO / "results" / "dataset"
ARCHIVE = DATASET_DIR / "dataset_v1.jsonl.gz"
EXPANDED = DATASET_DIR / "dataset_v1.jsonl"
STATS = DATASET_DIR / "dataset_v1_stats.json"


def frozen_sha256() -> str:
    """The canonical hash, read from the generator's own stats sidecar."""
    return json.loads(STATS.read_text(encoding="utf-8"))["sha256"]


def main(argv: list[str]) -> int:
    check_only = "--check" in argv

    if not ARCHIVE.exists():
        print(f"ERROR: {ARCHIVE} is missing. Regenerate with experiments.build_dataset.")
        return 1

    expected = frozen_sha256()

    if EXPANDED.exists():
        actual = hashlib.sha256(EXPANDED.read_bytes()).hexdigest()
        if actual == expected:
            print(f"OK   {EXPANDED.name} already present and matches {expected[:16]}...")
            return 0
        print(f"WARN {EXPANDED.name} present but does NOT match the frozen hash")
        print(f"       expected {expected}")
        print(f"       found    {actual}")
        if check_only:
            return 1
        print("     re-expanding from the archive")

    if check_only:
        print(f"MISSING {EXPANDED.name} (not expanded yet); archive is present")
        return 1

    raw = gzip.decompress(ARCHIVE.read_bytes())
    actual = hashlib.sha256(raw).hexdigest()
    if actual != expected:
        print("ERROR: the archive does not expand to the frozen dataset.")
        print(f"       expected {expected}")
        print(f"       found    {actual}")
        print("       Nothing was written. This dataset must not be trained on.")
        return 1

    EXPANDED.write_bytes(raw)
    print(f"wrote {EXPANDED}  ({len(raw) / 1024**2:.1f} MB)")
    print(f"sha256 {actual}  -- matches the frozen hash in DATASHEET.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
