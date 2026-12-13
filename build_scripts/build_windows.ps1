# Build AgriStore and its installer on a Windows PC.
#
#   powershell -ExecutionPolicy Bypass -File build_scripts\build_windows.ps1 -Version 1.0.0
#
# This is the same sequence the GitHub workflow runs. It needs Python 3.12 x64
# on PATH and Inno Setup 6 installed (ISCC.exe).

param(
    [string]$Version = "1.0.0",
    [switch]$SkipTests,
    [string]$Python = "python"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Push-Location $root
try {
    Write-Host "Installing pinned dependencies"
    & $Python -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw "pip install failed" }

    if (-not $SkipTests) {
        Write-Host "Checking the A4 invoice render"
        $env:AGRISTORE_SELF_TEST_OUT = Join-Path $root "build\self-test"
        & $Python agristore_self_test.py --source-only
        if ($LASTEXITCODE -ne 0) { throw "A4 render check failed" }
    }

    Write-Host "Building dist\AgriStore with PyInstaller"
    & $Python -m PyInstaller --noconfirm --clean AgriStore.spec
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

    $iscc = "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
    if (-not (Test-Path $iscc)) { throw "Inno Setup 6 is not installed ($iscc)" }

    Write-Host "Building the installer"
    & $iscc "/DAppVersion=$Version" "installer\AgriStore.iss"
    if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed" }

    Get-ChildItem "release\*.exe" | ForEach-Object {
        Write-Host ("Installer: {0}" -f $_.FullName)
    }
}
finally {
    Pop-Location
}
