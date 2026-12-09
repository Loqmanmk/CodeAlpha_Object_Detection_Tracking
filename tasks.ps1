<#
.SYNOPSIS
    Windows PowerShell equivalent of the Makefile. Every task wraps Docker.
.EXAMPLE
    ./tasks.ps1 up
    ./tasks.ps1 check
    ./tasks.ps1 add-py -Pkg httpx -Dev
    ./tasks.ps1 add-js -Pkg date-fns
    ./tasks.ps1 run-cli -Src samples/demo.mp4 -Extra '--max-frames 100'
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [ValidateSet('help', 'build', 'up', 'down', 'logs', 'shell-backend', 'shell-frontend', 'lock',
        'sync', 'test', 'test-backend', 'test-frontend', 'lint', 'typecheck', 'format', 'check',
        'audit', 'add-py', 'add-js', 'clean', 'run-cli', 'download-sample')]
    [string]$Task = 'help',
    [string]$Pkg,
    [switch]$Dev,
    [string]$Src = 'samples/demo.mp4',
    [string]$Extra = ''
)

$ErrorActionPreference = 'Stop'
Set-Location -Path $PSScriptRoot

$PnpmInstall = 'pnpm install --frozen-lockfile --reporter=silent'
$BackendLint = 'uv run --locked ruff check . && uv run --locked black --check .'
$BackendTypes = 'uv run --locked mypy'
$BackendTests = 'uv run --locked pytest'

# Plain functions (no param block) on purpose: an advanced function would treat
# flags like `-d` as its own common parameters (-Debug) instead of passing them on.
function Invoke-Compose {
    & docker compose @args
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

function Invoke-Backend {
    Invoke-Compose run --rm backend @args
}

function Invoke-Frontend {
    # One shell command string, run after installing from the lockfile.
    Invoke-Compose run --rm --no-deps frontend sh -c "$PnpmInstall && $($args[0])"
}

switch ($Task) {
    'help' {
        Write-Output 'Tasks: build, up, down, logs, shell-backend, shell-frontend, lock, sync,'
        Write-Output '       test, test-backend, test-frontend, lint, typecheck, format, check, audit,'
        Write-Output '       add-py -Pkg <name> [-Dev], add-js -Pkg <name> [-Dev], clean,'
        Write-Output '       download-sample, run-cli [-Src <video>] [-Extra "<extra flags>"]'
    }
    'download-sample' { Invoke-Backend sh scripts/download_sample.sh }
    'run-cli' {
        $cliFlags = if ($Extra) { $Extra -split '\s+' } else { @() }
        Invoke-Backend uv run --locked python -m tracker run --source $Src @cliFlags
    }
    'build'          { Invoke-Compose build }
    'up'             { Invoke-Compose up -d --build }
    'down'           { Invoke-Compose down }
    'logs'           { Invoke-Compose logs -f }
    'shell-backend'  { Invoke-Backend bash }
    'shell-frontend' { Invoke-Compose run --rm --no-deps frontend sh }
    'lock'           { Invoke-Backend uv lock }
    'sync'           { Invoke-Backend uv sync --locked }
    'test-backend'   { Invoke-Backend sh -c $BackendTests }
    'test-frontend'  { Invoke-Frontend 'pnpm test' }
    'test' {
        Invoke-Backend sh -c $BackendTests
        Invoke-Frontend 'pnpm test'
    }
    'lint' {
        Invoke-Backend sh -c $BackendLint
        Invoke-Frontend 'pnpm lint'
    }
    'typecheck' {
        Invoke-Backend sh -c $BackendTypes
        Invoke-Frontend 'pnpm typecheck'
    }
    'format' {
        Invoke-Backend sh -c 'uv run --locked ruff check --fix . && uv run --locked black .'
        Invoke-Frontend 'pnpm format'
    }
    'check' {
        Invoke-Backend sh -c "$BackendLint && $BackendTypes && $BackendTests"
        Invoke-Frontend 'pnpm lint && pnpm typecheck && pnpm test'
    }
    'audit' {
        Invoke-Backend uv run --locked pip-audit --skip-editable
        Invoke-Frontend 'pnpm audit'
    }
    'add-py' {
        if (-not $Pkg) { throw 'Usage: ./tasks.ps1 add-py -Pkg <name> [-Dev]' }
        if ($Dev) { Invoke-Backend uv add --dev $Pkg } else { Invoke-Backend uv add $Pkg }
    }
    'add-js' {
        if (-not $Pkg) { throw 'Usage: ./tasks.ps1 add-js -Pkg <name> [-Dev]' }
        $flag = if ($Dev) { '--save-dev ' } else { '' }
        Invoke-Frontend "pnpm add $flag$Pkg"
    }
    'clean' { Invoke-Compose down -v }
}
