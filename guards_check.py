"""Guard tests: Cloudflare / non-page detection, timeout guard, random delay,
page count and the footer estimate. Drives the real ArchiverWindow code."""
import os
import sys

from PyQt6.QtWidgets import QApplication, QMessageBox
from PyQt6.QtCore import QUrl

import archiver

POST = '''<article class="message--post js-post" id="post-{pid}" data-postid="{pid}">
  <div class="message-name"><a class="username">Pilot</a></div>
  <time datetime="2026-01-02T03:04:05Z">Jan 2, 2026</time>
  <div class="message-content"><div class="bbWrapper"><p>Body {pid}</p></div></div>
</article>'''

NORMAL = ('<html><head><title>Some Thread - XenForo</title></head><body>'
          '<div class="p-nav"><a href="/t/x/page-5/">5</a></div>'
          + POST.format(pid=1) + POST.format(pid=2) + '</body></html>')

CF = ('<html><head><title>Just a moment...</title></head><body>'
      '<div id="challenge-form"><div id="cf-challenge-form"></div></div>'
      '<p>Please enable JS and disable any ad blocker.</p></body></html>')

BLOCK = ('<html><head><title>Access denied</title></head><body>'
         '<h1>Access denied</h1><p>You do not have permission.</p></body></html>')

EMPTY = ('<html><head><title>Some Thread - XenForo</title></head><body>'
         '<div class="p-nav"><a href="/t/x/page-5/">5</a></div></body></html>')

RL = ('<html><head><title>Too many requests</title></head><body>'
      '<h1>Too many requests</h1><p>Please try again in 45 seconds.</p></body></html>')

RL_PLAIN = ('<html><head><title>Error 529</title></head><body>'
            '<div class="error"><h1>Error 529</h1><p>Rate limit exceeded. '
            'The server is temporarily unable to handle this request.</p></div></body></html>')

TM_POST = '''<article class="message message--post hasThreadmark threadmark-category-1 js-post" id="post-{pid}" data-postid="{pid}">
  <div class="message-name"><a class="username">Pilot</a></div>
  <time datetime="2026-01-02T03:04:05Z">Jan 2, 2026</time>
  <div class="message-cell message-cell--threadmark-header">
    <span class="primary"><label for="threadmark-{pid}">Threadmarks</label>
    <span id="threadmark-{pid}" class="threadmarkLabel ">OOC Opening Post</span></span>
  </div>
  <div class="message-content"><div class="bbWrapper"><p>Body {pid}</p></div></div>
</article>'''

TM_THREAD = ('<html><head><title>Some Thread - XenForo</title></head><body>'
             + TM_POST.format(pid=1)
             + POST.format(pid=2)
             + '</body></html>')
MENTIONS_CF = ('<html><head><title>Cloudflare and my forum - XenForo</title></head><body>'
               + POST.format(pid=9) + '<p>Cloudflare is blocking us again.</p></body></html>')

LONG = ('<html><head><title>Long Thread - XenForo</title></head><body>'
        '<div class="pageNav"><a class="pageNav-page" href="/t/x/page-350/">350</a></div>'
        + POST.format(pid=1) + '</body></html>')

app = QApplication(sys.argv)
w = archiver.ArchiverWindow()
results = []


def check(label, cond, extra=''):
    cond = bool(cond)
    results.append(cond)
    print('%s  %s%s' % ('PASS' if cond else 'FAIL', label, ('  |  %s' % str(extra)) if extra else ''))


# ---------------------------------------------------------------- inspect_page
check('normal page is not a challenge', archiver.inspect_page(NORMAL)['challenge'] is False)
check('normal page post count', archiver.inspect_page(NORMAL)['posts'] == 2, archiver.inspect_page(NORMAL))
check('cloudflare page flagged', archiver.inspect_page(CF)['challenge'] is True)
check('block page flagged', archiver.inspect_page(BLOCK)['challenge'] is True)
check('empty page has 0 posts', archiver.inspect_page(EMPTY)['posts'] == 0)
check('thread mentioning cloudflare not flagged',
      archiver.inspect_page(MENTIONS_CF)['challenge'] is False, archiver.inspect_page(MENTIONS_CF))
_rl = archiver.inspect_page(RL)
check('rate limit page flagged', _rl['rate_limited'] is True and _rl['challenge'] is False, _rl)
check('rate limit retry-after parsed', _rl['retry_after'] == 45, _rl)
check('rate limit phrase without number has no retry-after',
      archiver.inspect_page(RL_PLAIN)['retry_after'] is None, archiver.inspect_page(RL_PLAIN))
check('retry-after minutes convert to seconds',
      archiver.parse_retry_after('<p>Please try again in 2 minutes.</p>') == 120)
check('thread with a rate limit post is not flagged',
      archiver.inspect_page(MENTIONS_CF)['rate_limited'] is False, archiver.inspect_page(MENTIONS_CF))

# ------------------------------------------------------------------ page count
check('page count is not clamped to 100', archiver.page_count_from_html(LONG) == 350,
      archiver.page_count_from_html(LONG))

# The page count must come from the thread's own pagination, nothing else.
NAV_584 = ('<html><head><title>Glad Tidings - XenForo</title>'
           '<link rel="canonical" href="https://f.example/threads/book-4.12345/"/>'
           '</head><body>'
           '<div class="pageNav"><ul class="pageNav-page">'
           '<li class="pageNav-page"><a href="/threads/book-4.12345/">1</a></li>'
           '<li class="pageNav-page"><a href="/threads/book-4.12345/page-2">2</a></li>'
           '<li class="pageNav-page"><a href="/threads/book-4.12345/page-3">3</a></li>'
           '<li class="pageNav-page"><a href="/threads/book-4.12345/page-584">584</a></li>'
           '</ul></div>'
           # a post body may link to any page of any thread
           '<div class="message-body"><a href="/threads/other-thread.999/page-9999">other</a>'
           '<a href="/threads/another.777/page-8888">another</a></div>'
           '<a href="/forums/sci-fi.15/page-4321">forum</a>'
           '<span data-page="7654"></span>'
           '<a href="/posts/11845678">11845678</a>'
           '</body></html>')

check('page count comes from the thread pagination',
      archiver.page_count_from_html(NAV_584) == 584, archiver.page_count_from_html(NAV_584))
check('post body links do not inflate the page count',
      archiver.page_count_from_html(NAV_584) < 1000, archiver.page_count_from_html(NAV_584))
check('numeric links outside the navigation are ignored',
      archiver.page_count_from_html(NAV_584) != 11845678)
check('data-page attributes outside the navigation are ignored',
      archiver.page_count_from_html(NAV_584) != 7654)
check('no navigation falls back to same thread links only',
      archiver.page_count_from_html(
          '<html><body><a href="/threads/book-4.12345/page-12">x</a>'
          '<a href="/threads/other.999/page-9999">y</a></body></html>',
          'https://f.example/threads/book-4.12345/') == 12,
      archiver.page_count_from_html(
          '<html><body><a href="/threads/book-4.12345/page-12">x</a>'
          '<a href="/threads/other.999/page-9999">y</a></body></html>',
          'https://f.example/threads/book-4.12345/'))
check('a page with no pagination counts as one page',
      archiver.page_count_from_html('<html><body><p>hi</p></body></html>') == 1)

# ---------------------------------------------------- threadmark extraction
_tm = archiver.extract_posts_from_html(TM_THREAD, 'https://f.example/t/x/')
check('threadmarked post is extracted',
      len(_tm) == 2, len(_tm))
check('threadmarked post carries its category',
      _tm[0].get('threadmark') == 'Threadmarks', _tm[0].get('threadmark'))
check('threadmark title is captured',
      _tm[0].get('threadmark_title') == 'OOC Opening Post', _tm[0].get('threadmark_title'))
check('unmarked post has no threadmark',
      _tm[1].get('threadmark') == '', _tm[1].get('threadmark'))
check('threadmark badge survives into the archive html',
      'threadmark-badge' in archiver.build_archive_html('T', 'https://f.example/t/x/', 1, _tm, '2026-01-01T00:00:00Z'))
check('filter bar is rendered when threadmarks exist',
      'id="tm-filter"' in archiver.build_archive_html('T', 'https://f.example/t/x/', 1, _tm, '2026-01-01T00:00:00Z'))
_tm2 = archiver.extract_posts_from_html(NORMAL, 'https://f.example/t/x/')
check('no threadmarks means no filter bar',
      'id="tm-filter"' not in archiver.build_archive_html('T', 'https://f.example/t/x/', 1, _tm2, '2026-01-01T00:00:00Z'))
check('filter bar present when threadmarks exist',
      'id="tm-filter"' in archiver.build_archive_html('T', 'https://f.example/t/x/', 1, _tm, '2026-01-01T00:00:00Z'))
# ------------------------------------------------------- save path (no browser)
requested = []
finalized = []
w._request_page = lambda n, t=None: requested.append(n)
w._finalize_archive = lambda: finalized.append(True)


def fresh(total=5, page=1):
    requested[:] = []
    finalized[:] = []
    w._reset_archive_state()
    w._total_pages = total
    w._current_page = page
    return w._run_token


token = fresh(page=2)
w._page_html = CF
w._save_current_page(2, token)
check('cloudflare page triggers a re-grab first', 'Page 2 looks blocked - re-checking...' in w.status_label.text(), w.status_label.text())

token = fresh(page=2)
w._regrab_attempted = True
w._page_html = CF
w._save_current_page(2, token)
check('cloudflare page not saved', len(w._saved_files) == 0)
check('cloudflare page not counted', requested == [], requested)
check('cloudflare page schedules retry', 'Cloudflare challenge (cf-challenge-form) on page 2 - retry 1/3 in 5 s' in w.status_label.text(), w.status_label.text())

token = fresh(page=3)
w._page_html = EMPTY
w._save_current_page(3, token)
check('zero-post page not saved', len(w._saved_files) == 0)
check('zero-post page not counted', requested == [], requested)
check('zero-post page schedules retry', 'No posts on page 3 - retry 1/3 in 5 s' in w.status_label.text(), w.status_label.text())

token = fresh(page=2)
w._page_html = RL
w._save_current_page(2, token)
check('rate limit page not saved', len(w._saved_files) == 0)
check('rate limit uses long backoff with retry-after',
      'Rate limited (too many requests) on page 2 - retry 1/3 in 45 s' in w.status_label.text(), w.status_label.text())
check('rate limit stretches page delay', w._slow_pages == archiver.RATE_LIMIT_DELAY_PAGES and w._next_delay() >= 3000,
      (w._slow_pages, w._next_delay()))

token = fresh(page=2)
w._page_html = RL_PLAIN
w._save_current_page(2, token)
check('rate limit default backoff 30 s',
      'retry 1/3 in 30 s' in w.status_label.text(), w.status_label.text())
w._page_attempts = 1
w._page_html = RL_PLAIN
w._save_current_page(2, token)
check('rate limit backoff 60 s on second retry',
      'retry 2/3 in 60 s' in w.status_label.text(), w.status_label.text())
w._page_attempts = 2
w._page_html = RL_PLAIN
w._save_current_page(2, token)
check('rate limit backoff 120 s on third retry',
      'retry 3/3 in 120 s' in w.status_label.text(), w.status_label.text())
w._page_attempts = 3
w._page_html = RL_PLAIN
w._save_current_page(2, token)
check('rate limit pauses after retries', w._paused and w.btn_resume.isEnabled(), w.status_label.text())
w._slow_pages = 0

token = fresh(page=1)
w._page_html = NORMAL
w._slow_pages = 5
w._save_current_page(1, token)
check('good page decrements stretched delay counter', w._slow_pages == 4, w._slow_pages)
w._slow_pages = 0
check('good page saved', len(w._saved_files) == 1, len(w._saved_files))
check('good page advances to page 2', requested == [2], requested)
check('good page file on disk', os.path.exists(w._saved_files[0][1]))

# --------------------------------------------------------------- timeout guard
token = fresh(total=10, page=7)
w._on_watchdog_timeout()
check('timeout retries once', 'Load timeout on page 7 - retry 1/1 in 5 s' in w.status_label.text(), w.status_label.text())
check('timeout does not advance', requested == [], requested)
w._on_watchdog_timeout()
check('second timeout stops the run', 'Load timeout on page 7 - archive stopped' in w.status_label.text(), w.status_label.text())
check('stopped run advances no page', requested == [], requested)

token = fresh(total=10, page=7)
w._saved_files = [(1, 'fake')]
w._on_watchdog_timeout()
w._on_watchdog_timeout()
check('stopped run finalizes captured pages', finalized == [True], finalized)

# failed load (ok=False) is a page failure, never a page
token = fresh(total=10, page=4)
w._on_load_finished(False)
check('failed load retries', 'Load failed on page 4 - retry 1/1 in 5 s' in w.status_label.text(), w.status_label.text())

# --------------------------------------------------------------- random delay
calls = []
orig_randint = archiver.random.randint
archiver.random.randint = lambda a, b: (calls.append((a, b)), 1500)[1]
token = fresh(total=10, page=3)
w._on_load_finished(True)
archiver.random.randint = orig_randint
check('delay drawn from 1500-2500 ms', calls and calls[0] == (1500, 2500), calls)

# ------------------------------------------------------------- stale callbacks
token = fresh(total=5, page=1)
w._abort_run('TEST ABORT')
w._page_html = NORMAL
w._save_current_page(1, token)
check('stale run token cannot save a page', len(w._saved_files) == 0)

# ------------------------------------------------------------ footer estimate
w._total_pages = 350
w._page_cycles = [3.0] * 10
w._saved_files = [(i, 'fake') for i in range(1, 11)]
w._update_estimate()
foot = w.info_label.text()
check('footer shows EST pages = mins', 'EST: 350 Pages = 18 mins' in foot, foot)
check('footer announces export cost', 'Saving PDF or EPUB may be slower than HTML repacking.' in foot, foot)

# short thread: never rounded up to a full minute
w._total_pages = 1
w._page_cycles = []
w._saved_files = []
w._load_duration = 1.9
w._update_estimate()
foot = w.info_label.text()
check('short thread shows secs, not 1 min', 'EST: 1 Pages = 4 secs' in foot, foot)
check('short thread is not shown as 1 min', '1 min' not in foot, foot)
w._load_duration = None

# a 12 page thread at 2.5 s per page is about 30 secs
w._total_pages = 12
w._page_cycles = [2.5] * 12
w._saved_files = [(i, 'fake') for i in range(1, 13)]
w._update_estimate()
foot = w.info_label.text()
check('medium thread shows secs', 'EST: 12 Pages = 30 secs' in foot, foot)

# ------------------------------------------------------- heading per file name
def _frozen_name(exe):
    saved_frozen = getattr(sys, 'frozen', False)
    saved_exec = sys.executable
    sys.frozen = True
    sys.executable = exe
    try:
        return archiver.exe_name()
    finally:
        sys.frozen = saved_frozen
        sys.executable = saved_exec


def _with_exe(exe, fn):
    saved_frozen = getattr(sys, 'frozen', False)
    saved_exec = sys.executable
    sys.frozen = True
    sys.executable = exe
    try:
        return fn()
    finally:
        sys.frozen = saved_frozen
        sys.executable = saved_exec


def heading_for(exe):
    return _with_exe(exe, archiver.app_heading)


def title_for(exe):
    return _with_exe(exe, archiver.app_window_title)


check('archiver file keeps the Bluepencil heading',
      heading_for(r'C:\00 SOURCE\xenoforo-thread-archiver.exe') == "Bluepencil's XenForo Thread Archiver",
      heading_for(r'C:\00 SOURCE\xenoforo-thread-archiver.exe'))
check('trimmed archiver file keeps the Bluepencil heading',
      heading_for(r'C:\00 SOURCE\xenoforo-thread-archiver-trimmed.exe') == "Bluepencil's XenForo Thread Archiver",
      heading_for(r'C:\00 SOURCE\xenoforo-thread-archiver-trimmed.exe'))
check('sequential downloader file has no name',
      heading_for(r'C:\00 SOURCE\xenoforo-thread-sequential-downloader.exe') == 'XENFORO THREAD SEQUENTIAL DOWNLOADER',
      heading_for(r'C:\00 SOURCE\xenoforo-thread-sequential-downloader.exe'))
check('archiver window title is v.1.1',
      title_for(r'C:\00 SOURCE\xenoforo-thread-archiver.exe') == 'XenForo Thread Archiver v.1.1',
      title_for(r'C:\00 SOURCE\xenoforo-thread-archiver.exe'))
check('sequential downloader window title is v.1.1',
      title_for(r'C:\00 SOURCE\xenoforo-thread-sequential-downloader.exe') == 'XenForo Thread Sequential Downloader v.1.1',
      title_for(r'C:\00 SOURCE\xenoforo-thread-sequential-downloader.exe'))
check('changelog exists and lists 1.1',
      '1.1' in archiver.CHANGELOG and '1.0' in archiver.CHANGELOG,
      archiver.CHANGELOG.splitlines()[:3])

# ------------------------------------------------------- thread url detection
check('thread root detected',
      archiver.thread_url_from_browser('https://f.example/threads/some-thread.12345/')
      == ('https://f.example/threads/some-thread.12345/', 1),
      archiver.thread_url_from_browser('https://f.example/threads/some-thread.12345/'))
check('thread page 3 detected',
      archiver.thread_url_from_browser('https://f.example/threads/some-thread.12345/page-3/')
      == ('https://f.example/threads/some-thread.12345/', 3),
      archiver.thread_url_from_browser('https://f.example/threads/some-thread.12345/page-3/'))
check('thread query page detected',
      archiver.thread_url_from_browser('https://f.example/threads/some-thread.12345/?page=2')
      == ('https://f.example/threads/some-thread.12345/', 2),
      archiver.thread_url_from_browser('https://f.example/threads/some-thread.12345/?page=2'))
check('forum directory is not a thread',
      archiver.thread_url_from_browser('https://f.example/forums/sci-fi/') == ('', 0),
      archiver.thread_url_from_browser('https://f.example/forums/sci-fi/'))
check('forum home is not a thread',
      archiver.thread_url_from_browser('https://f.example/') == ('', 0))
check('non forum page is not a thread',
      archiver.thread_url_from_browser('https://example.com/news/') == ('', 0))
check('slug of a paged url keeps the thread name',
      archiver.slugify('https://f.example/threads/some-thread.12345/page-3/') == 'some-thread',
      archiver.slugify('https://f.example/threads/some-thread.12345/page-3/'))
check('slug of a root url keeps the thread name',
      archiver.slugify('https://f.example/threads/some-thread.12345/') == 'some-thread')

# --------------------------------------------------- fail condition on archive
w.url_edit.setText('https://f.example/forums/sci-fi/')
w.on_archive()
check('archive refuses a forum directory', 'Not a thread URL' in w.status_label.text(), w.status_label.text())
w.url_edit.setText('https://f.example/')
w.on_archive()
check('archive refuses a forum home page', 'Not a thread URL' in w.status_label.text(), w.status_label.text())
w.url_edit.setText('')
w.on_archive()
check('archive refuses an empty box with no browser thread', 'Not a thread page' in w.status_label.text(),
      w.status_label.text())

# ------------------------------------------------------- auto fill from browser
w._last_auto_root = ''
w.url_edit.setText('')
w._on_browser_url_changed(QUrl('https://f.example/threads/some-thread.12345/page-7/'))
check('browser thread is mirrored into the url box',
      w.url_edit.text() == 'https://f.example/threads/some-thread.12345/', w.url_edit.text())
check('auto filled url does not re-arm the open button',
      w.btn_open.styleSheet() == archiver.btn_open_inactive(), 'state after auto fill')
w.url_edit.setText('https://f.example/threads/other-thread.999/')
w._on_browser_url_changed(QUrl('https://f.example/threads/some-thread.12345/'))
check('a url typed by the user is not overwritten',
      w.url_edit.text() == 'https://f.example/threads/other-thread.999/', w.url_edit.text())

# ---------------------------------------------------- long run confirmation
orig_q = QMessageBox.question
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.No)
token = fresh()
w._page_html = LONG
w._on_got_page1(token)
check('long run cancelled on NO', 'Cancelled' in w.status_label.text(), w.status_label.text())
check('long run captured nothing', len(w._saved_files) == 0)

QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)
token = fresh()
w._page_html = LONG
w._on_got_page1(token)
check('long run proceeds on YES', len(w._saved_files) == 1, len(w._saved_files))
check('long run total is the true count', w._total_pages == 350, w._total_pages)
QMessageBox.question = staticmethod(orig_q)

# ------------------------------------------------------- safe archive file name
check('colon in title becomes a dash',
      archiver.safe_filename('Star Wars: The Old Republic') == 'Star Wars- The Old Republic',
      archiver.safe_filename('Star Wars: The Old Republic'))
check('every forbidden character is removed',
      archiver.safe_filename('a/b\\c:d*e?f"g<h>i|j') == 'a-b-c-d-e-f-g-h-i-j',
      archiver.safe_filename('a/b\\c:d*e?f"g<h>i|j'))
check('control characters are removed',
      archiver.safe_filename('a\x01b') == 'a-b', archiver.safe_filename('a\x01b'))
check('trailing dots and spaces are dropped',
      archiver.safe_filename('Title. ') == 'Title', archiver.safe_filename('Title. '))
check('reserved device name is escaped',
      archiver.safe_filename('CON') == '_CON', archiver.safe_filename('CON'))
check('reserved device name with extension is escaped',
      archiver.safe_filename('nul.txt') == '_nul.txt', archiver.safe_filename('nul.txt'))
check('empty title falls back to the url slug',
      archiver.safe_filename('', 'some-thread') == 'some-thread',
      archiver.safe_filename('', 'some-thread'))
check('title of only forbidden characters falls back',
      archiver.safe_filename(':::', 'some-thread') == 'some-thread',
      archiver.safe_filename(':::', 'some-thread'))
check('name is capped at 60 characters',
      len(archiver.safe_filename('x' * 120)) == 60, len(archiver.safe_filename('x' * 120)))
check('default archive name keeps the title and adds .htm',
      archiver.default_archive_name('Star Wars: The Old Republic',
                                    'https://f.example/threads/some-thread.12345/')
      == 'Star Wars- The Old Republic.htm',
      archiver.default_archive_name('Star Wars: The Old Republic',
                                    'https://f.example/threads/some-thread.12345/'))
check('default archive name falls back to the slug',
      archiver.default_archive_name('', 'https://f.example/threads/some-thread.12345/')
      == 'some-thread.htm',
      archiver.default_archive_name('', 'https://f.example/threads/some-thread.12345/'))
check('default archive name has no forbidden character',
      not archiver.BAD_CHARS_RE.search(
          archiver.default_archive_name('Bad: Name/With\\Chars*?<>|"',
                                         'https://f.example/threads/some-thread.12345/')),
      archiver.default_archive_name('Bad: Name/With\\Chars*?<>|"',
                                    'https://f.example/threads/some-thread.12345/'))

# ---------------------------------------------------------------- output formats
check('HTML is the only save format by default', w._selected_formats() == ['html'],
      w._selected_formats())
w.chk_pdf.setChecked(True)
check('PDF replaces HTML', w._selected_formats() == ['pdf'] and not w.chk_html.isChecked(),
      w._selected_formats())
w.chk_epub.setChecked(True)
check('EPUB replaces PDF', w._selected_formats() == ['epub'] and not w.chk_pdf.isChecked(),
      w._selected_formats())
w.chk_epub.setChecked(False)
check('the last save format cannot be cleared',
      w._selected_formats() == ['epub'] and w.chk_epub.isChecked(), w._selected_formats())
w.chk_html.setChecked(True)
check('format selection returns to HTML',
      w._selected_formats() == ['html'] and not w.chk_epub.isChecked(), w._selected_formats())

check('print stylesheet is present', '@media print' in archiver.CSS)
check('print stylesheet hides the toolbar',
      '.toolbar, header .meta { display: none !important; }' in archiver.CSS)
check('print stylesheet unhooks the scroll frame',
      'main { max-height: none !important; overflow: visible !important;' in archiver.CSS)
check('print stylesheet expands spoilers',
      '.bbCodeSpoiler-content, .bbCodeBlock.block-collapse .block-content { display: block !important; }'
      in archiver.CSS)

# ---------------------------------------------------------------- epub export
import tempfile
import zipfile
import xml.etree.ElementTree as ET

epub_posts = [
    {'author': 'A & B', 'date': '2026-01-01', 'id': 'post-1',
     'html': '<div class="bbWrapper"><p>Hi &amp; bye</p>'
             '<div class="bbCodeSpoiler"><button class="bbCodeSpoiler-button">Spoiler</button>'
             '<div class="bbCodeSpoiler-content"><p>Secret</p></div></div>'
             '<img src="data:image/png;base64,AA"/></div>',
     'threadmark': 'Threadmarks', 'threadmark_title': 'Part 1'},
]
epub_path = os.path.join(tempfile.gettempdir(), 'guards_test.epub')
archiver.build_epub(epub_posts, 'T & T', 'https://f.example/threads/x.123/', epub_path)
zf = zipfile.ZipFile(epub_path)
names = zf.namelist()
check('epub mimetype is first and stored',
      names[0] == 'mimetype'
      and zf.getinfo('mimetype').compress_type == zipfile.ZIP_STORED)
check('epub container.xml parses', bool(ET.fromstring(zf.read('META-INF/container.xml'))))
check('epub content.opf parses', bool(ET.fromstring(zf.read('OEBPS/content.opf'))))
check('epub nav.xhtml parses', bool(ET.fromstring(zf.read('OEBPS/nav.xhtml'))))
check('epub text doc parses', bool(ET.fromstring(zf.read('OEBPS/text/section001.xhtml'))))
check('epub title is xml escaped', b'T &amp; T' in zf.read('OEBPS/content.opf'))
check('epub spoiler text kept',
      b'Secret' in zf.read('OEBPS/text/section001.xhtml'))
zf.close()
try:
    os.remove(epub_path)
except OSError:
    pass

print('\nALL PASS' if all(results) else '\nFAILURES PRESENT: %d' % results.count(False))
w.close()
app.quit()
sys.exit(0 if all(results) else 1)
