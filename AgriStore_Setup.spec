# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['D:\\AgriStore\\build_scripts\\installer_wizard.py'],
    pathex=[],
    binaries=[],
    datas=[('D:\\AgriStore\\build_scripts\\AgriStore_Payload.zip', '.')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['developer_license_tool', 'developer_license_tool.keygen', 'developer_license_tool.license_generator', 'developer_license_tool.dev_tool_gui', 'tests', 'unittest', 'numpy', 'PIL', 'pygame', 'psutil', 'matplotlib', 'pandas', 'scipy', 'openpyxl', 'cryptography'],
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
    name='AgriStore_Setup',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['D:\\AgriStore\\assets\\app_icon.ico'],
)
