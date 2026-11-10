# Copy core contract fixtures into the mobile repo.
# Usage:
#   .\scripts\sync_contract_fixtures.ps1
#   .\scripts\sync_contract_fixtures.ps1 -CoreDir "C:\path\nadara_core" -MobileDir "C:\path\nadara_mobile"

param(
    [string]$CoreDir = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path,
    [string]$MobileDir = (Resolve-Path (Join-Path $CoreDir "..\nadara_mobile")).Path
)

$src = Join-Path $CoreDir "tests\fixtures\contract"
$dst = Join-Path $MobileDir "test\fixtures\contract"

if (-not (Test-Path $src)) {
    Write-Error "Source missing: $src - run scripts/regen_contract_fixtures first."
    exit 1
}

New-Item -ItemType Directory -Force -Path $dst | Out-Null

$changed = New-Object System.Collections.Generic.List[string]
Get-ChildItem -Path $src -Filter "*.json" | ForEach-Object {
    $target = Join-Path $dst $_.Name
    $srcHash = (Get-FileHash $_.FullName -Algorithm SHA256).Hash
    $dstHash = $null
    if (Test-Path $target) {
        $dstHash = (Get-FileHash $target -Algorithm SHA256).Hash
    }
    if ($srcHash -ne $dstHash) {
        Copy-Item -Force $_.FullName $target
        [void]$changed.Add($_.Name)
        Write-Host ("UPDATED " + $_.Name)
    } else {
        Write-Host ("unchanged " + $_.Name)
    }
}

Write-Host ""
Write-Host ("Source: " + $src)
Write-Host ("Dest:   " + $dst)
Write-Host ("Changed (" + $changed.Count + "): " + ($changed -join ", "))
