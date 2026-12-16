# -*- mode: python ; coding: utf-8 -*-
"""Frozen-build probe: same trimmed payload as archiver.spec, but console mode
and it exercises the embedded WebEngine view (catches missing DLLs)."""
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
    ['frozen_probe.py'],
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
