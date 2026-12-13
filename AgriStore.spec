# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['D:\\AgriStore\\app\\main.py'],
    pathex=['D:\\AgriStore'],
    binaries=[],
    datas=[('D:\\AgriStore\\assets', 'assets'), ('D:\\AgriStore\\database\\schema.sql', 'database'), ('D:\\AgriStore\\templates', 'templates')],
    hiddenimports=['secrets', 'hmac', 'hashlib', 'sqlite3', 'PySide6.QtPrintSupport', 'PySide6.QtWebEngineWidgets', 'services', 'services.reset_service', 'services.invoice_render_service', 'services.app_auth_service', 'ui.dialogs.invoice_viewer_dialog', 'ui.dialogs.statement_dialogs', 'ui.dialogs.app_password_dialogs'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['developer_license_tool', 'developer_license_tool.keygen', 'developer_license_tool.license_generator', 'developer_license_tool.dev_tool_gui', 'tests', 'unittest', 'numpy', 'PIL', 'pygame', 'psutil', 'matplotlib', 'pandas', 'scipy'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='AgriStore',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['D:\\AgriStore\\assets\\app_icon.ico'],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='AgriStore',
)
