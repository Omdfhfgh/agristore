# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller build definition for AgriStore (المخزن).

Build from the repository root:

    python -m PyInstaller --noconfirm --clean AgriStore.spec

Every path is resolved from the location of this file, so the build works from
any checkout, including one whose path has spaces or Arabic characters, and on
the Windows GitHub runner. The previous version of this file hard-wired
D:\\AgriStore, which only ever built on one PC.
"""
import os

ROOT = os.path.abspath(SPECPATH)

# ---------------------------------------------------------------------------
# Data files the app reads at runtime from sys._MEIPASS
# ---------------------------------------------------------------------------
datas = [
    (os.path.join(ROOT, "assets"), "assets"),
    (os.path.join(ROOT, "templates"), "templates"),
]

_schema_dir = os.path.join(ROOT, "database")
if os.path.isdir(_schema_dir):
    for _name in sorted(os.listdir(_schema_dir)):
        if _name.lower().endswith(".sql"):
            datas.append((os.path.join(_schema_dir, _name), "database"))

# ---------------------------------------------------------------------------
# Imports PyInstaller cannot see statically (dynamic imports inside the app).
# The QtWebEngine modules are what make the A4 invoice print exactly like the
# HTML template; without them the app silently falls back to a plain
# QTextDocument layout that runs to two pages.
# ---------------------------------------------------------------------------
hiddenimports = [
    "secrets",
    "hmac",
    "hashlib",
    "sqlite3",
    "PySide6.QtNetwork",
    "PySide6.QtPdf",
    "PySide6.QtPrintSupport",
    "PySide6.QtSvg",
    "PySide6.QtWebChannel",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "services",
    "services.reset_service",
    "services.invoice_render_service",
    "services.app_auth_service",
    "ui.dialogs.invoice_viewer_dialog",
    "ui.dialogs.statement_dialogs",
    "ui.dialogs.app_password_dialogs",
]

# The developer signing tool must never reach a customer build.
excludes = [
    "developer_license_tool",
    "developer_license_tool.keygen",
    "developer_license_tool.license_generator",
    "developer_license_tool.dev_tool_gui",
    "tests",
    "unittest",
    "numpy",
    "PIL",
    "pygame",
    "psutil",
    "matplotlib",
    "pandas",
    "scipy",
]

a = Analysis(
    [os.path.join(ROOT, "app", "main.py")],
    pathex=[ROOT],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

_version_file = os.environ.get("AGRISTORE_VERSION_FILE", "").strip()

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="AgriStore",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=os.path.join(ROOT, "assets", "app_icon.ico"),
    version=_version_file if os.path.exists(_version_file) else None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="AgriStore",
)
