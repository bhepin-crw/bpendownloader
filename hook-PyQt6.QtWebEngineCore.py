"""Custom PyInstaller hook for PyQt6.QtWebEngineCore.

Mirrors PyInstaller's official hook (same collection order and same files) and
then trims the QtWebEngine payload that is never used at runtime:

  * Chromium *debug* .pak resources (devtools debug data)  - 74.8 MB raw
  * Chromium locale .pak files except en-US.pak              - 43.0 MB raw

Kept exactly as PyInstaller collects them: the QtWebEngineProcess helper,
icudtl.dat, qtwebengine_resources*.pak, qtwebengine_devtools_resources.pak and
en-US.pak.
"""
import os

from PyInstaller.utils.hooks.qt import \
    add_qt6_dependencies, pyqt6_library_info

# Ensure PyQt6 is importable before adding info depending on it.
if pyqt6_library_info.version is not None:
    # Qt6 prior to 6.2.2 contains a bug that makes it incompatible with the way
    # PyInstaller collects QtWebEngine shared libraries and resources.
    if pyqt6_library_info.version < [6, 2, 2]:
        raise SystemExit("ERROR: PyInstaller's QtWebEngine support requires Qt6 6.2.2 or later!")

    hiddenimports, binaries, datas = add_qt6_dependencies(__file__)

    # Include helper process executable, translations, and resources.
    webengine_binaries, webengine_datas = pyqt6_library_info.collect_qtwebengine_files()
    binaries += webengine_binaries
    datas += webengine_datas

    def _trim(datas):
        """Expand the collected directories, dropping the unused payload."""
        trimmed = []
        for entry in datas:
            src = entry[0]
            dest = entry[1]
            extra = tuple(entry[2:]) if len(entry) > 2 else ()
            base = os.path.basename(src.rstrip('\\/'))
            if base == 'qtwebengine_locales' and os.path.isdir(src):
                for name in sorted(os.listdir(src)):
                    if name.endswith('.pak') and name != 'en-US.pak':
                        continue
                    trimmed.append((os.path.join(src, name), dest) + extra)
                continue
            if base == 'resources' and os.path.isdir(src):
                for root, _dirs, files in os.walk(src):
                    rel = os.path.relpath(root, src)
                    target = dest if rel == '.' else os.path.join(dest, rel)
                    for name in sorted(files):
                        if name.endswith('.debug.pak'):
                            continue
                        trimmed.append((os.path.join(root, name), target) + extra)
                continue
            trimmed.append((src, dest) + extra)
        return trimmed

    datas = _trim(datas)
