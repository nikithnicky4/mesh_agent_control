"""The sequence-length guard, and specifically its silent failure mode.

Truncation past the response template does not raise: the completion-only collator simply
finds no marker and masks the whole example, which then contributes nothing to the loss.
The model trains on fewer examples than the paper claims and the loss curve looks slightly
*better*. These tests pin the detection of that case, because nothing else would catch it.
"""

from __future__ import annotations

import json

from experiments.check_seq_length import MARKER, analyse, chat_text


class StubTokenizer:
    """One token per character, with the marker as a single token.

    Enough to exercise the arithmetic without a 7 MB vocabulary, and it keeps the test
    independent of any download.
    """

    class _Encoding:
        def __init__(self, ids):
            self.ids = ids

    def encode(self, text: str, add_special_tokens: bool = True):  # noqa: ARG002
        ids = []
        i = 0
        while i < len(text):
            if text.startswith(MARKER, i):
                ids.append(-1)  # the marker, one token
                i += len(MARKER)
            else:
                ids.append(ord(text[i]) % 1000)
                i += 1
        return self._Encoding(ids)


def row(system: str, user: str, answer: dict | None = None) -> dict:
    return {
        "system": system,
        "user": user,
        "answer": answer or {"cause": "healthy", "action": {"kind": "no_action"}},
    }


def test_the_rendering_matches_qwens_own_template_shape() -> None:
    """Verified against the chat_template in the model's own tokenizer_config.json."""
    text = chat_text(row("SYS", "USR", {"cause": "healthy"}))
    assert text == (
        "<|im_start|>system\nSYS<|im_end|>\n"
        "<|im_start|>user\nUSR<|im_end|>\n"
        '<|im_start|>assistant\n{"cause":"healthy"}<|im_end|>\n'
    )
    assert text.count(MARKER) == 1, "exactly one response template per example"


def test_a_short_example_is_not_counted_as_over() -> None:
    report = analyse("t", [row("s", "u")], StubTokenizer(), max_seq=10_000)
    assert report["over"] == 0
    assert report["fully_masked"] == 0
    assert report["headroom"] > 0


def test_an_example_truncated_before_the_marker_is_FULLY_MASKED() -> None:
    """The silent failure: the collator finds no marker and masks the entire example."""
    report = analyse("t", [row("S" * 500, "U" * 500)], StubTokenizer(), max_seq=50)
    assert report["over"] == 1
    assert report["fully_masked"] == 1, "no marker survives truncation at 50 tokens"
    assert report["answer_truncated"] == 0


def test_an_example_truncated_after_the_marker_only_loses_its_answer() -> None:
    """Still trains, on a partial answer -- a different and much milder problem."""
    example = row("S" * 20, "U" * 20, {"cause": "healthy", "action": {"kind": "no_action"}})
    text = chat_text(example)
    before = len(StubTokenizer().encode(text[: text.index(MARKER)]).ids)
    # Cut exactly where the marker ends (it is one token in the stub): the marker
    # survives, everything after it -- the answer -- does not.
    report = analyse("t", [example], StubTokenizer(), max_seq=before + 1)
    assert report["over"] == 1
    assert report["fully_masked"] == 0
    assert report["answer_truncated"] == 1


def test_headroom_is_reported_against_the_longest_example() -> None:
    rows = [row("s", "u"), row("s", "uuuuu")]
    report = analyse("t", rows, StubTokenizer(), max_seq=200)
    longest = max(len(StubTokenizer().encode(chat_text(r)).ids) for r in rows)
    assert report["max"] == longest
    assert report["headroom"] == 200 - longest


def test_percentiles_come_from_the_whole_set_not_the_last_row() -> None:
    rows = [row("s", "u" * n) for n in range(1, 101)]
    report = analyse("t", rows, StubTokenizer(), max_seq=10_000)
    assert report["n"] == 100
    assert report["median"] < report["p95"] < report["max"]


def test_the_real_dataset_rows_render_with_exactly_one_marker() -> None:
    """Guards the rendering against a dataset whose answer text contains the marker."""
    from experiments.check_seq_length import DATASET

    if not DATASET.exists():
        return  # the expanded dataset is a build product; skip when absent
    with DATASET.open(encoding="utf-8") as handle:
        for index, line in enumerate(handle):
            if index >= 200:
                break
            if line.strip():
                assert chat_text(json.loads(line)).count(MARKER) == 1
