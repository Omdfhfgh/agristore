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

function Get-IconArgbBitmap($icon) {
    # Flatten to 32bpp ARGB so two icons can be compared pixel by pixel.
    $source = $icon.ToBitmap()
    $copy = New-Object System.Drawing.Bitmap($source.Width, $source.Height, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
    $gfx = [System.Drawing.Graphics]::FromImage($copy)
    $gfx.DrawImage($source, 0, 0, $source.Width, $source.Height)
    $gfx.Dispose()
    $source.Dispose()
    return $copy
}

function Get-ArtworkMismatch($target, $reference) {
    # Share of the reference icon's visible pixels whose colour is off by more than
    # 16/255. Transparent reference pixels are skipped, so corners cannot skew it.
    $width = [Math]::Min($target.Width, $reference.Width)
    $height = [Math]::Min($target.Height, $reference.Height)
    $visible = 0
    $different = 0
    for ($y = 0; $y -lt $height; $y++) {
        for ($x = 0; $x -lt $width; $x++) {
            $referencePixel = $reference.GetPixel($x, $y)
            if ($referencePixel.A -le 32) { continue }
            $visible++
            $targetPixel = $target.GetPixel($x, $y)
            $red = [Math]::Abs($targetPixel.R - $referencePixel.R)
            $green = [Math]::Abs($targetPixel.G - $referencePixel.G)
            $blue = [Math]::Abs($targetPixel.B - $referencePixel.B)
            $delta = [Math]::Max([Math]::Max($red, $green), $blue)
            if ($delta -gt 16) { $different++ }
        }
    }
    if ($visible -eq 0) { return 1.0 }
    return $different / [double]$visible
}

function Assert-ShortcutUsesInstalledIcon($lnkPath, $expectedExe, $label) {
    # A .lnk does not carry its own picture: it names an icon file, or borrows the
    # target's icon. Pixel-comparing a shortcut's extracted icon therefore compares
    # Windows' shortcut arrow overlay as much as the artwork, which made this check
    # fail on a runner image change while the icon itself was right. What matters is
    # where the icon comes from, so assert that instead: the shortcut must point at
    # the installed exe (whose icon the check above already proves), at the shipped
    # .ico, or at nothing (Windows then uses the target's icon).
    if (-not (Test-Path $lnkPath)) { Problem "$label is missing: $lnkPath"; return }
    try {
        $shell = New-Object -ComObject WScript.Shell
        $link = $shell.CreateShortcut($lnkPath)
        $targetPath = "$($link.TargetPath)"
        $iconLocation = "$($link.IconLocation)"
        $iconFile = (($iconLocation -split ",")[0]).Trim()
        if (-not (Test-Path $targetPath)) {
            Problem ("{0} points at a target that is not installed: {1}" -f $label, $targetPath)
            return
        }
        if ([string]::IsNullOrWhiteSpace($iconFile)) {
            Note ("{0} borrows the icon of {1}" -f $label, (Split-Path $targetPath -Leaf))
            return
        }
        if ($iconFile -ieq $expectedExe) {
            Note ("{0} uses the installed exe icon" -f $label)
            return
        }
        if (Test-Path $iconFile) {
            $reference = Join-Path (Split-Path $PSScriptRoot -Parent) "assets\app_icon.ico"
            Assert-IconMatches $iconFile $reference "$label icon file"
            return
        }
        Problem ("{0} points at an icon that is not on the machine: {1}" -f $label, $iconFile)
    } catch {
        Problem ("{0} could not be read: {1}" -f $label, $_.Exception.Message)
    }
}

function Assert-IconMatches($iconSourcePath, $referenceIcoPath, $label) {
    # Reads the icon a customer would actually see for $iconSourcePath and compares it
    # to assets/app_icon.ico. The closest entry of the .ico is the baseline, so a build
    # that ships a default or stale icon fails instead of only looking wrong in a shot.
    if (-not (Test-Path $iconSourcePath)) { Problem "$label is missing: $iconSourcePath"; return }
    if (-not (Test-Path $referenceIcoPath)) { Problem "the reference icon is missing: $referenceIcoPath"; return }
    try {
        $extracted = [System.Drawing.Icon]::ExtractAssociatedIcon($iconSourcePath)
        if ($null -eq $extracted) { Problem "$label carries no icon at all"; return }
        $target = Get-IconArgbBitmap $extracted
        $extracted.Dispose()
        $bestShare = 1.0
        $bestEntry = 0
        foreach ($entry in @(16, 24, 32, 48, 64, 128, 256)) {
            $referenceIcon = $null
            try {
                $referenceIcon = New-Object System.Drawing.Icon($referenceIcoPath, $entry, $entry)
            } catch {
                $referenceIcon = $null
            }
            if ($null -eq $referenceIcon) { continue }
            $reference = Get-IconArgbBitmap $referenceIcon
            $referenceIcon.Dispose()
            if ($reference.Width -ne $target.Width -or $reference.Height -ne $target.Height) {
                $scaled = New-Object System.Drawing.Bitmap($target.Width, $target.Height, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
                $gfx = [System.Drawing.Graphics]::FromImage($scaled)
                $gfx.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
                $gfx.DrawImage($reference, 0, 0, $target.Width, $target.Height)
                $gfx.Dispose()
                $reference.Dispose()
                $reference = $scaled
            }
            $share = Get-ArtworkMismatch $target $reference
            $reference.Dispose()
            if ($share -lt $bestShare) { $bestShare = $share; $bestEntry = $entry }
        }
        $target.Dispose()
        $percent = [Math]::Round($bestShare * 100, 2)
        if ($bestShare -le 0.03) {
            Note ("{0} icon is assets/app_icon.ico (closest entry {1}px, {2}% of its pixels differ)" -f $label, $bestEntry, $percent)
        } else {
            Problem ("{0} icon is not assets/app_icon.ico (closest entry {1}px, {2}% of its pixels differ)" -f $label, $bestEntry, $percent)
        }
    } catch {
        Problem ("{0} icon could not be compared: {1}" -f $label, $_.Exception.Message)
    }
}

$installer = Get-ChildItem "release\*.exe" | Select-Object -First 1
if (-not $installer) { throw "no installer in release\" }

function Save-WindowShot($windowHandle, $outPath) {
    if ($windowHandle -eq 0) { return $false }
    try {
        if (-not ("WinShot" -as [type])) {
            Add-Type @"
using System;
using System.Runtime.InteropServices;
public class WinShot {
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr hwnd, IntPtr hdcBlt, uint nFlags);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT lpRect);
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
}
"@
        }
        $rect = New-Object WinShot+RECT
        [void][WinShot]::GetWindowRect($windowHandle, [ref]$rect)
        $w = [Math]::Max(1, $rect.Right - $rect.Left)
        $h = [Math]::Max(1, $rect.Bottom - $rect.Top)
        $bitmap = New-Object System.Drawing.Bitmap($w, $h)
        $graphics = [System.Drawing.Graphics]::FromImage($bitmap)
        $hdc = $graphics.GetHdc()
        $ok = [WinShot]::PrintWindow($windowHandle, $hdc, 2)
        $graphics.ReleaseHdc($hdc)
        $graphics.Dispose()
        $bitmap.Save($outPath, [System.Drawing.Imaging.ImageFormat]::Png)
        $bitmap.Dispose()
        return $ok
    } catch {
        Write-Warning "  window capture failed: $($_.Exception.Message)"
        return $false
    }
}

Write-Host "=== Capturing the installer's first screen"
try {
    $wizard = Start-Process -FilePath $installer.FullName -PassThru
    $deadline = (Get-Date).AddSeconds(60)
    while ((Get-Date) -lt $deadline) {
        Start-Sleep -Seconds 2
        $wizard.Refresh()
        if ($wizard.HasExited) { break }
        if ($wizard.MainWindowHandle -ne 0) { break }
    }
    if (-not $wizard.HasExited -and $wizard.MainWindowHandle -ne 0) {
        Note ("installer window title: '" + $wizard.MainWindowTitle + "'")
        if (Save-WindowShot $wizard.MainWindowHandle "installer-first-screen.png") {
            Note "installer first screen captured to installer-first-screen.png"
        }
    } else {
        Write-Warning "  the installer wizard did not show a window to capture"
    }
    if (-not $wizard.HasExited) { Stop-Process -Id $wizard.Id -Force }
} catch {
    Write-Warning "  installer screen capture skipped: $($_.Exception.Message)"
}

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

Write-Host "=== Checking that the shipped icons are the real ones"
# The exe icon is what Windows shows in the taskbar, in Alt-Tab and on any shortcut
# that borrows it, so it is asserted here rather than only captured. A mismatch fails
# the build.
$referenceIco = Join-Path (Split-Path $PSScriptRoot -Parent) "assets\app_icon.ico"
if (Test-Path $installedExe) { Assert-IconMatches $installedExe $referenceIco "installed exe" }
if ($deskLink) { Assert-ShortcutUsesInstalledIcon $deskLink.FullName $installedExe "desktop shortcut" }
if ($menuLink) { Assert-ShortcutUsesInstalledIcon $menuLink.FullName $installedExe "Start-menu shortcut" }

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
