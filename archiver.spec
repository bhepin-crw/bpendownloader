# -*- mode: python ; coding: utf-8 -*-
"""Build config for the XenForo Thread Archiver (single-file EXE).

Only build/packaging is configured here - the application code in archiver.py
is untouched. The payload is trimmed here:
  - no duplicate --add-binary copies of the Qt6 DLLs (the PyQt6 hook already
    collects them under PyQt6\Qt6\bin\)
  - Chromium *debug* .pak resources (devtools debug data, never used at runtime)
  - Chromium locale .pak files except en-US
  - Qt6Quick3D*.dll (used only by Qt Quick 3D, not by QtWebEngine)
"""
import os

EXACT_EXCLUDES = {
    'qtwebengine_devtools_resources.debug.pak',
    'qtwebengine_resources.debug.pak',
    'qtwebengine_resources_100p.debug.pak',
    'qtwebengine_resources_200p.debug.pak',
}


def _keep(entry):
    name = entry[0]
    base = os.path.basename(name)
    if base in EXACT_EXCLUDES:
        return False
    if base.startswith('Qt6Quick3D') and base.lower().endswith('.dll'):
        return False
    if 'qtwebengine_locales' in name and base != 'en-US.pak':
        return False
    return True


a = Analysis(
    ['archiver.py'],
    pathex=[os.path.abspath(SPECPATH)],
    binaries=[],
    datas=[],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)

a.binaries = TOC([e for e in a.binaries if _keep(e)])

pyz = PYZ(a.pure, a.zipped_data)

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
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
