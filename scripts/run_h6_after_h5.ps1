<#
    Wait for the H5 batch to finish, then run H6's two extra model arms.

        powershell -NoProfile -ExecutionPolicy Bypass -File scripts\run_h6_after_h5.ps1

    Why this exists as a script rather than as a thing I do by hand: the previous session
    was cut off mid-task by a usage limit. H5 finishes around 22:00 and H6 takes about four
    hours after it, so the handoff falls in the middle of the night before a deadline. A
    script that is already running does not depend on anyone being awake.

    THE THREE THINGS THIS SCRIPT IS CAREFUL ABOUT

    1. Each arm runs into its OWN output directory. A run's filename is
       {topology}_{scenario}_{controller}_seed{NN} and does NOT contain the model, so H5's
       3B rows already occupy the filenames H6's arms would use. Into the default
       directory the runner would skip all 30 runs as "already present"; with --force it
       would overwrite H5's data. The runner isolates logs, manifest and combined CSV per
       --out directory already.

    2. H5 is resumed before H6 starts. The runner skips finished runs, so resuming is
       cheap and cannot double-count. H5 is the one thing the brief says never to cut, so
       it gets its completeness checked rather than assumed.

    3. Each arm's results are committed BEFORE the next arm starts. Not tidiness:
       `git_state()` is read once per process, so an arm launched while the previous arm's
       CSVs sit untracked would record env_git_dirty=True in all 15 of its rows and could
       not name the code that produced it. The commit is scoped to explicit result paths so
       it cannot pick up unrelated work in progress.

    Everything it does is appended to logs\h6_chain.log.
#>

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$py = Join-Path $repo '.venv\Scripts\python.exe'
$chain = Join-Path $repo 'logs\h6_chain.log'

function Write-Log([string]$message) {
    $line = "[{0}] {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $message
    Add-Content -Path $chain -Value $line
}

function Get-RunCount([string]$directory) {
    if (-not (Test-Path $directory)) { return 0 }
    @(Get-ChildItem (Join-Path $directory '*agents_local*.csv') -ErrorAction SilentlyContinue).Count
}

function Invoke-Arm([string]$model, [string]$batch) {
    $outDir = Join-Path $repo "results\raw\$batch"
    $log = Join-Path $repo "logs\${batch}_batch.log"

    $before = Get-RunCount $outDir
    if ($before -ge 15) {
        Write-Log "$batch already has $before/15 runs; nothing to do"
        return
    }

    # A12: every row records its machine. The laptop default is correct here, but it is
    # set explicitly so the row never depends on an unset variable.
    $env:MESH_MACHINE = 'laptop'
    # An environment variable beats .env (load_dotenv runs with override=False, verified),
    # so this is what both the client and the row's environment record will say.
    $env:LLM_MODEL = $model

    Write-Log "starting $batch at model=$model into $outDir"
    & $py -u -m experiments.run `
        --scenarios S2,S4,S6 --controllers agents_local --seeds 1-5 `
        --out $outDir *> $log
    Write-Log "$batch finished with exit code $LASTEXITCODE; $(Get-RunCount $outDir)/15 runs present"

    # Score this arm's schema-valid rate from its own prompt logs, into its own CSV.
    # The analysis globs schema_valid*.csv and joins on (run_id, model).
    $armLogs = Join-Path $repo "results\raw\logs\$batch\llm"
    if (Test-Path $armLogs) {
        & $py -u -m experiments.schema_valid --logs $armLogs `
            --out (Join-Path $repo "results\raw\schema_valid_$batch.csv") *>> $log
        Write-Log "scored schema-valid for $batch"
    } else {
        Write-Log "WARNING: no prompt logs at $armLogs; schema-valid not scored for $batch"
    }

    # Commit this arm before the next one starts, so the next arm's rows are not dirty.
    Push-Location $repo
    try {
        $paths = @(
            "results/raw/$batch",
            "results/raw/${batch}_manifest.jsonl",
            "results/raw/${batch}_all_runs.csv",
            "results/raw/schema_valid_$batch.csv",
            "results/raw/logs/$batch"
        ) | Where-Object { Test-Path (Join-Path $repo $_) }
        if ($paths) {
            & git add -- $paths
            $message = @"
H6 arm: $batch at $model, $(Get-RunCount $outDir) of 15 runs

Written by scripts/run_h6_after_h5.ps1. Its own output directory, because a
run_id does not name the model and H5's 3B rows already own these filenames.
Committed before the next arm starts so that arm's rows are not recorded with
env_git_dirty=True.

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>
"@
            & git commit -q -m $message -- $paths
            Write-Log "committed $batch"
            & git push -q origin main
            Write-Log "pushed $batch"
        }
    } catch {
        Write-Log "WARNING: commit/push failed for ${batch}: $($_.Exception.Message)"
    } finally {
        Pop-Location
    }
}

# ------------------------------------------------------------------ wait for H5

Write-Log '=== chain started ==='
$runsDir = Join-Path $repo 'results\raw\runs'

$pidFile = Join-Path $repo 'logs\h5_batch.pid'
if (Test-Path $pidFile) {
    $h5 = (Get-Content $pidFile | Select-Object -First 1).Trim()
    Write-Log "waiting for the H5 batch (pid $h5)"
    while (Get-Process -Id $h5 -ErrorAction SilentlyContinue) { Start-Sleep -Seconds 60 }
    Write-Log "H5 process has exited; $(Get-RunCount $runsDir) agents_local rows present"
} else {
    Write-Log 'no H5 pid file; assuming H5 is not running'
}

# H5 is never cut, so its completeness is checked rather than assumed. The runner skips
# finished runs, so a resume is cheap; three attempts, then give up and say so loudly.
for ($attempt = 1; $attempt -le 3; $attempt++) {
    $have = Get-RunCount $runsDir
    if ($have -ge 70) { break }
    Write-Log "H5 has $have/70 rows; resume attempt $attempt"
    $env:MESH_MACHINE = 'laptop'
    $env:LLM_MODEL = 'mesh-qwen3b:v1'
    & $py -u -m experiments.run `
        --scenarios S1,S2,S3,S4,S5,S6,N0 --controllers agents_local --seeds 1-10 `
        *>> (Join-Path $repo 'logs\h5_batch.log')
    Write-Log "resume attempt $attempt finished; $(Get-RunCount $runsDir)/70 rows"
}

$final = Get-RunCount $runsDir
if ($final -lt 70) {
    Write-Log "WARNING: H5 is still incomplete at $final/70 after 3 resume attempts. Running H6 anyway, because H6 is a separate matrix and both are needed; H5's gap is recorded in its manifest."
}

# ------------------------------------------------------------------ the H6 arms

Invoke-Arm -model 'mesh-qwen05b:v1' -batch 'h6-05b'
Invoke-Arm -model 'mesh-qwen15b:v1' -batch 'h6-15b'

Write-Log "=== chain finished: H5 $(Get-RunCount $runsDir)/70, h6-05b $(Get-RunCount (Join-Path $repo 'results\raw\h6-05b'))/15, h6-15b $(Get-RunCount (Join-Path $repo 'results\raw\h6-15b'))/15 ==="
