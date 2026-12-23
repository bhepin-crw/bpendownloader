# Bluepencil's XenForo Downloader

Archives a XenForo thread to one HTML file, PDF or EPUB.

## Builds

Both executables build from the same source. `xenoforo-thread-archiver.exe` carries a blue theme. `xenoforo-thread-sequential-downloader.exe` carries a green theme but isn't labeled as 'Bluepencil's XenForo Downloader'.

The app may take a bit of time to decompress on first run. Only one app instance may run at a time; a second launch automatically exits. This also means that you only download one thread at a time; important to firmly close the idea of hammering a server with too many requests and getting blocked. By effectively acting like a human making one by one Save As page actions is how it passes most Cloudflare limits.

## Use

Paste a thread URL and press `[OPEN]`. If Cloudflare or a CAPTCHA appears, solve it in the embedded view. Pick `ALL` or `Threadmarks only` under Include, then HTML, PDF or EPUB under Save as. Press `[ARCHIVE]`. The app visits each page in turn with a random 1.5 to 2.5 second pause, writes the pages to a temp folder, and builds one file after the last page.

With `Threadmarks only`, the app reads the threadmarks index first (index pages and category tabs), then opens only the pages that hold threadmarked posts. The footer estimate counts those threadmark pages, and it narrows as entries per page are measured. If the threadmarks index cannot be read, the run falls back to downloading the whole thread and keeps only threadmarked posts.

The archive keeps posts, authors, dates, post IDs, images and BBCode HTML. It strips navigation, header, footer, ads, scripts, styles, iframes and signatures. A sticky toolbar in the HTML holds the threadmark filters (Threadmarks / Sidestory / Apocrypha / Media / Informational, etc.), font and size controls and a dark/light switch.

## Failure handling

The app reads the page count from the `.pageNav` element. When a page looks like a Cloudflare interstitial it grabs the page once more before recording a failure. A rate-limit page waits 30, 60 or 120 seconds according to the retry counter, and honours a stated "try again in N" delay. After the retries run out the run pauses until `[RESUME]`. Other bad pages wait 5, 15 or 30 seconds. A page that fails to load twice stops the run; pages already captured are kept. For five pages after a rate limit, the pause between pages doubles.

## Login

The app browses as a guest. However, as it is a real embedded browser, if you log in through the app then you may grab member-only threads.

## Export

PDF output uses A4 paper with 12 mm margins. The print stylesheet hides the toolbar and expands all spoilers and quotes. EPUB output is EPUB3 with 40 posts per section, the `mimetype` entry stored first, and images bundled under a size cap.

## Build

Needs Python 3.11 with `PyQt6`, `PyQt6-WebEngine`, `beautifulsoup4`, `Pillow` and `pyinstaller`.

```powershell
python make_splash.py

$env:XFA_SPLASH='splash_blue.png'
pyinstaller --clean --noconfirm --distpath "$PWD\dist" --workpath "$PWD\build" "$PWD\archiver-trimmed.spec"
Copy-Item "$PWD\dist\xenoforo-thread-archiver-trimmed.exe" "$PWD\build_blue.exe" -Force

$env:XFA_SPLASH='splash_green.png'
pyinstaller --clean --noconfirm --distpath "$PWD\dist" --workpath "$PWD\build" "$PWD\archiver-trimmed.spec"
Copy-Item "$PWD\dist\xenoforo-thread-archiver-trimmed.exe" "$PWD\build_green.exe" -Force
```

PyInstaller returns exit code 1 after printing "Build complete!" during one-file cleanup. The build is valid.

## Tests

```powershell
python guards_check.py
python ui_check.py
python bbcode_check.py
```

`guards_check.py` covers archive structure, export formats, print CSS, EPUB layout, backoff, page count and filename rules.

## Files

- `archiver.py`: the app. PyQt6 window, embedded `QWebEngineView`, capture loop, HTML, PDF and EPUB writers.
- `archiver-trimmed.spec`: production spec.
- `make_splash.py`: writes both splash PNGs.
- `guards_check.py`, `ui_check.py`, `bbcode_check.py`, `layout_check.py`, `frozen_probe.py`: tests.
- `splash_check.ps1`, `theme_shot.ps1`, `measure_startup.ps1`: launch, splash and theme measurement.
