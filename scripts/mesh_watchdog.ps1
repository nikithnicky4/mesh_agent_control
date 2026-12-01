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
      5. Otherwise everything is done: write the "all complete" marker and stop.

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
$taskName = 'MeshAgentControl-Matrix'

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
        -Settings $settings -Description 'Resume H5 and run the H6 arms. Idempotent; safe to fire any time.' -Force | Out-Null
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

# ------------------------------------------------------------------ status

$armSpec = @(
    @{ Dir = (Join-Path $repo 'results\raw\runs');   Need = 70; Model = 'mesh-qwen3b:v1';  Batch = 'runs';   Scen = 'S1,S2,S3,S4,S5,S6,N0'; Seeds = '1-10' }
    @{ Dir = (Join-Path $repo 'results\raw\h6-05b'); Need = 15; Model = 'mesh-qwen05b:v1'; Batch = 'h6-05b'; Scen = 'S2,S4,S6';             Seeds = '1-5'  }
    @{ Dir = (Join-Path $repo 'results\raw\h6-15b'); Need = 15; Model = 'mesh-qwen15b:v1'; Batch = 'h6-15b'; Scen = 'S2,S4,S6';             Seeds = '1-5'  }
)

if ($Status) {
    "runner busy      : $(Test-RunnerBusy)"
    "complete marker  : $(Test-Path $doneMarker)"
    "scheduled task   : $(if (Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue) { 'registered' } else { 'NOT registered' })"
    ""
    $next = $null
    foreach ($arm in $armSpec) {
        $have = Get-RunCount $arm.Dir
        $mark = if ($have -ge $arm.Need) { 'done' } elseif (-not $next) { $next = $arm; '<-- next' } else { 'queued' }
        "  {0,-9} {1,3}/{2,-3} {3,-18} {4}" -f $arm.Batch, $have, $arm.Need, $arm.Model, $mark
    }
    ""
    if ($next) { "next arm: $($next.Batch) at $($next.Model)" } else { "nothing left to run" }
    exit 0
}

# ------------------------------------------------------------------ one pass

if (Test-Path $doneMarker) { exit 0 }

if (Test-RunnerBusy) {
    # Normal and expected most of the time. Not logged, or the log would be 99% noise.
    exit 0
}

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
        Write-Log 'all arms complete: H5 70/70, h6-05b 15/15, h6-15b 15/15'
        Set-Content -Path $doneMarker -Value (Get-Date -Format 'o')
        exit 0
    }

    # Commit whatever the previous arm left behind, so this arm's rows are not dirty.
    Push-Location $repo
    try {
        $dirty = & git status --porcelain -- results logs/runs
        if ($dirty) {
            & git add -- results logs/runs 2>&1 | Out-Null
            & git commit -q -m "Experiment data: $($target.Batch) about to start

Committed by scripts/mesh_watchdog.ps1 before launching the next arm, so that
arm's rows record a clean tree. git_state() is read once per process, so an arm
started on an untracked tree would mark all its rows env_git_dirty=True.

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>" -- results logs/runs 2>&1 | Out-Null
            & git push -q origin main 2>&1 | Out-Null
            Write-Log "committed and pushed data before starting $($target.Batch)"
        }
    } catch {
        Write-Log "WARNING: pre-arm commit failed: $($_.Exception.Message)"
    } finally {
        Pop-Location
    }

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
