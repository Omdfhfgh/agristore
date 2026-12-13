# Build AgriStoreLicenseTool.exe and publish it as its own release.
#
# Called by .github/workflows/build-license-tool.yml on a windows-latest runner.
# A tag push (license-tool-v1.0.0) publishes; a manual run can skip publishing.

$ErrorActionPreference = "Stop"

$repo = $env:GITHUB_REPOSITORY
if ($env:GITHUB_REF_TYPE -eq "tag") {
    $tag = $env:GITHUB_REF_NAME
    $version = $tag -replace '^license-tool-v', ''
    $publish = "true"
} else {
    $version = "$env:VERSION_INPUT".Trim()
    if (-not $version) { $version = "1.0.0" }
    $tag = "license-tool-v$version"
    $publish = "$env:PUBLISH_INPUT".Trim()
}
Write-Host "=== AgriStoreLicenseTool $version (tag $tag, publish: $publish)"

Write-Host "=== Installing the pinned dependencies"
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "pip install -r requirements.txt failed" }

Write-Host "=== Checking the tool's key handling on the source tree"
$sourceOut = Join-Path $env:RUNNER_TEMP "license-tool-source-selfcheck.json"
$env:AGRISTORE_SELF_CHECK_OUT = $sourceOut
python developer_license_tool/dev_tool_gui.py --self-check
if ($LASTEXITCODE -ne 0) { throw "source-tree --self-check failed" }
Get-Content $sourceOut -Encoding UTF8

Write-Host "=== Building the one-file executable"
python -m PyInstaller --noconfirm --clean AgriStoreLicenseTool.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }
$exe = "dist\AgriStoreLicenseTool.exe"
if (-not (Test-Path $exe)) { throw "PyInstaller produced no $exe" }
$info = Get-Item $exe
Write-Host ("  {0} ({1:N1} MB)" -f $info.FullName, ($info.Length / 1MB))

Write-Host "=== Running the built exe --self-check with a throw-away APPDATA"
$frozenOut = Join-Path $env:RUNNER_TEMP "license-tool-frozen-selfcheck.json"
$env:AGRISTORE_SELF_CHECK_OUT = $frozenOut
$proc = Start-Process -FilePath (Resolve-Path $exe) -ArgumentList "--self-check" -PassThru -Wait
if ($proc.ExitCode -ne 0) { throw "AgriStoreLicenseTool.exe --self-check exited with code $($proc.ExitCode)" }
if (-not (Test-Path $frozenOut)) { throw "the built exe wrote no self-check result" }
Get-Content $frozenOut -Encoding UTF8
$result = Get-Content $frozenOut -Raw -Encoding UTF8 | ConvertFrom-Json
if (-not $result.ok) { throw "the built exe reported a failed self-check" }

Write-Host "=== Checking that no private key was embedded or left behind"
$found = Get-ChildItem -Path "dist" -Recurse -Include *.pem -ErrorAction SilentlyContinue
if ($found) { throw "a .pem file ended up in dist: $($found.FullName)" }
$appdataKey = Join-Path $env:APPDATA "AgriStore_Developer\keys\developer_private.pem"
if (Test-Path $appdataKey) { throw "a signing key was written to the runner's APPDATA: $appdataKey" }

Copy-Item $exe "AgriStoreLicenseTool.exe" -Force

if ($publish -eq "true") {
    Write-Host "=== Publishing the release $tag"
    gh release view $tag --repo $repo *> $null
    if ($LASTEXITCODE -ne 0) {
        gh release create $tag --repo $repo --title "AgriStore License Tool $version" --notes "Standalone Windows tool for issuing AgriStore license files (أداة إصدار تراخيص المخزن). Double-click it, paste the customer's Device ID, press إنشاء ترخيص, then حفظ ملف الترخيص. It keeps or creates the Ed25519 signing key on your own PC; no key is inside the file."
        if ($LASTEXITCODE -ne 0) { throw "gh release create failed" }
    }
    gh release upload $tag "AgriStoreLicenseTool.exe" --repo $repo --clobber
    if ($LASTEXITCODE -ne 0) { throw "gh release upload failed" }
    Write-Host "Download: https://github.com/$repo/releases/download/$tag/AgriStoreLicenseTool.exe"
} else {
    Write-Host "=== Release publishing skipped"
}
