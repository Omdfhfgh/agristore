# Build AgriStore (المخزن) and publish the Windows installer.
#
# Called by .github/workflows/build-windows.yml on a windows-latest runner.
# Every step that has to succeed throws, so a broken build never publishes.
#
# Inputs come from the environment:
#   VERSION_INPUT   version typed when the workflow was started manually
#   PUBLISH_INPUT   "true"/"false" from the manual run
#   GH_TOKEN        provided by the workflow for gh release
# A tag push (v1.0.0) takes the version from the tag and always publishes.

$ErrorActionPreference = "Stop"

$repo = $env:GITHUB_REPOSITORY
if ($env:GITHUB_REF_TYPE -eq "tag") {
    $version = $env:GITHUB_REF_NAME.TrimStart("v")
    $publish = "true"
} else {
    $version = "$env:VERSION_INPUT".Trim()
    $publish = "$env:PUBLISH_INPUT".Trim()
    if (-not $version) { $version = "1.0.0" }
}
if ($version -notmatch '^\d+\.\d+\.\d+([-+.][0-9A-Za-z.-]+)?$') {
    throw "Version '$version' is not a valid version string (expected something like 1.0.0)."
}
$tag = "v$version"
Write-Host "=== AgriStore $version (tag $tag, publish release: $publish)"

Write-Host "=== Installing the pinned dependencies"
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "pip install -r requirements.txt failed" }
python -m pip freeze

Write-Host "=== Checking the A4 invoice render on the source tree"
$env:AGRISTORE_SELF_TEST_OUT = Join-Path $env:RUNNER_TEMP "a4-source"
$env:AGRISTORE_DB_PATH = Join-Path $env:RUNNER_TEMP "source-data\agristore.db"
New-Item -ItemType Directory -Force -Path (Split-Path $env:AGRISTORE_DB_PATH) | Out-Null
python agristore_self_test.py --source-only
if ($LASTEXITCODE -ne 0) { throw "The A4 invoice render check failed on the source tree" }

Write-Host "=== Building dist\AgriStore with PyInstaller"
python -m PyInstaller --noconfirm --clean AgriStore.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }
if (-not (Test-Path "dist\AgriStore\AgriStore.exe")) { throw "PyInstaller produced no dist\AgriStore\AgriStore.exe" }
Get-ChildItem dist\AgriStore | Select-Object Name, Length | Format-Table -AutoSize

Write-Host "=== Checking that QtWebEngine is inside the bundle"
$required = @(
    "QtWebEngineProcess.exe",
    "qtwebengine_resources.pak",
    "qtwebengine_resources_100p.pak",
    "qtwebengine_resources_200p.pak",
    "icudtl.dat",
    "Qt6WebEngineCore.dll",
    "Qt6Pdf.dll"
)
$missing = @()
foreach ($name in $required) {
    $hit = Get-ChildItem -Path "dist\AgriStore" -Recurse -Filter $name -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $hit) { $missing += $name } else { Write-Host ("  found {0} -> {1}" -f $name, $hit.FullName) }
}
if (-not (Get-ChildItem -Path "dist\AgriStore" -Recurse -Directory -Filter "qtwebengine_locales" -ErrorAction SilentlyContinue)) {
    $missing += "qtwebengine_locales\"
}
if ($missing.Count -gt 0) { throw ("The bundle is missing QtWebEngine files: " + ($missing -join ", ")) }

Write-Host "=== Running the frozen app from a path with spaces and Arabic letters"
$target = Join-Path $env:RUNNER_TEMP "اختبار المسار\المخزن الإصدار 1"
New-Item -ItemType Directory -Force -Path $target | Out-Null
Copy-Item -Path "dist\AgriStore\*" -Destination $target -Recurse -Force
$exe = Join-Path $target "AgriStore.exe"

$frozenOut = Join-Path $env:RUNNER_TEMP "a4-frozen"
New-Item -ItemType Directory -Force -Path $frozenOut | Out-Null
$env:AGRISTORE_SELF_TEST_OUT = $frozenOut
$env:AGRISTORE_DB_PATH = Join-Path $env:RUNNER_TEMP "frozen-data\agristore.db"
New-Item -ItemType Directory -Force -Path (Split-Path $env:AGRISTORE_DB_PATH) | Out-Null
$proc = Start-Process -FilePath $exe -ArgumentList "--self-test" -PassThru -Wait
if ($proc.ExitCode -ne 0) { throw "AgriStore.exe --self-test exited with code $($proc.ExitCode)" }
$resultFile = Join-Path $frozenOut "self-test.json"
if (-not (Test-Path $resultFile)) { throw "The frozen self-test wrote no result file" }
Get-Content $resultFile -Encoding UTF8
$preview = Join-Path $frozenOut "invoice-a4.png"
if (-not (Test-Path $preview)) { throw "The frozen self-test produced no A4 preview image" }
Copy-Item $preview "a4-preview.png" -Force

Write-Host "=== Checking that the activation window opens from that path"
$proc = Start-Process -FilePath $exe -PassThru
$deadline = (Get-Date).AddSeconds(120)
$title = ""
while ((Get-Date) -lt $deadline) {
    Start-Sleep -Seconds 3
    $proc.Refresh()
    if ($proc.HasExited) { throw "The app exited on its own with code $($proc.ExitCode)" }
    if ($proc.MainWindowHandle -ne 0) { $title = $proc.MainWindowTitle; break }
}
if ($title) {
    Write-Host "  activation window opened with title: '$title'"
} else {
    # A hosted runner has no interactive desktop, so the handle can stay 0 while
    # the app runs normally. Staying alive for the whole wait is the pass condition.
    Write-Warning "No window handle appeared, but the app stayed alive for 120 seconds"
}
Stop-Process -Id $proc.Id -Force

Write-Host "=== Building the installer with Inno Setup"
$iscc = "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
if (-not (Test-Path $iscc)) {
    choco install innosetup --no-progress -y
}
if (-not (Test-Path $iscc)) { throw "ISCC.exe is not available after installing Inno Setup" }
& $iscc "/DAppVersion=$version" "installer\AgriStore.iss"
if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed with exit code $LASTEXITCODE" }
$installer = Get-ChildItem "release\*.exe" | Select-Object -First 1
if (-not $installer) { throw "No installer was produced in release\" }
Write-Host ("  installer: {0} ({1:N1} MB)" -f $installer.FullName, ($installer.Length / 1MB))

if ($publish -eq "true") {
    Write-Host "=== Publishing the GitHub release $tag"
    gh release view $tag --repo $repo *> $null
    if ($LASTEXITCODE -ne 0) {
        gh release create $tag --repo $repo --title "AgriStore $version" --notes "Windows installer for AgriStore (المخزن) $version. Run the setup file, then activate the copy on each PC with its license file."
        if ($LASTEXITCODE -ne 0) { throw "gh release create failed" }
    }
    gh release upload $tag $installer.FullName --repo $repo --clobber
    if ($LASTEXITCODE -ne 0) { throw "gh release upload failed" }
    Write-Host "Download: https://github.com/$repo/releases/download/$tag/$($installer.Name)"
} else {
    Write-Host "=== Release publishing skipped (publish_release was false)"
}
