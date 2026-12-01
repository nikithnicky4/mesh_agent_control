"""The H7 pre-flight, and the import guard it depends on.

`experiments/verify_models.py` is the A12 gate's fixed-prompt half. It had no
`if __name__ == "__main__"` guard, so importing it to reuse the frozen prompt executed
its CLI against the importing program's sys.argv -- the first attempt died inside
`compare()` trying to open "C:/Users/Nicky/Desktop" as JSON. The guard is behaviour
preserving when the file is run, and these tests pin both halves of that claim.
"""

from __future__ import annotations

import runpy
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def test_importing_verify_models_does_not_run_its_cli(monkeypatch):
    """The regression this guard exists for: an import must not dispatch on sys.argv.

    Without the guard this raises -- IndexError with no arguments, or whatever
    `compare()` does with the two it finds -- instead of binding the module.
    """
    monkeypatch.setattr(sys, "argv", ["pytest", "capture", "/definitely/not/a/path.json"])

    import importlib

    import experiments.verify_models as verify

    importlib.reload(verify)

    assert verify.SYSTEM and verify.USER
    assert callable(verify.call)
    assert not Path("/definitely/not/a/path.json").exists()


def test_verify_models_still_dispatches_when_run_as_a_script():
    """The other half: the guard must not have broken the way the GPU guide invokes it.

    `python -I experiments/verify_models.py compare a b` must still reach `compare()`.
    Proven by the error it fails with -- FileNotFoundError on the first path means
    dispatch happened; a clean exit would mean the CLI never ran at all.
    """
    done = subprocess.run(
        [sys.executable, "-I", str(REPO / "experiments" / "verify_models.py"),
         "compare", "no_such_a.json", "no_such_b.json"],
        capture_output=True,
        text=True,
        cwd=REPO,
    )
    assert done.returncode != 0
    assert "no_such_a.json" in done.stderr
    assert "FileNotFoundError" in done.stderr


def test_the_smoke_check_imports_the_frozen_prompt_rather_than_copying_it():
    """A second copy of the prompt could drift from the one A12 froze. There is one copy."""
    from experiments import tuning_smoke, verify_models

    assert tuning_smoke.SYSTEM is verify_models.SYSTEM
    assert tuning_smoke.USER is verify_models.USER

    source = (REPO / "experiments" / "tuning_smoke.py").read_text(encoding="utf-8")
    assert "You answer with one short sentence" not in source


def test_every_h7_arm_names_a_gguf_except_the_untuned_reference():
    """The untuned 0.5B is served from H6's Modelfile, not from a downloaded file.

    If it ever grew a filename, the smoke check would report a digest for a file that
    does not exist and print ABSENT for the one arm that is legitimately already there.
    """
    from experiments.tuning_smoke import ARMS

    by_model = {model: filename for model, filename, _ in ARMS}
    assert by_model["mesh-qwen05b:v1"] is None
    assert all(name for model, name in by_model.items() if model != "mesh-qwen05b:v1")
    assert by_model["mesh-qwen05b-tuned:v1"] == "mesh-qwen05b-all-q4km.gguf"
    assert by_model["mesh-qwen05b-base:v1"] == "mesh-qwen05b-base-q4km.gguf"


def test_a_model_that_is_not_built_is_reported_not_raised(monkeypatch, tmp_path, capsys):
    """H7 must survive an arm whose optional .gguf never arrived."""
    from experiments import tuning_smoke

    def refuse(model):
        raise OSError("connection refused")

    monkeypatch.setattr(tuning_smoke, "call", refuse)
    out = tmp_path / "smoke.json"
    code = tuning_smoke.main(["--gguf-dir", str(tmp_path), "--out", str(out)])

    assert code == 0
    printed = capsys.readouterr().out
    assert "NOT AVAILABLE" in printed
    assert "Cannot compare" in printed
    assert out.is_file()


def test_identical_answers_from_base_and_tuned_are_flagged(monkeypatch, tmp_path, capsys):
    """The failure mode the loss curve would have caught: a tune that says nothing new."""
    from experiments import tuning_smoke

    monkeypatch.setattr(
        tuning_smoke,
        "call",
        lambda model: {"answer": "blackhole", "completion_tokens": 3},
    )
    code = tuning_smoke.main(
        ["--gguf-dir", str(tmp_path), "--out", str(tmp_path / "smoke.json")]
    )

    assert code == 0
    printed = capsys.readouterr().out
    assert "FLAG" in printed
    assert "BYTE-IDENTICAL" in printed


def test_differing_answers_are_not_flagged(monkeypatch, tmp_path, capsys):
    from experiments import tuning_smoke

    answers = {
        "mesh-qwen05b-base:v1": "congestion",
        "mesh-qwen05b-tuned:v1": "blackhole",
    }
    monkeypatch.setattr(
        tuning_smoke,
        "call",
        lambda model: {"answer": answers.get(model, "other"), "completion_tokens": 3},
    )
    code = tuning_smoke.main(
        ["--gguf-dir", str(tmp_path), "--out", str(tmp_path / "smoke.json")]
    )

    assert code == 0
    printed = capsys.readouterr().out
    assert "FLAG" not in printed
    assert "reached the output" in printed


def test_two_identical_gguf_files_are_called_a_collision(monkeypatch, tmp_path, capsys):
    """Quantisation is deterministic, so two identical files mean an empty adapter."""
    from experiments import tuning_smoke

    for name in ("mesh-qwen05b-base-q4km.gguf", "mesh-qwen05b-all-q4km.gguf"):
        (tmp_path / name).write_bytes(b"identical bytes")

    monkeypatch.setattr(tuning_smoke, "call", lambda model: {"answer": "x", "completion_tokens": 1})
    tuning_smoke.main(["--gguf-dir", str(tmp_path), "--out", str(tmp_path / "s.json")])

    printed = capsys.readouterr().out
    assert "COLLISION" in printed
    assert "1 distinct digests over 2 files" in printed
