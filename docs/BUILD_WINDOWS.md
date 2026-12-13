# Building the AgriStore Windows installer

The build runs on GitHub's Windows runner. Nothing has to be installed on your
own PC, and no terminal work is needed: the finished setup file appears as a
download link.

## Start a build

Two ways, both one click or one line:

1. On GitHub: **Actions → "Build Windows installer" → Run workflow**, type the
   version (for example `1.0.0`), leave "Publish the installer as a GitHub
   release asset" ticked, press **Run workflow**. The first build took about five minutes; allow up to fifteen.
2. Push a tag: `git tag v1.0.0 && git push origin v1.0.0`. A tag always
   publishes a release.

## Download the installer

```
https://github.com/Omdfhfgh/agristore/releases/download/v<version>/AgriStore-Setup-<version>.exe
```

For example `v1.0.0` gives
`https://github.com/Omdfhfgh/agristore/releases/download/v1.0.0/AgriStore-Setup-1.0.0.exe`.
The same file is also attached to the workflow run as an artifact, together
with `a4-preview.png` (the invoice the build actually rendered) and the
self-test reports.

## What the workflow does

The workflow itself only sets up Python and calls `build_scripts/build_ci.ps1`,
which holds every step below so the same sequence can be run on a normal PC.

1. Checks out the repository and installs the exact versions pinned in
   `requirements.txt` (Python 3.12 x64).
2. Renders a sales invoice from the source tree and fails the build unless
   QtWebEngine is present and the result is a one-page A4 PDF. This is the check
   that keeps the invoice from silently falling back to the plain layout.
3. Builds `dist\AgriStore` with `AgriStore.spec` (PyInstaller, one folder).
4. Fails the build unless the bundle contains `QtWebEngineProcess.exe`,
   the `qtwebengine_resources*.pak` files, `icudtl.dat`, `Qt6WebEngineCore.dll`
   and the `qtwebengine_locales` folder.
5. Copies the build to a folder whose path has spaces and Arabic letters
   (`…\اختبار المسار\المخزن الإصدار 1`), runs `AgriStore.exe --self-test` there,
   and keeps the invoice PDF and PNG it produced.
6. Launches the same copy normally and fails unless a window appears, which
   proves the frozen app starts from that path.
7. Compiles `installer\AgriStore.iss` with Inno Setup into
   `release\AgriStore-Setup-<version>.exe` and publishes it.

`--self-test` is a build check only: it renders one sample invoice and exits. It
does not open the program, read a license or touch the customer's data.

## What the customer gets

- A single setup file. Per-user by default: no administrator password, installs
  to `%LOCALAPPDATA%\Programs\AgriStore`, with a desktop shortcut, a Start-menu
  shortcut and an entry in Apps & features that uninstalls it.
- No database and no license file inside the installer. On first launch the app
  creates an empty database in `%LOCALAPPDATA%\AgriStore\data\agristore.db`,
  then asks for the license of that PC (see below).
- Uninstalling removes the program only. The database, the backups and the
  license in `%LOCALAPPDATA%\AgriStore\` stay, so an uninstall/reinstall never
  loses the shop's data.

## Licensing per customer

The program will not open any screen without a valid license bound to the PC.
On a fresh install it shows the activation screen with that PC's Device ID
(`AGRI-XXXX-XXXX-XXXX-XXXX`). The customer sends that ID, and a license file is
generated for it with the developer tool (which is never part of the build):
run `developer_license_tool\dev_tool_gui.py` from the source tree, or call
`developer_license_tool.license_generator.create_signed_license(device_fingerprint="AGRI-…", output_path="license.lic")`.

The private signing key stays on the developer machine
(`%APPDATA%\AgriStore_Developer\keys\developer_private.pem`, or
`developer_license_tool\keys\developer_private.pem`). It is not in the
repository and it is not in the workflow.

## Reproducing a build locally

Not required, but if you want to build on your own PC:

```
powershell -ExecutionPolicy Bypass -File build_scripts\build_windows.ps1 -Version 1.0.0
```

It needs Python 3.12 x64 and Inno Setup 6 installed.
