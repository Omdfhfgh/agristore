# Install the built AgriStore installer on the runner and check what a customer gets.
#
# Called by build_scripts/build_ci.ps1 after the installer is compiled. It runs the
# setup silently, checks the program, the desktop and Start-menu shortcuts and their
# icons, runs the installed copy's own self-test, then uninstalls and checks that the
# customer's data survived. Icon captures are best effort; a broken install or a
# missing database is reported as a problem and fails the build.

$ErrorActionPreference = "Stop"

$problems = @()
function Note($message) { Write-Host "  $message" }
function Problem($message) { Write-Warning "  $message"; $script:problems += $message }

Add-Type -AssemblyName System.Drawing

function Save-IconOf($targetPath, $outPath) {
    if (-not (Test-Path $targetPath)) { return $false }
    try {
        $icon = [System.Drawing.Icon]::ExtractAssociatedIcon($targetPath)
        if ($null -eq $icon) { return $false }
        $bitmap = $icon.ToBitmap()
        $bitmap.Save($outPath, [System.Drawing.Imaging.ImageFormat]::Png)
        $bitmap.Dispose()
        $icon.Dispose()
        return $true
    } catch {
        return $false
    }
}

$installer = Get-ChildItem "release\*.exe" | Select-Object -First 1
if (-not $installer) { throw "no installer in release\" }

Write-Host "=== Installing silently: $($installer.Name)"
$setup = Start-Process -FilePath $installer.FullName -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-" -PassThru -Wait
if ($setup.ExitCode -ne 0) { throw "the installer exited with code $($setup.ExitCode)" }

$appDir = Join-Path $env:LOCALAPPDATA "Programs\AgriStore"
$installedExe = Join-Path $appDir "AgriStore.exe"
if (Test-Path $installedExe) {
    Note "installed to $installedExe"
} else {
    Problem "the installer did not create $installedExe"
}

Write-Host "=== Desktop and Start-menu shortcuts"
$desktop = [Environment]::GetFolderPath("Desktop")
$deskLink = Get-ChildItem -Path $desktop -Filter *.lnk -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -like "*المتجر*" } | Select-Object -First 1
$startMenuRoot = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"
$menuLink = Get-ChildItem -Path $startMenuRoot -Filter *.lnk -Recurse -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -like "*المتجر*" } | Select-Object -First 1

if ($deskLink) {
    Note "desktop shortcut: $($deskLink.Name)"
    if (Save-IconOf $deskLink.FullName "icon-desktop.png") { Note "  icon captured to icon-desktop.png" }
} else {
    Problem "no desktop shortcut was created"
}

if ($menuLink) {
    Note "start menu shortcut: $($menuLink.Name)"
    if (Save-IconOf $menuLink.FullName "icon-startmenu.png") { Note "  icon captured to icon-startmenu.png" }
} else {
    Problem "no Start-menu shortcut was created"
}

if (Test-Path $installedExe) {
    if (Save-IconOf $installedExe "icon-exe.png") { Note "installed exe icon captured to icon-exe.png" }
}

Write-Host "=== Running the installed copy's own self-test"
$dbPath = Join-Path $env:LOCALAPPDATA "AgriStore\data\agristore.db"
New-Item -ItemType Directory -Force -Path (Split-Path $dbPath) | Out-Null
$env:AGRISTORE_SELF_TEST_OUT = Join-Path $env:RUNNER_TEMP "a4-installed"
$env:AGRISTORE_DB_PATH = $dbPath
if (Test-Path $installedExe) {
    $run = Start-Process -FilePath $installedExe -ArgumentList "--self-test" -PassThru -Wait
    if ($run.ExitCode -eq 0) {
        Note "the installed copy rendered its A4 invoice and reported every icon check"
        Get-Content (Join-Path $env:AGRISTORE_SELF_TEST_OUT "self-test.json") -Encoding UTF8
    } else {
        Problem "the installed copy failed --self-test with code $($run.ExitCode)"
    }
}
Remove-Item Env:\AGRISTORE_DB_PATH -ErrorAction SilentlyContinue

Write-Host "=== Uninstalling and checking that the customer's data stayed"
$uninstaller = Join-Path $appDir "unins000.exe"
if (Test-Path $uninstaller) {
    $un = Start-Process -FilePath $uninstaller -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART" -PassThru -Wait
    Start-Sleep -Seconds 5
    if (Test-Path $installedExe) { Problem "the uninstaller left the program behind" } else { Note "program files removed" }
    if (Test-Path $dbPath) { Note "the database survived the uninstall: $dbPath" } else { Problem "the uninstaller deleted the customer database" }
} else {
    Problem "no uninstaller was registered in $appDir"
}

if ($problems.Count -gt 0) {
    Write-Warning ("installer verification found " + $problems.Count + " problem(s)")
    foreach ($p in $problems) { Write-Warning "  - $p" }
    exit 1
}
Write-Host "=== installer verification passed"
exit 0
