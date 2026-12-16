<#
.SYNOPSIS
    Windows PowerShell task runner for the INDEX_0 monorepo.

.DESCRIPTION
    Provides Windows-native equivalents for the Makefile targets:
    install, lint, test, dev, down, clean, and help.
    Safely skips components that have not been scaffolded yet.

.EXAMPLE
    .\make.ps1 install
    .\make.ps1 lint
    .\make.ps1 dev
#>

[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [ValidateSet("help", "install", "lint", "test", "dev", "down", "clean")]
    [string]$Task = "help"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$RepoRoot = $PSScriptRoot
Push-Location $RepoRoot

$ComposeProject = "index0"
$EnvFile = ".env"
$ComposeFilePath = "infrastructure/docker/docker-compose.yml"

function Find-ComposeFile {
    if (Test-Path $ComposeFilePath) {
        return $ComposeFilePath
    }
    return $null
}

function Get-JsWorkspacePackages {
    Get-ChildItem -Path "apps/*/package.json", "packages/*/package.json" -ErrorAction SilentlyContinue
}

function Assert-CommandAvailable {
    param([Parameter(Mandatory = $true)][string]$Name)
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        throw "Required command '$Name' was not found on PATH."
    }
}

function Invoke-StepCommand {
    param(
        [Parameter(Mandatory = $true)][scriptblock]$Command,
        [Parameter(Mandatory = $true)][string]$Description
    )
    Write-Host $Description -ForegroundColor Cyan
    & $Command
    if ($LASTEXITCODE -ne 0) {
        throw "Step failed with exit code ${LASTEXITCODE}: $Description"
    }
}

function Show-Help {
    Write-Host "INDEX_0 Monorepo Task Runner (Windows PowerShell)" -ForegroundColor Green
    Write-Host ""
    Write-Host "Usage: .\make.ps1 <task>"
    Write-Host ""
    Write-Host "Tasks:"
    Write-Host "  install  Install JS/TS workspace and Python (uv) dependencies if present"
    Write-Host "  lint     Run linters across initialized JS/TS and Python workspaces"
    Write-Host "  test     Run test suites across initialized JS/TS and Python workspaces"
    Write-Host "  dev      Start Docker infrastructure and available dev servers"
    Write-Host "  down     Stop Docker Compose infrastructure services"
    Write-Host "  clean    Remove build and cache artifacts"
    Write-Host "  help     Show this help message"
}

function Invoke-Install {
    if (Test-Path "package.json") {
        Assert-CommandAvailable "pnpm"
        Invoke-StepCommand -Description "[install] Installing pnpm workspace dependencies..." -Command { pnpm install }
    } else {
        Write-Host "[install] Root package.json not found; skipping pnpm install." -ForegroundColor Yellow
    }

    if (Test-Path "backend/pyproject.toml") {
        Assert-CommandAvailable "uv"
        Push-Location "backend"
        try {
            Invoke-StepCommand -Description "[install] Syncing backend Python dependencies with uv..." -Command { uv sync }
        } finally {
            Pop-Location
        }
    } else {
        Write-Host "[install] backend/pyproject.toml not found yet; skipping backend." -ForegroundColor Yellow
    }

    if (Test-Path "apps/cli/pyproject.toml") {
        Assert-CommandAvailable "uv"
        Push-Location "apps/cli"
        try {
            Invoke-StepCommand -Description "[install] Syncing CLI Python dependencies with uv..." -Command { uv sync }
        } finally {
            Pop-Location
        }
    } else {
        Write-Host "[install] apps/cli/pyproject.toml not found yet; skipping CLI." -ForegroundColor Yellow
    }
}

function Invoke-Lint {
    $jsPkgs = @(Get-JsWorkspacePackages)
    if ($jsPkgs.Count -gt 0) {
        Assert-CommandAvailable "pnpm"
        Invoke-StepCommand -Description "[lint] Running Turborepo lint..." -Command { pnpm lint }
    } else {
        Write-Host "[lint] No JS/TS workspace packages found yet; skipping pnpm lint." -ForegroundColor Yellow
    }

    if (Test-Path "backend/pyproject.toml") {
        Assert-CommandAvailable "uv"
        Push-Location "backend"
        try {
            Invoke-StepCommand -Description "[lint] Running backend ruff check..." -Command { uv run ruff check . }
        } finally {
            Pop-Location
        }
    } else {
        Write-Host "[lint] backend/pyproject.toml not found yet; skipping backend lint." -ForegroundColor Yellow
    }

    if (Test-Path "apps/cli/pyproject.toml") {
        Assert-CommandAvailable "uv"
        Push-Location "apps/cli"
        try {
            Invoke-StepCommand -Description "[lint] Running CLI ruff check..." -Command { uv run ruff check . }
        } finally {
            Pop-Location
        }
    } else {
        Write-Host "[lint] apps/cli/pyproject.toml not found yet; skipping CLI lint." -ForegroundColor Yellow
    }
}

function Invoke-Test {
    $jsPkgs = @(Get-JsWorkspacePackages)
    if ($jsPkgs.Count -gt 0) {
        Assert-CommandAvailable "pnpm"
        Invoke-StepCommand -Description "[test] Running Turborepo test..." -Command { pnpm test }
    } else {
        Write-Host "[test] No JS/TS workspace packages found yet; skipping pnpm test." -ForegroundColor Yellow
    }

    if (Test-Path "backend/pyproject.toml") {
        Assert-CommandAvailable "uv"
        Push-Location "backend"
        try {
            Invoke-StepCommand -Description "[test] Running backend pytest..." -Command { uv run pytest }
        } finally {
            Pop-Location
        }
    } else {
        Write-Host "[test] backend/pyproject.toml not found yet; skipping backend tests." -ForegroundColor Yellow
    }

    if (Test-Path "apps/cli/pyproject.toml") {
        Assert-CommandAvailable "uv"
        Push-Location "apps/cli"
        try {
            Invoke-StepCommand -Description "[test] Running CLI pytest..." -Command { uv run pytest }
        } finally {
            Pop-Location
        }
    } else {
        Write-Host "[test] apps/cli/pyproject.toml not found yet; skipping CLI tests." -ForegroundColor Yellow
    }
}

function Invoke-Dev {
    $composeFile = Find-ComposeFile
    if ($composeFile) {
        if (-not (Test-Path $EnvFile)) {
            throw "Environment file '$EnvFile' not found. Copy .env.example to .env and configure secrets first."
        }
        Assert-CommandAvailable "docker"
        Invoke-StepCommand -Description "[dev] Starting Docker infrastructure from $composeFile..." -Command { docker compose -p $ComposeProject --env-file $EnvFile -f $composeFile up -d }
    } else {
        Write-Host "[dev] No Docker Compose file found yet; skipping container startup." -ForegroundColor Yellow
    }

    $hasBackend = Test-Path "backend/app/main.py"
    $jsPkgs = @(Get-JsWorkspacePackages)
    $hasJs = $jsPkgs.Count -gt 0

    if ($hasBackend -and $hasJs) {
        Assert-CommandAvailable "uv"
        Assert-CommandAvailable "pnpm"
        Write-Host "[dev] Starting FastAPI backend and JS/TS dev servers..." -ForegroundColor Cyan
        $backendProc = Start-Process -FilePath "uv" `
            -ArgumentList @("run", "uvicorn", "app.main:app", "--reload", "--host", "0.0.0.0", "--port", "8000") `
            -WorkingDirectory (Join-Path $RepoRoot "backend") `
            -PassThru
        try {
            pnpm dev
            if ($LASTEXITCODE -ne 0) {
                throw "pnpm dev exited with code $LASTEXITCODE"
            }
        } finally {
            if ($backendProc -and -not $backendProc.HasExited) {
                Stop-Process -Id $backendProc.Id -Force -ErrorAction SilentlyContinue
            }
        }
    } elseif ($hasBackend) {
        Assert-CommandAvailable "uv"
        Push-Location "backend"
        try {
            Invoke-StepCommand -Description "[dev] Starting FastAPI backend..." -Command { uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000 }
        } finally {
            Pop-Location
        }
    } elseif ($hasJs) {
        Assert-CommandAvailable "pnpm"
        Invoke-StepCommand -Description "[dev] Starting JS/TS dev servers..." -Command { pnpm dev }
    } else {
        Write-Host "[dev] No application entrypoints found yet; skipping dev servers." -ForegroundColor Yellow
    }
}

function Invoke-Down {
    $composeFile = Find-ComposeFile
    if ($composeFile) {
        Assert-CommandAvailable "docker"
        if (Test-Path $EnvFile) {
            Invoke-StepCommand -Description "[down] Stopping Docker infrastructure from $composeFile..." -Command { docker compose -p $ComposeProject --env-file $EnvFile -f $composeFile down }
        } else {
            Invoke-StepCommand -Description "[down] Stopping Docker infrastructure from $composeFile..." -Command { docker compose -p $ComposeProject -f $composeFile down }
        }
    } else {
        Write-Host "[down] No Docker Compose file found yet; nothing to stop." -ForegroundColor Yellow
    }
}

function Invoke-Clean {
    Write-Host "[clean] Removing build and cache artifacts..." -ForegroundColor Cyan
    $staticPaths = @(
        ".turbo",
        "coverage",
        "htmlcov",
        "playwright-report",
        "test-results",
        "backend/.pytest_cache",
        "backend/.mypy_cache",
        "backend/.ruff_cache",
        "apps/cli/.pytest_cache",
        "apps/cli/.mypy_cache",
        "apps/cli/.ruff_cache"
    )
    $globPaths = @(
        "apps/*/.next",
        "apps/*/dist",
        "apps/*/build",
        "apps/*/.output",
        "apps/*/.wxt",
        "apps/*/.turbo",
        "packages/*/dist",
        "packages/*/build",
        "packages/*/.turbo"
    )

    foreach ($p in $staticPaths) {
        if (Test-Path $p) {
            Remove-Item -Path $p -Recurse -Force -ErrorAction SilentlyContinue
        }
    }
    foreach ($pattern in $globPaths) {
        Get-Item -Path $pattern -ErrorAction SilentlyContinue | ForEach-Object {
            Remove-Item -Path $_.FullName -Recurse -Force -ErrorAction SilentlyContinue
        }
    }
    foreach ($pyRoot in @("backend", "apps/cli")) {
        if (Test-Path $pyRoot) {
            Get-ChildItem -Path $pyRoot -Directory -Recurse -Filter "__pycache__" -ErrorAction SilentlyContinue | ForEach-Object {
                Remove-Item -Path $_.FullName -Recurse -Force -ErrorAction SilentlyContinue
            }
        }
    }
    Write-Host "[clean] Done." -ForegroundColor Green
}

try {
    switch ($Task) {
        "help"    { Show-Help }
        "install" { Invoke-Install }
        "lint"    { Invoke-Lint }
        "test"    { Invoke-Test }
        "dev"     { Invoke-Dev }
        "down"    { Invoke-Down }
        "clean"   { Invoke-Clean }
    }
} finally {
    Pop-Location
}
