# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['C:/Users/Carlo/.local/share/opencode/worktree/e91a32/clever-falcon/xenoforo-archiver/archiver.py'],
    pathex=[],
    binaries=[('C:/Users/Carlo/AppData/Local/Programs/Python/Python311/Lib/site-packages/PyQt6/Qt6/bin/QtWebEngineProcess.exe', 'Qt6/bin'), ('C:/Users/Carlo/AppData/Local/Programs/Python/Python311/Lib/site-packages/PyQt6/Qt6/bin/Qt6Widgets.dll', 'Qt6/bin'), ('C:/Users/Carlo/AppData/Local/Programs/Python/Python311/Lib/site-packages/PyQt6/Qt6/bin/Qt6WebEngineCore.dll', 'Qt6/bin'), ('C:/Users/Carlo/AppData/Local/Programs/Python/Python311/Lib/site-packages/PyQt6/Qt6/bin/Qt6WebEngineWidgets.dll', 'Qt6/bin'), ('C:/Users/Carlo/AppData/Local/Programs/Python/Python311/Lib/site-packages/PyQt6/Qt6/bin/Qt6Quick.dll', 'Qt6/bin'), ('C:/Users/Carlo/AppData/Local/Programs/Python/Python311/Lib/site-packages/PyQt6/Qt6/bin/Qt6QuickWidgets.dll', 'Qt6/bin')],
    datas=[],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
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
    name='xenoforo-thread-archiver',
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
)
