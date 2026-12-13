# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller build for the AgriStore licence tool (developer side).

    python -m PyInstaller --noconfirm --clean AgriStoreLicenseTool.spec

Produces one double-clickable dist\\AgriStoreLicenseTool.exe. No signing key is
embedded: the tool looks for one on the machine and can create it on first run.
The customer application modules are excluded so the tool stays small and can
never ship a business screen.
"""
import os

ROOT = os.path.abspath(SPECPATH)

a = Analysis(
    [os.path.join(ROOT, "developer_license_tool", "dev_tool_gui.py")],
    pathex=[ROOT],
    binaries=[],
    datas=[(os.path.join(ROOT, "assets"), "assets")],
    hiddenimports=[
        "PySide6.QtPrintSupport",
        "developer_license_tool.key_store",
        "developer_license_tool.key_setup_dialog",
        "developer_license_tool.license_generator",
        "developer_license_tool.keygen",
        "developer_license_tool.self_check",
        "licensing.public_key",
        "licensing.license_verifier",
        "licensing.fingerprint",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "app",
        "ui",
        "services",
        "database",
        "utils",
        "tests",
        "unittest",
        "numpy",
        "PIL",
        "pygame",
        "psutil",
        "matplotlib",
        "pandas",
        "scipy",
        "openpyxl",
        "jinja2",
    ],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="AgriStoreLicenseTool",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=os.path.join(ROOT, "assets", "app_icon.ico"),
)
