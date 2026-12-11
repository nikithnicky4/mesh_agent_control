"""The LoRA loss extraction, and the mistake it exists to prevent repeating.

I searched the committed notebook for the loss curve, found nothing, and wrote in FLAGS
that the numbers were not in the file and that their provenance was a reading of the
Kaggle UI. That was wrong. The HuggingFace Trainer renders its log history through
IPython `display()`, so each table is stored under `outputs[].data["text/html"]` -- not in
the cell's stream text, and not under `text/plain`, which is where I looked. The whole
curve was in the file the entire time.

The first test below is the one that matters: it asserts the numbers are reachable from
HTML output and from nothing else, so a future search of the wrong field cannot quietly
conclude the data is missing.
"""

from __future__ import annotations

import csv
import json

import pytest

from experiments import lora_loss

NOTEBOOK = lora_loss.NOTEBOOK


def html_table(points: list[tuple[int, float]]) -> str:
    rows = "".join(f"<tr><td>{step}</td><td>{loss}</td></tr>" for step, loss in points)
    return f"<table><thead><tr><th>Step</th><th>Training Loss</th></tr></thead><tbody>{rows}</tbody></table>"


def notebook_with(tables: list[list[tuple[int, float]]], field: str = "text/html") -> dict:
    return {
        "cells": [
            {
                "cell_type": "code",
                "source": [],
                "outputs": [
                    {"output_type": "display_data", "data": {field: html_table(points)}}
                    for points in tables
                ],
            }
        ]
    }


def test_the_loss_lives_in_html_output_and_is_found_there(tmp_path):
    """The regression: stream text and text/plain are NOT where the Trainer puts it."""
    path = tmp_path / "nb.ipynb"
    path.write_text(json.dumps(notebook_with([[(20, 0.5), (40, 0.25)]])), encoding="utf-8")
    assert lora_loss.tables(path) == [[(20, 0.5), (40, 0.25)]]

    # Exactly the field I searched, and it must find nothing there -- which is why the
    # earlier conclusion "the numbers are not in the file" was reached.
    plain = tmp_path / "plain.ipynb"
    plain.write_text(
        json.dumps(notebook_with([[(20, 0.5)]], field="text/plain")), encoding="utf-8"
    )
    assert lora_loss.tables(plain) == []


def test_a_table_of_unknown_length_is_refused_rather_than_guessed(tmp_path, capsys):
    """Which adapter a table belongs to is decided by row count, so an unknown count
    must fail loudly -- assigning it by position would silently mislabel a whole run."""
    path = tmp_path / "nb.ipynb"
    path.write_text(json.dumps(notebook_with([[(20, 0.5), (40, 0.4), (60, 0.3)]])), encoding="utf-8")
    code = lora_loss.main(["--notebook", str(path), "--out", str(tmp_path / "o.csv")])
    assert code == 1
    assert "matches no adapter" in capsys.readouterr().out


def test_a_last_step_beyond_the_run_length_is_refused(tmp_path, capsys):
    path = tmp_path / "nb.ipynb"
    path.write_text(json.dumps(notebook_with([[(999, 0.5)]])), encoding="utf-8")
    code = lora_loss.main(["--notebook", str(path), "--out", str(tmp_path / "o.csv")])
    assert code == 1
    assert "exceeds" in capsys.readouterr().out


def test_a_missing_notebook_is_reported_not_raised(tmp_path, capsys):
    code = lora_loss.main(["--notebook", str(tmp_path / "absent.ipynb"), "--out", str(tmp_path / "o.csv")])
    assert code == 1
    assert "not found" in capsys.readouterr().out


def test_the_step_counts_follow_from_the_notebooks_hyperparameters():
    """effective batch 16 (2 x 8), 3 epochs -- the counts are derived, not copied."""
    assert lora_loss.TOTAL_STEPS["adapter_200"] == (200 // 16) * 3 == 36
    assert lora_loss.TOTAL_STEPS["adapter_1000"] == (1000 // 16) * 3 == 186
    assert lora_loss.TOTAL_STEPS["adapter_all"] == (11748 // 16) * 3 == 2202
    # logging_steps=20, so the number of logged points follows from the step count.
    for adapter, points in ((a, n) for n, a in lora_loss.BY_ROW_COUNT.items()):
        assert lora_loss.TOTAL_STEPS[adapter] // 20 == points


@pytest.mark.skipif(not NOTEBOOK.is_file(), reason="the committed notebook is absent")
def test_the_committed_notebook_yields_all_three_curves():
    found = lora_loss.tables(NOTEBOOK)
    assert len(found) == 3
    assert sorted(len(rows) for rows in found) == [1, 9, 110]


@pytest.mark.skipif(not NOTEBOOK.is_file(), reason="the committed notebook is absent")
def test_the_recorded_anchors_are_the_ones_in_the_notebook():
    """The figures quoted in FLAGS and on the cheat sheet, checked against the file.

    If the notebook is ever replaced, this fails rather than letting the write-up drift
    away from its evidence.
    """
    out = lora_loss.OUT
    if not out.is_file():
        pytest.skip("run `python -m experiments.lora_loss` first")
    rows = list(csv.DictReader(out.open(encoding="utf-8")))
    curve = {
        (r["adapter"], int(r["step"])): float(r["training_loss"]) for r in rows
    }
    assert curve[("adapter_200", 20)] == 0.2571
    assert curve[("adapter_1000", 20)] == 0.3037
    assert curve[("adapter_1000", 180)] == 0.0433
    assert curve[("adapter_all", 20)] == 0.6084
    assert curve[("adapter_all", 100)] == 0.0541
    assert curve[("adapter_all", 500)] == 0.0146
    assert curve[("adapter_all", 900)] == 0.01
    assert curve[("adapter_all", 2200)] == 0.0067


@pytest.mark.skipif(not NOTEBOOK.is_file(), reason="the committed notebook is absent")
def test_the_curve_falls_from_the_first_logged_step():
    """The claim the whole [DECIDED] entry rests on: training was effective.

    Also pins the shape, because it is not monotone and the write-up should not pretend
    it is: the fall is almost entirely in the first 40 steps, then a noisy plateau.
    """
    out = lora_loss.OUT
    if not out.is_file():
        pytest.skip("run `python -m experiments.lora_loss` first")
    rows = [r for r in csv.DictReader(out.open(encoding="utf-8")) if r["adapter"] == "adapter_all"]
    series = [float(r["training_loss"]) for r in sorted(rows, key=lambda r: int(r["step"]))]
    assert series[0] > series[1] * 8          # 0.6084 -> 0.0733
    assert series[-1] < series[0] / 50        # ends about two orders of magnitude down
    assert not all(b <= a for a, b in zip(series, series[1:]))  # noisy, not monotone

# The frozen submitted package, not the working copy: the working copy lives outside
# the repository and this assertion guards the sheet that is part of the record.
CHEATSHEET = (
    lora_loss.ROOT / "docs" / "upload-final" / "results-discussion-cheatsheet.md"
)


def test_the_two_training_losses_are_not_presented_as_a_data_size_result():
    """A comparison of training losses at different step counts is not evidence.

    adapter_all ran 2202 optimiser steps against adapter_1000's 186 -- about 12x as many
    -- over more data, so its lower training loss follows by construction and says
    nothing about generalisation. The cheat sheet is read aloud in a seminar, so the
    caution has to be ON it, not only in FLAGS. The data-size curve is answered by the
    held-out offline subset and the H7 runs.
    """
    sheet = CHEATSHEET.read_text(encoding="utf-8")
    assert "0.043" in sheet and "2202 steps vs 186" in sheet
    assert "training fit" in sheet
    assert "held-out" in sheet
    # The framing that was wrong, and must not come back.
    assert "data-size signal" not in sheet
    assert "examples bought" not in sheet


def test_the_step_counts_make_the_losses_incomparable_as_stated():
    """The 12x claim is arithmetic, not a slogan -- pin it to the recorded step counts."""
    ratio = lora_loss.TOTAL_STEPS["adapter_all"] / lora_loss.TOTAL_STEPS["adapter_1000"]
    assert 11.5 < ratio < 12.0, ratio

