"""Guard the H7 chain script against the defect that made it unrunnable.

`scripts/build_and_run_h7.ps1` ran fine by hand in PowerShell 7 and passed a -WhatIf dry
run, and still died silently twice when the Scheduled Task actually launched it on
2026-12-02 at 01:00 and 01:04 -- after "building mesh-qwen05b-tuned:v1", with no error
logged and no model created.

The cause: `powershell.exe` is Windows PowerShell 5.1, and 5.1 turns a native command's
stderr into error records. With `$ErrorActionPreference = 'Stop'`, the FIRST such line is
a TERMINATING error. `ollama create` writes its progress to stderr. So
`& ollama create ... 2>&1 | ...` killed the script before Write-Log could say anything.

It is invisible to the two checks anyone would naturally run:

  * PowerShell 7 does not convert native stderr, so a pwsh session reports success;
  * -WhatIf never executes `ollama create` at all.

These are text assertions rather than behavioural ones, because the behaviour needs
Windows PowerShell 5.1, Ollama and four 379 MB model files. They pin the invariant that
every external call goes through `Invoke-Native`, which is what makes the script survive.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "scripts" / "build_and_run_h7.ps1"
WATCHDOG = REPO / "scripts" / "mesh_watchdog.ps1"


def script_lines() -> list[tuple[int, str]]:
    """Numbered lines with comment-only and here-string doc lines dropped."""
    out: list[tuple[int, str]] = []
    in_block_comment = False
    for number, raw in enumerate(SCRIPT.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if line.startswith("<#"):
            in_block_comment = True
        if in_block_comment:
            if "#>" in line:
                in_block_comment = False
            continue
        if line.startswith("#") or not line:
            continue
        out.append((number, raw))
    return out


def test_the_script_still_sets_erroractionpreference_stop():
    """If this ever changes, the reasoning in the other tests no longer applies."""
    assert "$ErrorActionPreference = 'Stop'" in SCRIPT.read_text(encoding="utf-8")


def test_invoke_native_demotes_stderr_for_the_duration_of_the_call():
    text = SCRIPT.read_text(encoding="utf-8")
    assert "function Invoke-Native" in text
    body = text.split("function Invoke-Native", 1)[1]
    assert "$ErrorActionPreference = 'Continue'" in body
    # Restored in a finally, or one native call would silently disarm every later cmdlet.
    assert "finally" in body
    assert "$ErrorActionPreference = $previous" in body


def test_a_non_zero_exit_is_logged_and_not_thrown():
    """One failed arm must not take the other three with it.

    Checked over CODE lines only -- the function's own doc comment contains the word
    "thrown", which is how the first version of this test failed.
    """
    assert "NON-ZERO EXIT" in SCRIPT.read_text(encoding="utf-8")
    code = [line for _, line in script_lines()]
    assert not [line.strip() for line in code if re.search(r"\bthrow\b", line)]


def stderr_offenders(lines: list[tuple[int, str]], exe: str) -> list[tuple[int, str]]:
    """Lines that invoke ``exe`` externally AND merge its stderr into the pipeline.

    Factored out of the test so the detector itself can be checked against known-bad
    input, rather than only against a script that currently passes. Mutating the real
    script to prove a linter works is not worth the risk of leaving it mutated.
    """
    pattern = re.compile(r"&\s*" + exe + r"\b")
    return [
        (number, line.strip())
        for number, line in lines
        if pattern.search(line) and "2>&1" in line and "ollama list" not in line
    ]


@pytest.mark.parametrize("exe", ["ollama", r"\$py"])
def test_no_external_call_merges_stderr_outside_the_wrapper(exe):
    """The regression itself: `& ollama ... 2>&1` or `& $py ... 2>&1` in the script body.

    One exception is allowed and asserted for separately: the `ollama list` probe, which
    is wrapped in its own Continue/finally pair because it needs the output as a string
    rather than as logged lines.
    """
    offenders = stderr_offenders(script_lines(), exe)
    assert not offenders, (
        "external call merges stderr outside Invoke-Native; under PowerShell 5.1 with "
        f"ErrorActionPreference=Stop this terminates the script: {offenders}"
    )


def test_the_detector_catches_the_exact_line_that_broke_the_chain():
    """Fed the real offending line, the check above must fail rather than pass."""
    broken = [
        (1, "        & ollama create $arm.Model -f $modelfile 2>&1 | Select-Object -Last 1"),
        (2, "            & $py -m experiments.offline_eval --model $model 2>&1 |"),
        (3, "        Invoke-Native -Exe 'ollama' -Arguments @('create', $arm.Model) | Out-Null"),
    ]
    assert stderr_offenders(broken, "ollama") == [(1, broken[0][1].strip())]
    assert stderr_offenders(broken, r"\$py") == [(2, broken[1][1].strip())]
    # The wrapped form is what the script uses now, and must not be reported.
    assert stderr_offenders([broken[2]], "ollama") == []


def test_the_ollama_list_probe_guards_itself():
    """It is the one call that does not go through the wrapper, so it carries its own."""
    for number, line in script_lines():
        if "ollama list" in line:
            text = SCRIPT.read_text(encoding="utf-8")
            window = "\n".join(text.splitlines()[number - 3 : number + 1])
            assert "$ErrorActionPreference = 'Continue'" in window
            assert "finally" in window
            return
    pytest.fail("the `ollama list` probe has gone; update or drop this test")


def test_every_arm_still_writes_to_its_own_output_directory():
    """A run_id does not name the model, so a shared directory silently skips an arm."""
    text = SCRIPT.read_text(encoding="utf-8")
    assert "results\\raw\\$($arm.Batch)" in text
    assert "'--out', $outDir" in text


def test_the_watchdog_searches_for_the_gguf_files_rather_than_assuming_the_desktop():
    """C: hit zero bytes free with the four files on the Desktop; they live on D: now."""
    text = WATCHDOG.read_text(encoding="utf-8")
    assert "$ggufCandidates" in text
    assert "D:\\mesh-gguf" in text
    assert "function Resolve-GgufDir" in text
    # The Desktop must stay a candidate: a fresh export lands there.
    assert "'Desktop'" in text


def test_the_watchdog_cannot_start_h7_while_anything_else_holds_ollama():
    text = WATCHDOG.read_text(encoding="utf-8")
    assert "function Test-OfflineBusy" in text
    assert "experiments\\.offline_eval" in text
    assert "function Test-H7Busy" in text
    # Parenthesised, or `-or` is passed to the function as an argument instead of tested.
    assert "(Test-RunnerBusy) -or (Test-OfflineBusy) -or (Test-H7Busy)" in text


def test_h7_gets_the_same_pre_arm_commit_every_other_arm_gets():
    """Without it H7's 60 rows record env_git_dirty=True for the previous arm's files."""
    text = WATCHDOG.read_text(encoding="utf-8")
    assert "function Invoke-PreArmCommit" in text
    assert "Invoke-PreArmCommit 'h7'" in text

def test_the_chain_commits_before_every_arm_not_just_once():
    """Four arms run in ONE invocation, so arm 1's untracked output dirties arm 2.

    git_state() is read once per experiments.run process. Without a commit inside the
    arm loop, 45 of the 60 H7 rows record env_git_dirty=True however cleanly arm 1
    began -- which is what happened at 01:12 on 2026-12-02.
    """
    text = SCRIPT.read_text(encoding="utf-8")
    assert "function Invoke-PreArmCommit" in text
    # There are three `foreach ($arm in $present)` loops -- build, run, offline eval.
    # Splitting on the loop header gives one block per loop, each ending where the next
    # begins; the one that matters is whichever block contains the runner.
    blocks = text.split("foreach ($arm in $present) {")[1:]
    body = next((block for block in blocks if "experiments.run" in block), "")
    assert body, "no arm loop contains experiments.run"
    assert "Invoke-PreArmCommit $arm.Batch" in body, "the commit is not inside the arm loop"
    # And it must precede the runner, not follow it.
    before, _, after = body.partition("Invoke-PreArmCommit $arm.Batch")
    assert "experiments.run" in after
    assert "experiments.run" not in before


def test_the_pre_arm_commit_is_scoped_and_non_fatal():
    """It must not sweep up work in progress, nor cost an arm when the network is down."""
    text = SCRIPT.read_text(encoding="utf-8")
    body = text.split("function Invoke-PreArmCommit", 1)[1].split("function Invoke-Native", 1)[0]
    assert "-- results logs/runs" in body
    assert "WARNING: pre-arm commit failed" in body

def test_the_chain_refuses_to_run_an_arm_on_an_unclean_tree():
    """Two arms were lost to env_git_dirty=True on 2026-12-02 before this gate existed.

    The pre-arm commit is scoped to results and logs/runs so it cannot sweep up work in
    progress -- which also means it cannot clean a modified script. Anything left is
    code, and code in flight during a confirmatory run makes all 15 rows unattributable.
    """
    text = SCRIPT.read_text(encoding="utf-8")
    assert "function Get-WorkingTreeState" in text
    blocks = text.split("foreach ($arm in $present) {")[1:]
    body = next((block for block in blocks if "experiments.run" in block), "")
    assert body
    assert "Get-WorkingTreeState" in body
    assert "REFUSING to run" in body
    # The gate must sit between the commit and the runner, or it gates nothing.
    before, _, after = body.partition("$unclean = Get-WorkingTreeState")
    assert "Invoke-PreArmCommit" in before
    assert "experiments.run" in after
    # And it must release the lock, or the next firing refuses as "already running".
    assert "Remove-Item $chainLock" in after.split("exit 1")[0]


def test_git_status_is_read_with_stderr_guarded_in_both_scripts():
    """`git status` writes the CRLF notice to stderr; under 5.1 + Stop that terminates.

    It silently skipped the watchdog's pre-arm commit at 01:24 on 2026-12-02. A
    protection that quietly does nothing is worse than none, because it is trusted.
    """
    for path in (SCRIPT, WATCHDOG):
        text = path.read_text(encoding="utf-8")
        for index, line in enumerate(text.splitlines()):
            if "git status --porcelain" in line and not line.strip().startswith("#"):
                window = chr(10).join(text.splitlines()[max(0, index - 10) : index + 1])
                assert "$ErrorActionPreference = 'Continue'" in window, (
                    f"{path.name}: `git status` is read without demoting stderr first"
                )


def test_the_batch_log_is_written_as_utf8_and_streamed():
    """`*> file` under 5.1 writes UTF-16LE; the first attempt's log read "1 5   r u n s"."""
    text = SCRIPT.read_text(encoding="utf-8")
    assert "-Encoding utf8" in text
    # Streamed, not collected: a variable would write nothing until the arm finished.
    assert "*>&1 | Out-File" in text

