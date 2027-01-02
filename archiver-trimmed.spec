# -*- mode: python ; coding: utf-8 -*-
"""Build config for the trimmed XenForo Thread Archiver (one-folder payload).

The payload is wrapped into one distributable EXE by build_wrapper.py, which
extracts this folder once to LocalAppData and reuses it on later runs.
"""
import os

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

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='xenoforo-thread-archiver',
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

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name='xenoforo-thread-archiver',
)
