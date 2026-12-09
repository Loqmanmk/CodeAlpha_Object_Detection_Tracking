<#
.SYNOPSIS
    Windows PowerShell equivalent of the Makefile. Every task wraps Docker.
.EXAMPLE
    ./tasks.ps1 test
    ./tasks.ps1 add-py -Pkg httpx -Dev
    ./tasks.ps1 run-cli -Src samples/demo.mp4 -Extra '--max-frames 100'
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [ValidateSet('help', 'build', 'up', 'down', 'logs', 'shell-backend', 'lock', 'sync', 'test',
        'lint', 'typecheck', 'format', 'check', 'audit', 'add-py', 'add-js', 'clean',
        'run-cli', 'download-sample')]
    [string]$Task = 'help',
    [string]$Pkg,
    [switch]$Dev,
    [string]$Src = 'samples/demo.mp4',
    [string]$Extra = ''
)

$ErrorActionPreference = 'Stop'
Set-Location -Path $PSScriptRoot

function Invoke-Compose {
    param([Parameter(ValueFromRemainingArguments = $true)][string[]]$Arguments)
    & docker compose @Arguments
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

function Invoke-Backend {
    param([Parameter(ValueFromRemainingArguments = $true)][string[]]$Arguments)
    Invoke-Compose run --rm backend @Arguments
}

switch ($Task) {
    'help' {
        Write-Output 'Tasks: build, up, down, logs, shell-backend, lock, sync, test, lint, typecheck,'
        Write-Output '       format, check, audit, add-py -Pkg <name> [-Dev], add-js -Pkg <name>, clean,'
        Write-Output '       download-sample, run-cli [-Src <video>] [-Extra "<extra flags>"]'
    }
    'download-sample' { Invoke-Backend sh scripts/download_sample.sh }
    'run-cli' {
        $cliFlags = if ($Extra) { $Extra -split '\s+' } else { @() }
        Invoke-Backend uv run --locked python -m tracker run --source $Src @cliFlags
    }
    'build'         { Invoke-Compose build }
    'up'            { Invoke-Compose up -d --build }
    'down'          { Invoke-Compose down }
    'logs'          { Invoke-Compose logs -f }
    'shell-backend' { Invoke-Backend bash }
    'lock'          { Invoke-Backend uv lock }
    'sync'          { Invoke-Backend uv sync --locked }
    'test'          { Invoke-Backend uv run --locked pytest }
    'lint'          { Invoke-Backend sh -c 'uv run --locked ruff check . && uv run --locked black --check .' }
    'typecheck'     { Invoke-Backend uv run --locked mypy }
    'format'        { Invoke-Backend sh -c 'uv run --locked ruff check --fix . && uv run --locked black .' }
    'check'         { Invoke-Backend sh -c 'uv run --locked ruff check . && uv run --locked black --check . && uv run --locked mypy && uv run --locked pytest' }
    'audit'         { Invoke-Backend uv run --locked pip-audit --skip-editable }
    'add-py' {
        if (-not $Pkg) { throw 'Usage: ./tasks.ps1 add-py -Pkg <name> [-Dev]' }
        if ($Dev) { Invoke-Backend uv add --dev $Pkg } else { Invoke-Backend uv add $Pkg }
    }
    'add-js' { throw 'The frontend container is added in Phase 6.' }
    'clean'  { Invoke-Compose down -v }
}
