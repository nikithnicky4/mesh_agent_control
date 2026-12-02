<#
    Keep the experiment matrix moving, with no dependence on any interactive session.

    Registered as a Windows Scheduled Task that fires every 10 minutes and at logon:

        powershell -NoProfile -ExecutionPolicy Bypass -File scripts\mesh_watchdog.ps1 -Register
        powershell -NoProfile -ExecutionPolicy Bypass -File scripts\mesh_watchdog.ps1 -Unregister
        powershell -NoProfile -ExecutionPolicy Bypass -File scripts\mesh_watchdog.ps1 -Once   # run one pass now

    WHY A SCHEDULED TASK AND NOT A BACKGROUND PROCESS. The previous handoff was a
    long-lived PowerShell process started from a Claude Code tool call. It was already
    orphaned from its parent, which is good, but "orphaned" is not the same as
    "independent": a harness that terminates its process tree, or a job object closing,
    would take it with it, and the failure would be silent -- H5 would finish at ~20:30
    and H6 would simply never start. A Scheduled Task is owned by the task scheduler, not
    by any session, and it fires again every 10 minutes regardless of what happened to the
    last one.

    WHAT IT DOES, once per firing, in strict priority order:

      1. If a run is already in progress, do nothing at all. (Checked by lock file AND by
         looking for a live `experiments.run` process, so a stale lock cannot wedge it.)
      2. If H5 has fewer than 70 runs, resume H5. The runner skips finished runs, so a
         resume is cheap and cannot double-count.
      3. Otherwise, if the 0.5B H6 arm has fewer than 15 runs, run it.
      4. Otherwise, if the 1.5B H6 arm has fewer than 15 runs, run it.
      5. Otherwise H5 and H6 are done: write the matrix marker, then hand over to H7 by
         launching scripts/build_and_run_h7.ps1 -- but only once the four .gguf files are
         on the Desktop and nothing else is using Ollama.
      6. Otherwise everything, H7 included, is done: write the H7 marker and stop.

    WHY H7 IS A STAGE HERE AND NOT A SEPARATE TASK. H7 must not depend on an interactive
    session for exactly the reason H6 must not, and the files it needs arrive at an hour
    nobody should have to be awake for. This queue is also the only place that already
    knows how to serialise work onto one Ollama instance, so H7 joins the queue rather
    than racing it.

    THE OFFLINE GUARD. `experiments.offline_eval` also talks to Ollama but is NOT an
    `experiments.run`, so Test-RunnerBusy cannot see it. Without a check of its own the
    watchdog would start H7 beside a running offline baseline and the two would halve each
    other's throughput on one laptop with no GPU.

    EACH ARM IS COMMITTED BEFORE THE NEXT STARTS. `git_state()` is read once per process,
    so an arm launched while the previous arm's CSVs sit untracked would record
    env_git_dirty=True in all 15 of its rows and could not name the code that produced it.
    The commit is scoped to explicit result paths so it cannot sweep up work in progress.

    It is idempotent and safe to fire at any time, including while H5 is running, and
    including twice at once.
#>

[CmdletBinding()]
param(
    [switch]$Register,
    [switch]$Unregister,
    [switch]$Once,
    [switch]$Status   # print the counts and the arm that would run next; launch nothing
)

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$py = Join-Path $repo '.venv\Scripts\python.exe'
$log = Join-Path $repo 'logs\watchdog.log'
$lock = Join-Path $repo 'logs\watchdog.lock'
$doneMarker = Join-Path $repo 'logs\matrix_complete.marker'
$h7Marker = Join-Path $repo 'logs\h7_complete.marker'
$h7Waiting = Join-Path $repo 'logs\h7_waiting_for_gguf.marker'
$h7Script = Join-Path $PSScriptRoot 'build_and_run_h7.ps1'
$taskName = 'MeshAgentControl-Matrix'

# WHERE THE .gguf FILES LIVE, and why this is a list rather than the Desktop.
# They were downloaded to the Desktop, which is on C:. On 2026-12-02 C: hit **zero bytes
# free** with the four of them (1.6 GB) sitting there, which would have stopped H7 dead.
# They were moved to D:, where there is 114 GB -- and `ollama create` was always going to
# write to D: anyway, because OLLAMA_MODELS points at D:\ollama\models. Both locations are
# searched so that this keeps working whichever drive the files are on, and so that
# dropping a fresh export on the Desktop still does the right thing.
$ggufCandidates = @('D:\mesh-gguf', (Join-Path $env:USERPROFILE 'Desktop'))

function Write-Log([string]$message) {
    New-Item -ItemType Directory -Force (Split-Path $log) | Out-Null
    Add-Content -Path $log -Value ("[{0}] {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $message)
}

function Get-RunCount([string]$directory) {
    if (-not (Test-Path $directory)) { return 0 }
    @(Get-ChildItem (Join-Path $directory '*agents_local*.csv') -ErrorAction SilentlyContinue).Count
}

function Test-RunnerBusy {
    # A live `experiments.run` anywhere means work is in progress. This is the real
    # check; the lock file is only a fast path, and a stale lock must never wedge us.
    $procs = Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue
    foreach ($p in $procs) {
        if ($p.CommandLine -and $p.CommandLine -match 'experiments\.run') { return $true }
    }
    return $false
}

function Test-OfflineBusy {
    # `experiments.offline_eval` is not an `experiments.run`, so the check above is blind
    # to it. It holds Ollama for ~20 minutes per model, and H7 must wait for it.
    $procs = Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue
    foreach ($p in $procs) {
        if ($p.CommandLine -and $p.CommandLine -match 'experiments\.offline_eval') { return $true }
    }
    return $false
}

function Test-H7Busy {
    # The H7 chain spends its first minutes in `ollama create`, with no python process
    # alive at all, so it has to be recognised by its own command line -- otherwise the
    # next firing would start a second copy on top of the first.
    $procs = Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" -ErrorAction SilentlyContinue
    foreach ($p in $procs) {
        if ($p.CommandLine -and $p.CommandLine -match 'build_and_run_h7') { return $true }
    }
    return $false
}

function Invoke-PreArmCommit([string]$label) {
    # Commit whatever the previous arm left behind, so the next arm's rows are not dirty.
    Push-Location $repo
    $previous = $ErrorActionPreference
    # `git status` writes "LF will be replaced by CRLF" to stderr, and under Windows
    # PowerShell 5.1 with ErrorActionPreference = 'Stop' that is a TERMINATING error. It
    # skipped this commit entirely at 01:24 on 02.12, logged as "pre-arm commit failed"
    # over a line-ending notice -- a protection that silently does nothing is worse than
    # no protection, because it is trusted.
    $ErrorActionPreference = 'Continue'
    try {
        $dirty = @(& git status --porcelain -- results logs/runs 2>$null | Where-Object { $_ })
        if ($dirty) {
            & git add -- results logs/runs 2>&1 | Out-Null
            & git commit -q -m "Experiment data: $label about to start

Committed by scripts/mesh_watchdog.ps1 before launching the next arm, so that
arm's rows record a clean tree. git_state() is read once per process, so an arm
started on an untracked tree would mark all its rows env_git_dirty=True.

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>" -- results logs/runs 2>&1 | Out-Null
            & git push -q origin main 2>&1 | Out-Null
            Write-Log "committed and pushed data before starting $label"
        }
    } catch {
        Write-Log "WARNING: pre-arm commit failed: $($_.Exception.Message)"
    } finally {
        $ErrorActionPreference = $previous
        Pop-Location
    }
}

# ------------------------------------------------------------------ registration

if ($Register) {
    $action = New-ScheduledTaskAction -Execute 'powershell.exe' `
        -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$PSCommandPath`"" `
        -WorkingDirectory $repo
    $triggers = @(
        $(New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) `
            -RepetitionInterval (New-TimeSpan -Minutes 10) -RepetitionDuration (New-TimeSpan -Days 2)),
        $(New-ScheduledTaskTrigger -AtLogOn)
    )
    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
        -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 12)
    Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $triggers `
        -Settings $settings -Description 'Resume H5, run the H6 arms, then hand over to H7. Idempotent; safe to fire any time.' -Force | Out-Null
    Write-Log "registered scheduled task '$taskName' (every 10 min, and at logon)"
    "registered '$taskName'"
    exit 0
}

if ($Unregister) {
    Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction SilentlyContinue
    Write-Log "unregistered scheduled task '$taskName'"
    "unregistered '$taskName'"
    exit 0
}

# ------------------------------------------------------------------ the queue

$armSpec = @(
    @{ Dir = (Join-Path $repo 'results\raw\runs');   Need = 70; Model = 'mesh-qwen3b:v1';  Batch = 'runs';   Scen = 'S1,S2,S3,S4,S5,S6,N0'; Seeds = '1-10' }
    @{ Dir = (Join-Path $repo 'results\raw\h6-05b'); Need = 15; Model = 'mesh-qwen05b:v1'; Batch = 'h6-05b'; Scen = 'S2,S4,S6';             Seeds = '1-5'  }
    @{ Dir = (Join-Path $repo 'results\raw\h6-15b'); Need = 15; Model = 'mesh-qwen15b:v1'; Batch = 'h6-15b'; Scen = 'S2,S4,S6';             Seeds = '1-5'  }
)

# The H7 arms, in the order build_and_run_h7.ps1 builds them. Only the first two are
# required: the tuned model and the pipeline-base control. Without the base control any
# H7 result can be explained away as a difference between quantiser runs.
$h7Spec = @(
    @{ File = 'mesh-qwen05b-all-q4km.gguf';  Batch = 'h7-tuned-05b';      Required = $true  }
    @{ File = 'mesh-qwen05b-base-q4km.gguf'; Batch = 'h7-base-05b';       Required = $true  }
    @{ File = 'mesh-qwen05b-1000-q4km.gguf'; Batch = 'h7-tuned-05b-1000'; Required = $false }
    @{ File = 'mesh-qwen05b-200-q4km.gguf';  Batch = 'h7-tuned-05b-200';  Required = $false }
)

function Resolve-GgufDir {
    # The first candidate holding every REQUIRED file wins. Falling back to the first
    # candidate that merely exists keeps the "waiting" message pointing somewhere real.
    $required = @($h7Spec | Where-Object { $_.Required } | ForEach-Object { $_.File })
    foreach ($dir in $ggufCandidates) {
        if (-not (Test-Path $dir)) { continue }
        $missing = @($required | Where-Object { -not (Test-Path (Join-Path $dir $_)) })
        if ($missing.Count -eq 0) { return $dir }
    }
    foreach ($dir in $ggufCandidates) { if (Test-Path $dir) { return $dir } }
    return $ggufCandidates[0]
}

$ggufDir = Resolve-GgufDir

function Get-H7State {
    # 'waiting' (a required .gguf is absent), 'incomplete' (work to do) or 'done'.
    # Completeness is judged only over arms that actually have a file, exactly as the H7
    # script itself decides what to run, so an optional arm whose file never arrived
    # cannot hold the queue open forever.
    $requiredMissing = $false
    $pending = 0
    foreach ($arm in $h7Spec) {
        if (-not (Test-Path (Join-Path $ggufDir $arm.File))) {
            if ($arm.Required) { $requiredMissing = $true }
            continue
        }
        if ((Get-RunCount (Join-Path $repo "results\raw\$($arm.Batch)")) -lt 15) { $pending++ }
    }
    if ($requiredMissing) { return 'waiting' }
    if ($pending -gt 0) { return 'incomplete' }
    return 'done'
}

# ------------------------------------------------------------------ status

if ($Status) {
    "runner busy      : $(Test-RunnerBusy)"
    "offline busy     : $(Test-OfflineBusy)"
    "h7 busy          : $(Test-H7Busy)"
    "matrix marker    : $(Test-Path $doneMarker)"
    "h7 marker        : $(Test-Path $h7Marker)"
    "scheduled task   : $(if (Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue) { 'registered' } else { 'NOT registered' })"
    ""
    $next = $null
    foreach ($arm in $armSpec) {
        $have = Get-RunCount $arm.Dir
        $mark = if ($have -ge $arm.Need) { 'done' } elseif (-not $next) { $next = $arm; '<-- next' } else { 'queued' }
        "  {0,-9} {1,3}/{2,-3} {3,-18} {4}" -f $arm.Batch, $have, $arm.Need, $arm.Model, $mark
    }
    ""
    "H7 -- needs the .gguf files in $ggufDir"
    foreach ($arm in $h7Spec) {
        $have = Get-RunCount (Join-Path $repo "results\raw\$($arm.Batch)")
        $state = if (-not (Test-Path (Join-Path $ggufDir $arm.File))) {
            if ($arm.Required) { 'MISSING -- required' } else { 'file absent, arm skipped' }
        } elseif ($have -ge 15) { 'done' } else { 'queued' }
        "  {0,-20} {1,3}/15  {2}" -f $arm.Batch, $have, $state
    }
    ""
    $h7State = Get-H7State
    if ($next) { "next arm: $($next.Batch) at $($next.Model)" }
    elseif ($h7State -ne 'done') { "next arm: H7 ($h7State)" }
    else { "nothing left to run" }
    exit 0
}

# ------------------------------------------------------------------ one pass

if ((Test-Path $doneMarker) -and (Test-Path $h7Marker)) { exit 0 }

# Each of these is normal and expected most of the time, so none of them is logged -- the
# log would otherwise be 99% noise. Note the parentheses: `if (Test-RunnerBusy -or ...)`
# would pass `-or` to the function as an argument instead of testing it.
if ((Test-RunnerBusy) -or (Test-OfflineBusy) -or (Test-H7Busy)) { exit 0 }

# A lock only guards against two firings racing in the seconds before a runner appears.
if (Test-Path $lock) {
    $age = (Get-Date) - (Get-Item $lock).LastWriteTime
    if ($age.TotalMinutes -lt 5) { exit 0 }
    Write-Log "clearing a stale lock ($([int]$age.TotalMinutes) min old, no runner alive)"
}
Set-Content -Path $lock -Value $PID

try {
    $target = $null
    foreach ($arm in $armSpec) {
        if ((Get-RunCount $arm.Dir) -lt $arm.Need) { $target = $arm; break }
    }

    if (-not $target) {
        if (-not (Test-Path $doneMarker)) {
            Write-Log 'all arms complete: H5 70/70, h6-05b 15/15, h6-15b 15/15'
            Set-Content -Path $doneMarker -Value (Get-Date -Format 'o')
        }

        # ---------------------------------------------------- stage 5: hand over to H7
        $h7State = Get-H7State
        if ($h7State -eq 'done') {
            if (-not (Test-Path $h7Marker)) {
                Write-Log 'H7 complete: every arm with a .gguf file has its 15 runs'
                Set-Content -Path $h7Marker -Value (Get-Date -Format 'o')
            }
            exit 0
        }

        if ($h7State -eq 'waiting') {
            # Logged once, not every ten minutes, but logged -- an H7 that never started
            # must leave a reason behind rather than nothing at all.
            if (-not (Test-Path $h7Waiting)) {
                Write-Log "H7 is next but a required .gguf is not in $ggufDir yet; waiting"
                Set-Content -Path $h7Waiting -Value (Get-Date -Format 'o')
            }
            exit 0
        }

        Remove-Item $h7Waiting -ErrorAction SilentlyContinue
        Invoke-PreArmCommit 'h7'
        Write-Log "launching H7: $h7Script -GgufDir $ggufDir"
        Start-Process -FilePath 'powershell.exe' -ArgumentList @(
            '-NoProfile', '-ExecutionPolicy', 'Bypass', '-WindowStyle', 'Hidden',
            '-File', "`"$h7Script`"", '-GgufDir', "`"$ggufDir`""
        ) -WorkingDirectory $repo -WindowStyle Hidden | Out-Null
        Write-Log 'launched H7'
        exit 0
    }

    Invoke-PreArmCommit $target.Batch

    $have = Get-RunCount $target.Dir
    Write-Log "starting $($target.Batch) at $($target.Model): $have/$($target.Need) present"

    $env:MESH_MACHINE = 'laptop'
    $env:LLM_MODEL = $target.Model
    $batchLog = Join-Path $repo "logs\$($target.Batch)_batch.log"
    $arguments = @('-u', '-m', 'experiments.run',
        '--scenarios', $target.Scen, '--controllers', 'agents_local', '--seeds', $target.Seeds)
    if ($target.Batch -ne 'runs') { $arguments += @('--out', $target.Dir) }

    # Started detached: this pass returns immediately and the next firing sees the runner
    # alive and does nothing. A pass must never block the scheduler for hours.
    Start-Process -FilePath $py -ArgumentList $arguments -WorkingDirectory $repo `
        -RedirectStandardOutput $batchLog -RedirectStandardError "$batchLog.err" `
        -WindowStyle Hidden | Out-Null
    Write-Log "launched $($target.Batch)"
} finally {
    Remove-Item $lock -ErrorAction SilentlyContinue
}
