# Run critical-path integration tests before any major deploy.
# Usage (from nadara_core):  .\scripts\run_critical_tests.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..
python -m pytest tests -q --tb=short
if ($LASTEXITCODE -ne 0) {
    Write-Host "CRITICAL TESTS FAILED — do not deploy." -ForegroundColor Red
    exit $LASTEXITCODE
}
Write-Host "CRITICAL TESTS PASSED — safe to proceed with deploy." -ForegroundColor Green
