# Bluepencil's XenForo Downloader

Archives a XenForo thread to one HTML file, PDF or EPUB.

## Builds

Both executables build from the same source. `xenoforo-thread-archiver.exe` is XenForo Thread Archiver v.1.4 with a blue theme and blue archive output. `xenoforo-thread-sequential-downloader.exe` is Xenforo Thread Manager v.1.4m with a green theme, green archive output and moderation tools.

The app may take a bit of time to decompress on first run. Only one app instance may run at a time; a second launch automatically exits. This also means that you only download one thread at a time; important to firmly close the idea of hammering a server with too many requests and getting blocked. By effectively acting like a human making one by one Save As page actions is how it passes most Cloudflare limits.

## Use

Paste a thread URL and press `[OPEN]`. If Cloudflare or a CAPTCHA appears, solve it in the embedded view. Pick `ALL`, `Pages` with a from/to range, or `Threadmarks only` under Include, then any combination of HTML, PDF and EPUB under Save as (HTML by default; at least one stays selected). Press `[ARCHIVE]`. The app visits each page in turn with a random 1.5 to 2.5 second pause, writes the pages to a temp folder, and builds one file after the last page. A page range is clamped to the thread page count and starts at the requested first page.

With `Threadmarks only`, the app reads the threadmarks index first (index pages and category tabs), then opens only the pages that hold threadmarked posts. The footer estimate counts those threadmark pages, and it narrows as entries per page are measured. If the threadmarks index cannot be read, the run falls back to downloading the whole thread and keeps only threadmarked posts.

The Archiver keeps posts, authors, dates, post IDs, member IDs, images and BBCode HTML. It strips navigation, header, footer, ads, scripts, styles, iframes and signatures. A sticky toolbar in the HTML holds the threadmark filters (Threadmarks / Sidestory / Apocrypha / Media / Informational, etc.), a By user dropdown listing every captured author, font and size controls and a light/dark switch. Bright mode is the default. In the green manager build, quote attribution links are absolute live forum URLs.

The Green Build (renamed as Xenforo Thread Manager) has more substantial features mainly intended to assist Xenforo moderation duties. The green manager build will save an HTML archive file that adds post checkmarks to select multiple posts and a `QUOTE (n)` button which would deliver quotes to a QUOTE MANAGEMENT section that is reachachable via a `>` / `<` switch. Selected posts are wrapped in true XenForo BBCode `[QUOTE="Name, post: id, member: id"]...[/QUOTE]` with nested quotes and formatted content retained. QUOTE MANAGEMENT has a plain-text editor, a forum formatting Preview mode, and buttons for COPY TO CLIPBOARD and SAVE AS TXT. 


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

pyinstaller --clean --noconfirm --distpath "$PWD\dist" --workpath "$PWD\build" "$PWD\archiver-trimmed.spec"

python build_wrapper.py --payload-dir "$PWD\dist\xenoforo-thread-archiver" --inner-name xenoforo-thread-archiver.exe --product archiver --display-name "XenForo Thread Archiver" --splash "$PWD\splash_blue.png" --output "$PWD\build_blue.exe"

python build_wrapper.py --payload-dir "$PWD\dist\xenoforo-thread-archiver" --inner-name xenoforo-thread-sequential-downloader.exe --product manager --display-name "Xenforo Thread Manager" --splash "$PWD\splash_green.png" --output "$PWD\build_green.exe"
```

`archiver-trimmed.spec` builds a one-folder payload. `build_wrapper.py` packages that folder into one self-extracting EXE. The wrapper extracts the payload once to `%LOCALAPPDATA%\XenforoThreadArchiver\<product>\<payload-hash>\` and launches the cached EXE directly on later runs, so the payload is not unpacked again. Uses the .NET Framework `csc.exe` already on Windows.

## Tests

```powershell
python guards_check.py
python ui_check.py
python bbcode_check.py
```

`guards_check.py` covers archive structure, export formats, print CSS, EPUB layout, backoff, page count and filename rules.

## Files

- `archiver.py`: the app. PyQt6 window, embedded `QWebEngineView`, capture loop, HTML, PDF and EPUB writers.
- `archiver-trimmed.spec`: production one-folder spec.
- `build_wrapper.py`, `wrapper_launcher.cs`: pack the one-folder payload into one self-extracting EXE and cache it in LocalAppData.
- `make_splash.py`: writes both splash PNGs.
- `guards_check.py`, `ui_check.py`, `bbcode_check.py`, `layout_check.py`, `frozen_probe.py`: tests.
- `splash_check.ps1`, `theme_shot.ps1`, `measure_startup.ps1`: launch, splash and theme measurement.
