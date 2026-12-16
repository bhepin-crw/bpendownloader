# -*- mode: python ; coding: utf-8 -*-
"""Frozen-build probe for the trimmed payload (custom QtWebEngine hooks).

Console mode; exercises the real window and the embedded WebEngine view so a
missing DLL or a stripped resource shows up immediately.
"""
import os

a = Analysis(
    ['frozen_probe.py'],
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
    a.binaries,
    a.datas,
    [],
    name='xfprobe',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
