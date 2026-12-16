# -*- mode: python ; coding: utf-8 -*-
"""Build config for the trimmed XenForo Thread Archiver (single-file EXE).

Application code in archiver.py is untouched. The payload is trimmed by:
  - no duplicate --add-binary copies of the Qt6 DLLs (the PyQt6 hook already
    collects them under PyQt6\Qt6\bin\)
  - custom hook-PyQt6.QtWebEngineCore.py in this directory, which mirrors
    PyInstaller's official hook but drops the Chromium *.debug.pak resources
    and every locale .pak except en-US.pak
"""
import os

from PyInstaller.building.splash import Splash

a = Analysis(
    ['archiver.py'],
    pathex=[os.path.abspath(SPECPATH)],
    binaries=[],
    datas=[],
    hiddenimports=[],
    hookspath=[os.path.abspath(SPECPATH)],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure, a.zipped_data)

splash = Splash(
    os.path.join(SPECPATH, os.environ.get('XFA_SPLASH', 'splash_blue.png')),
    binaries=a.binaries,
    datas=a.datas,
    always_on_top=False,
    minify_script=True,
)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    splash,
    splash.binaries,
    [],
    name='xenoforo-thread-archiver-trimmed',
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
)
