# Bluepencil's XenForo Downloader

Archives a whole XenForo thread into one standalone `.htm` file — or a single PDF / EPUB.
No install, no separate browser, no driver: the Chrome engine is **embedded inside the app window**,
so Cloudflare challenges are solved right there and the session cookie lives in the real browser context.

## Two builds, one source

| Build | Window theme | Splash |
| --- | --- | --- |
| `xenoforo-thread-archiver.exe` | Royale Energy Blue | `splash_blue.png` |
| `xenoforo-thread-sequential-downloader.exe` | Green (XP beige body) | `splash_green.png` |

Heading, colours and title switch at runtime on the executable name. The only build-time difference is
the embedded splash PNG, selected with the `XFA_SPLASH` environment variable in the spec.

## Use

1. Paste a thread URL, press **[OPEN]**.
2. If Cloudflare / CAPTCHA appears, solve it in the embedded view.
3. Pick **Include** — `ALL` or `Threadmarks only` — and **Save as** — `HTML`, `PDF` or `EPUB` (one at a time).
4. Press **[ARCHIVE]**. Pages are captured one at a time at human pace, then repacked into one file.

Output keeps posts, authors, dates, post IDs, images and BBCode-rendered HTML; it strips nav, header,
footer, ads, scripts, styles, iframes and signatures. The archive ships with a sticky toolbar
(threadmark filters, font and size selectors, dark/light toggle) and working spoilers and expandable quotes.

## Notes

- Reads XenForo's page navigator for the page count; Cloudflare false positives are re-grabbed.
- Behaves as a guest browser — login-walled forums stay closed.
- PDF export prints A4 with 12 mm margins through a `@media print` stylesheet (toolbar hidden, spoilers and quotes expanded).
- EPUB export writes EPUB3 with 40 posts per section, `mimetype` stored first, and bundles images under a size cap.

## Build

Requires Python 3.11 with `PyQt6`, `PyQt6-WebEngine`, `beautifulsoup4`, `Pillow` and `pyinstaller`.

```powershell
python make_splash.py                        # writes splash_blue.png and splash_green.png

$env:XFA_SPLASH='splash_blue.png'
pyinstaller --clean --noconfirm --distpath "$PWD\dist" --workpath "$PWD\build" "$PWD\archiver-trimmed.spec"
Copy-Item "$PWD\dist\xenoforo-thread-archiver-trimmed.exe" "$PWD\build_blue.exe" -Force

$env:XFA_SPLASH='splash_green.png'
pyinstaller --clean --noconfirm --distpath "$PWD\dist" --workpath "$PWD\build" "$PWD\archiver-trimmed.spec"
Copy-Item "$PWD\dist\xenoforo-thread-archiver-trimmed.exe" "$PWD\build_green.exe" -Force
```

`Build complete!` followed by exit code 1 is PyInstaller's normal onefile cleanup, not a failure.

## Checks

```powershell
python guards_check.py    # archive structure, export formats, print CSS, EPUB layout, filename rules
python ui_check.py        # window/theme/browser geometry
python bbcode_check.py    # spoilers, quotes, code blocks, image preservation
```

## Files

- `archiver.py` — the whole app (PyQt6 window, embedded `QWebEngineView`, capture loop, HTML/PDF/EPUB writers)
- `archiver-trimmed.spec` — production PyInstaller spec
- `make_splash.py` — generates the two splash PNGs at build time
- `guards_check.py`, `ui_check.py`, `bbcode_check.py`, `layout_check.py`, `frozen_probe.py` — test harnesses
- `splash_check.ps1`, `theme_shot.ps1`, `measure_startup.ps1` — launch, splash and theme measurement
- `archiver.spec`, `xenoforo-thread-archiver.spec`, `xfprobe.spec`, `xfprobe-trim.spec` — earlier/experimental specs
