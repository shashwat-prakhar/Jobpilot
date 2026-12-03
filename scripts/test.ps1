param(
    [ValidateSet("lint", "unit", "integration", "all")]
    [string]$Target = "all"
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Push-Location $RepoRoot

try {
    $Ruff = ".\.venv\Scripts\ruff.exe"
    $Pytest = ".\.venv\Scripts\pytest.exe"

    if ($Target -in @("lint", "all")) {
        Write-Host "=== Running ruff check ===" -ForegroundColor Cyan
        & $Ruff check --no-cache .
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

        Write-Host "=== Running ruff format --check ===" -ForegroundColor Cyan
        & $Ruff format --no-cache --check .
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }

    if ($Target -in @("unit", "all")) {
        Write-Host "=== Running unit tests ===" -ForegroundColor Cyan
        & $Pytest -m "not integration"
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }

    if ($Target -in @("integration", "all")) {
        Write-Host "=== Running integration tests ===" -ForegroundColor Cyan
        & $Pytest -m integration
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
}
finally {
    Pop-Location
}
