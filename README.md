# Bluepencil's XenForo Downloader

Archives a XenForo thread to one file: HTML, PDF or EPUB.

## Builds

| EXE | Theme | Splash |
| --- | --- | --- |
| `xenoforo-thread-archiver.exe` | Royale Energy Blue | `splash_blue.png` |
| `xenoforo-thread-sequential-downloader.exe` | Green | `splash_green.png` |

Heading, colours and window title switch on the EXE name. `XFA_SPLASH` selects the splash PNG at build time. One instance per machine; a second launch exits.

## Use

1. Paste a thread URL. `[OPEN]`
2. Solve Cloudflare or CAPTCHA in the embedded view if it appears.
3. `Include:` ALL or Threadmarks only. `Save as:` HTML, PDF or EPUB. One format.
4. `[ARCHIVE]`. Pages are captured one at a time, then repacked into one file.

Kept: posts, authors, dates, post IDs, images, BBCode HTML. Dropped: nav, header, footer, ads, scripts, styles, iframes, signatures. The saved page has a sticky toolbar with threadmark filters, font and size, dark/light.

## Behaviour

- Page count comes from `.pageNav`. A suspected Cloudflare page is re-grabbed once before it counts as a failure.
- Guest browser. Login-walled forums stay closed.
- Rate limit pages back off 30/60/120 s, honour "try again in N", then pause for `[RESUME]`. Other bad pages back off 5/15/30 s. A load that fails twice stops the run and keeps captured pages.
- Inter-page pause is 1.5–2.5 s, doubled for the five pages after a rate limit.
- PDF: A4, 12 mm margins. Print stylesheet hides the toolbar, expands spoilers and quotes.
- EPUB: EPUB3, 40 posts per section, `mimetype` stored first, images bundled under a size cap.

## Build

Python 3.11 with `PyQt6`, `PyQt6-WebEngine`, `beautifulsoup4`, `Pillow`, `pyinstaller`.

```powershell
python make_splash.py

$env:XFA_SPLASH='splash_blue.png'
pyinstaller --clean --noconfirm --distpath "$PWD\dist" --workpath "$PWD\build" "$PWD\archiver-trimmed.spec"
Copy-Item "$PWD\dist\xenoforo-thread-archiver-trimmed.exe" "$PWD\build_blue.exe" -Force

$env:XFA_SPLASH='splash_green.png'
pyinstaller --clean --noconfirm --distpath "$PWD\dist" --workpath "$PWD\build" "$PWD\archiver-trimmed.spec"
Copy-Item "$PWD\dist\xenoforo-thread-archiver-trimmed.exe" "$PWD\build_green.exe" -Force
```

Exit code 1 after `Build complete!` is the onefile cleanup, not a failure.

## Tests

```powershell
python guards_check.py
python ui_check.py
python bbcode_check.py
```

`guards_check.py` covers archive structure, export formats, print CSS, EPUB layout, backoff, page count and filename rules.

## Files

- `archiver.py`: the app. PyQt6 window, embedded `QWebEngineView`, capture loop, HTML/PDF/EPUB writers.
- `archiver-trimmed.spec`: production spec.
- `make_splash.py`: writes both splash PNGs.
- `guards_check.py`, `ui_check.py`, `bbcode_check.py`, `layout_check.py`, `frozen_probe.py`: tests.
- `splash_check.ps1`, `theme_shot.ps1`, `measure_startup.ps1`: launch, splash and theme measurement.
- `archiver.spec`, `xenoforo-thread-archiver.spec`, `xfprobe.spec`, `xfprobe-trim.spec`: earlier specs.
