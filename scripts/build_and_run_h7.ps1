<#
    Build the downloaded .gguf files into Ollama and run everything H7 needs.

        powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build_and_run_h7.ps1
        ... -GgufDir "$env:USERPROFILE\Desktop"    # where the downloaded files are
        ... -WhatIf                                 # print the plan and touch nothing

    Run it once the four .gguf files are on the machine. It is safe to run again: every
    step skips work that is already done.

    WHAT IT DOES, in order
      1. Finds the .gguf files and refuses to continue if any required one is missing.
      2. Builds each into Ollama with the project's serving settings AND the SAME chat
         template the untuned 0.5B uses.
      3. Records their weight digests next to the laptop's existing ones.
      4. Runs the H7 simulation arms, each into its OWN output directory.
      5. Scores the schema-valid rate for each arm from its own prompt logs.
      6. Runs the offline evaluation on the frozen 300-row subset for each new model.

    THE THREE THINGS IT IS CAREFUL ABOUT

    1. The chat template. A GGUF built by llama.cpp carries its own template metadata, and
       if Ollama picked a different one for the tuned model than for the untuned one, H7
       would be comparing templates rather than tuning. The template is therefore taken
       from `mesh-qwen05b:v1` -- the exact arm H7 compares against -- and written into
       every Modelfile here. Same for num_ctx 8192, temperature 0, seed 42 (A11.1).

    2. Separate output directories per arm. A run's filename is
       {topology}_{scenario}_{controller}_seed{NN} and does NOT contain the model, so the
       tuned 0.5B, the pipeline-base 0.5B and H6's untuned 0.5B all want the same
       filenames. Sharing a directory means the second arm is SKIPPED as "already
       present" -- proven with a dry run -- or, with --force, overwrites the first.

    3. It never runs while H5 or H6 is still going. Those are the confirmatory work and
       they get the machine to themselves.
#>

[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [string]$GgufDir = "$env:USERPROFILE\Desktop",
    [switch]$SkipOffline
)

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$py = Join-Path $repo '.venv\Scripts\python.exe'
$log = Join-Path $repo 'logs\h7_chain.log'
$template = Get-Content (Join-Path $repo 'modelfiles\qwen25-chat-template.txt') -Raw

function Write-Log([string]$message) {
    $line = "[{0}] {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $message
    Add-Content -Path $log -Value $line
    Write-Host $line
}

function Invoke-PreArmCommit([string]$label) {
    <#
        Commit the previous arm's output before the next arm starts.

        WHY EVERY ARM NEEDS THIS, not just the first. `git_state()` is read ONCE per
        `experiments.run` process, so an arm that starts on a dirty tree stamps
        env_git_dirty=True on all 15 of its rows and cannot name the code that produced
        them. This script runs four arms in one invocation, and arm 1's own untracked
        CSVs are what make the tree dirty for arm 2. Without a commit between arms, 45 of
        the 60 H7 rows were going to be unattributable no matter how cleanly arm 1 began
        -- which is what happened at 01:12 on 02.12, and why three runs sit in
        results/raw/quarantine/h7-dirty-provenance-0112/.

        Scoped to explicit result paths so it cannot sweep up work in progress, and
        failure is logged rather than fatal: a push that cannot reach the network must
        not cost us an arm.
    #>
    Push-Location $repo
    try {
        $previous = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        try {
            $dirty = & git status --porcelain -- results logs/runs 2>&1
            if ($dirty) {
                & git add -- results logs/runs 2>&1 | Out-Null
                & git commit -q -m "Experiment data: $label about to start

Committed by scripts/build_and_run_h7.ps1 before launching the next arm.
git_state() is read once per experiments.run process, so an arm started on an
untracked tree marks all 15 of its rows env_git_dirty=True.

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>" -- results logs/runs 2>&1 | Out-Null
                & git push -q origin main 2>&1 | Out-Null
                Write-Log "committed and pushed data before starting $label"
            }
        } finally {
            $ErrorActionPreference = $previous
        }
    } catch {
        Write-Log "WARNING: pre-arm commit failed: $($_.Exception.Message)"
    } finally {
        Pop-Location
    }
}

function Get-WorkingTreeState {
    <#
        Everything git still considers uncommitted, as a list of porcelain lines.

        Guarded against its own stderr for the reason Invoke-Native exists: `git status`
        emits "LF will be replaced by CRLF" to stderr, and under 5.1 with
        ErrorActionPreference = 'Stop' that is a terminating error. It is exactly what
        broke the watchdog's pre-arm commit at 01:24 on 02.12 -- the commit was skipped
        and logged as "pre-arm commit failed" over a line-ending notice.
    #>
    Push-Location $repo
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        return @(& git status --porcelain 2>$null | Where-Object { $_ })
    } finally {
        $ErrorActionPreference = $previous
        Pop-Location
    }
}

function Invoke-Native {
    <#
        Run an external command, log the tail of its output, and judge it ONLY by its
        exit code.

        THIS IS NOT A TIDINESS WRAPPER. It is the difference between this script running
        and this script dying silently. Under Windows PowerShell 5.1 -- which is what
        `powershell.exe` is, and what the Scheduled Task launches -- a native command's
        stderr becomes error records, and with $ErrorActionPreference = 'Stop' the FIRST
        such line is a TERMINATING error. `ollama create` writes its progress to stderr.
        So `& ollama create ... 2>&1 | ...` killed the script mid-build, before Write-Log
        could record anything: the 01:00 and 01:04 attempts on 02.12 both vanished after
        "building mesh-qwen05b-tuned:v1" with no error and no model created.

        It is not reproducible in PowerShell 7, which does not convert native stderr, so
        a check run in a pwsh session says the script is fine. It is also invisible to
        -WhatIf, because -WhatIf never runs `ollama create` at all. That combination is
        why this went unnoticed until the chain actually ran unattended.

        Every external call in this script goes through here. A non-zero exit is logged
        and returned, never thrown: one failed arm must not take the other three with it.
    #>
    param(
        [Parameter(Mandatory = $true)][string]$Exe,
        [Parameter(Mandatory = $true)][string[]]$Arguments,
        [int]$Tail = 2,
        [string]$OutFile
    )
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        if ($OutFile) {
            # `*> file` under 5.1 writes UTF-16LE, which makes the batch log unreadable
            # with grep and in any plain-text viewer -- the first attempt's log came out
            # as "1 5   r u n s". Piping through Out-File fixes the encoding AND keeps the
            # log streaming: collecting into a variable first would hold 40 minutes of
            # progress in memory and write nothing until the arm finished, so there would
            # be no way to watch an arm advance.
            & $Exe @Arguments *>&1 | Out-File -FilePath $OutFile -Encoding utf8
            $code = $LASTEXITCODE
            $output = @()
        } else {
            $output = & $Exe @Arguments 2>&1
            $code = $LASTEXITCODE
        }
    } finally {
        $ErrorActionPreference = $previous
    }
    if ($output) {
        $output | Select-Object -Last $Tail | ForEach-Object { Write-Log "  $_" }
    }
    if ($code -ne 0) {
        Write-Log "  NON-ZERO EXIT ($code) from: $Exe $($Arguments -join ' ')"
    }
    return $code
}

# The arms. "base" is the quantiser control; 200 and 1000 are the exploratory data-size
# curve and are the first thing to drop if time is short.
$arms = @(
    @{ File = 'mesh-qwen05b-all-q4km.gguf';  Model = 'mesh-qwen05b-tuned:v1'; Batch = 'h7-tuned-05b';     Required = $true  }
    @{ File = 'mesh-qwen05b-base-q4km.gguf'; Model = 'mesh-qwen05b-base:v1';  Batch = 'h7-base-05b';      Required = $true  }
    @{ File = 'mesh-qwen05b-1000-q4km.gguf'; Model = 'mesh-qwen05b-1000:v1';  Batch = 'h7-tuned-05b-1000'; Required = $false }
    @{ File = 'mesh-qwen05b-200-q4km.gguf';  Model = 'mesh-qwen05b-200:v1';   Batch = 'h7-tuned-05b-200';  Required = $false }
)

Write-Log '=== H7 build-and-run started ==='

# ---------------------------------------------------------------- 0. guard rails

foreach ($name in @('h5_batch', 'h6_chain')) {
    $pidFile = Join-Path $repo "logs\$name.pid"
    if (Test-Path $pidFile) {
        $other = (Get-Content $pidFile | Select-Object -First 1).Trim()
        if (Get-Process -Id $other -ErrorAction SilentlyContinue) {
            Write-Log "REFUSING to start: $name (pid $other) is still running. H5 and H6 are the confirmatory work and get the machine to themselves."
            exit 1
        }
    }
}

# A pid file only covers the two batches that write one. These two checks cover everything
# else that holds Ollama: a resumed arm launched by the watchdog, and the offline baseline.
# Sharing one Ollama instance does not corrupt a result -- temperature 0 and seed 42 still
# apply -- but it halves the throughput of both, and on a laptop with no GPU that is the
# difference between H7 finishing tonight and H7 finishing tomorrow.
foreach ($module in @('experiments\.run', 'experiments\.offline_eval')) {
    $procs = Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue
    foreach ($p in $procs) {
        if ($p.CommandLine -and $p.CommandLine -match $module) {
            Write-Log "REFUSING to start: $($module -replace '\\', '') is still running (pid $($p.ProcessId)). Nothing else may hold Ollama while H7 runs."
            exit 1
        }
    }
}

# There are two paths into this script -- a person running it, and mesh_watchdog.ps1
# launching it from the Scheduled Task -- and they can fire within the same second. The
# watchdog checks for a live `build_and_run_h7` before launching, but that check cannot
# see a copy that is about to exist, so the authority has to be here. A PID in a file,
# tested for liveness, is unambiguous in a way a command-line match is not: matching on
# the command line misidentifies this script's own PARENT shell as a competing copy.
$chainLock = Join-Path $repo 'logs\h7_chain.lock'
if (Test-Path $chainLock) {
    $holder = (Get-Content $chainLock | Select-Object -First 1).Trim()
    if ($holder -ne "$PID" -and (Get-Process -Id $holder -ErrorAction SilentlyContinue)) {
        Write-Log "REFUSING to start: another H7 chain is already running (pid $holder)."
        exit 1
    }
    Write-Log "clearing a stale H7 lock (pid $holder is gone)"
}
# Released at the end of the script. A crash instead leaves the lock behind holding a
# dead PID, which the liveness test above treats as stale -- so a crash cannot wedge H7,
# and no try/finally has to wrap the whole script to guarantee it.
if ($PSCmdlet.ShouldProcess('logs\h7_chain.lock', 'take the H7 lock')) {
    Set-Content -Path $chainLock -Value $PID
}

$present = @()
foreach ($arm in $arms) {
    $path = Join-Path $GgufDir $arm.File
    if (Test-Path $path) {
        $arm.Path = $path
        $present += $arm
        Write-Log ("found {0} ({1:N0} MB)" -f $arm.File, ((Get-Item $path).Length / 1MB))
    } elseif ($arm.Required) {
        Write-Log "MISSING required file: $path"
        Write-Log "H7 needs both the tuned model AND the pipeline-base control. Without the base, a sceptic can explain any H7 result as a quantiser difference. Stopping."
        exit 1
    } else {
        Write-Log "optional file not present, skipping that arm: $($arm.File)"
    }
}

# ---------------------------------------------------------------- 1. build into Ollama

foreach ($arm in $present) {
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try { $existing = (& ollama list 2>&1) -join "`n" } finally { $ErrorActionPreference = $previous }
    if ($existing -match [regex]::Escape($arm.Model)) {
        Write-Log "$($arm.Model) already built, skipping"
        continue
    }
    $modelfile = Join-Path $repo "modelfiles\$($arm.Batch).Modelfile"
    @"
# Built by scripts/build_and_run_h7.ps1 from $($arm.File).
#
# The TEMPLATE is copied verbatim from mesh-qwen05b:v1 -- the untuned arm this model is
# compared against -- so H7 cannot be measuring a chat-template difference. The three
# PARAMETER lines are A11.1's serving settings, identical in every arm.

FROM $($arm.Path)

TEMPLATE """$template"""

PARAMETER num_ctx 8192
PARAMETER temperature 0
PARAMETER seed 42
"@ | Set-Content -Path $modelfile -Encoding utf8

    if ($PSCmdlet.ShouldProcess($arm.Model, 'ollama create')) {
        Write-Log "building $($arm.Model) from $($arm.File)"
        Invoke-Native -Exe 'ollama' -Arguments @('create', $arm.Model, '-f', $modelfile) -Tail 1 | Out-Null
    }
}

if ($PSCmdlet.ShouldProcess('model digests', 'capture')) {
    Invoke-Native -Exe $py -Tail 1 -Arguments @(
        '-m', 'experiments.model_digests', 'capture',
        (Join-Path $repo 'results\raw\model_digests_laptop_h7.json')
    ) | Out-Null
}

# The pre-flight. The intended check was the training loss in the Kaggle notebook output,
# which is not on this machine and is behind the training account's login; this is the
# local substitute, and
# it runs here -- after the models exist, before 60 simulation runs -- so that a tune which
# changed nothing is known in 30 seconds instead of in three hours. It GATES NOTHING: a
# preregistered arm is never abandoned on the strength of a one-prompt diagnostic.
if ($PSCmdlet.ShouldProcess('tuning smoke check', 'run')) {
    Write-Log 'pre-flight: did the tuning reach the output?'
    Invoke-Native -Exe $py -Tail 60 -Arguments @(
        '-m', 'experiments.tuning_smoke', '--gguf-dir', $GgufDir
    ) | Out-Null
}

# ---------------------------------------------------------------- 2. simulation arms

foreach ($arm in $present) {
    $outDir = Join-Path $repo "results\raw\$($arm.Batch)"
    $done = @(Get-ChildItem (Join-Path $outDir '*agents_local*.csv') -ErrorAction SilentlyContinue).Count
    if ($done -ge 15) { Write-Log "$($arm.Batch) already has $done/15 runs"; continue }

    $env:MESH_MACHINE = 'laptop'
    $env:LLM_MODEL = $arm.Model
    if ($PSCmdlet.ShouldProcess($arm.Batch, 'run 15 simulation runs')) {
        # Before the runner starts, never after: git_state() is read once per process.
        Invoke-PreArmCommit $arm.Batch

        # THE GATE. The pre-arm commit is scoped to results and logs/runs, deliberately,
        # so it cannot sweep up work in progress -- which means it cannot clean a modified
        # script or doc either. Anything still uncommitted here is therefore CODE, and
        # code in flight during a confirmatory run is precisely what must not happen: the
        # runner would stamp env_git_dirty=True on all 15 rows and they could not be tied
        # to a commit hash. Every other arm in this matrix has clean provenance.
        #
        # So this refuses loudly instead of producing 15 unattributable runs. It costs
        # nothing: the Scheduled Task retries every 10 minutes and proceeds by itself once
        # the tree is clean. Two arms were already lost to this on 02.12 -- see
        # results/raw/quarantine/ -- which is why it is a stop and not a warning.
        $unclean = Get-WorkingTreeState
        if ($unclean) {
            Write-Log "REFUSING to run $($arm.Batch): the working tree is not clean, so every row would record env_git_dirty=True."
            foreach ($line in $unclean | Select-Object -First 12) { Write-Log "    $line" }
            Write-Log '    Commit or stash the above, then this arm starts on the next firing.'
            Remove-Item $chainLock -ErrorAction SilentlyContinue
            exit 1
        }

        Write-Log "running $($arm.Batch) at $($arm.Model) into its own directory"
        $code = Invoke-Native -Exe $py -OutFile (Join-Path $repo "logs\$($arm.Batch)_batch.log") -Arguments @(
            '-u', '-m', 'experiments.run',
            '--scenarios', 'S2,S4,S6', '--controllers', 'agents_local', '--seeds', '1-5',
            '--out', $outDir
        )
        Write-Log "$($arm.Batch) finished, exit $code"

        $armLogs = Join-Path $repo "results\raw\logs\$($arm.Batch)\llm"
        if (Test-Path $armLogs) {
            Invoke-Native -Exe $py -Arguments @(
                '-m', 'experiments.schema_valid', '--logs', $armLogs,
                '--out', (Join-Path $repo "results\raw\schema_valid_$($arm.Batch).csv")
            ) | Out-Null
        } else {
            Write-Log "WARNING: no prompt logs for $($arm.Batch); schema-valid not scored"
        }
    }
}

# ---------------------------------------------------------------- 3. offline baseline

if (-not $SkipOffline) {
    # mesh-qwen05b:v1 is appended deliberately. The offline table's untuned reference has
    # to be the SAME model A11.4 names as H7's untuned arm -- the one H6 actually ran --
    # not the stock qwen2.5:0.5b that happens to share its weights. They should agree
    # (temperature 0 is sent explicitly by the client, and at <=988 prompt tokens the
    # Modelfile's num_ctx 8192 cannot bind), but "should agree" is worth 20 minutes to
    # turn into "did agree", and the tuned-vs-untuned row pair then compares like with
    # like. offline_eval is keyed on model and resumable, so this is a no-op once done.
    $offlineModels = @($present | ForEach-Object { $_.Model }) + 'mesh-qwen05b:v1'
    foreach ($model in $offlineModels) {
        if ($PSCmdlet.ShouldProcess($model, 'offline eval on the frozen 300-row subset')) {
            Write-Log "offline eval: $model"
            Invoke-Native -Exe $py -Arguments @(
                '-u', '-m', 'experiments.offline_eval', '--model', $model
            ) | Out-Null
        }
    }
}

Remove-Item $chainLock -ErrorAction SilentlyContinue
Write-Log '=== H7 build-and-run finished ==='

# The final analysis MUST name every arm directory. A run_id does not name the model, so
# each arm has its own --out tree, and an arm left off the command line is simply absent
# from the results -- analyze prints "H6: NOT EVALUATED" or "H7: NOT EVALUATED" rather
# than failing. Printing the exact command here is the difference between a complete
# results table and one that quietly drops two hypotheses.
$armDirs = @('results\raw\runs', 'results\raw\h6-05b', 'results\raw\h6-15b')
foreach ($arm in $present) { $armDirs += "results\raw\$($arm.Batch)" }
$armList = $armDirs -join ' '

Write-Log 'Next, in this order -- and note that every arm directory must be named:'
Write-Log "  python -m experiments.schema_valid --logs logs\llm results\raw\logs\*\llm"
Write-Log "  python -m experiments.cause_labels"
Write-Log "  python -m experiments.analyze --runs $armList"
Write-Log "  python -m experiments.figures --runs $armList"
Write-Log '  python -m experiments.upload_tables'
Write-Log '  python -m experiments.final_package'
