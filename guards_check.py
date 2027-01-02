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

MEMBER_QUOTE = '''<html><body>
<article class="message--post js-post" id="post-42" data-postid="42">
  <div class="message-name"><a class="username" href="/members/pilot.777/">Pilot</a></div>
  <time datetime="2026-01-02T03:04:05Z">Jan 2, 2026</time>
  <div class="message-content"><div class="bbWrapper">
    <p>Reply</p>
    <blockquote class="bbCodeBlock bbCodeBlock--expandable bbCodeBlock--quote js-expandWatch"
      data-attributes="member: 777" data-quote="Pilot" data-source="post: 41">
      <div class="bbCodeBlock-title">
        <a href="/goto/post?id=41" class="bbCodeBlock-sourceJump"
          data-xf-click="attribution" data-content-selector="#post-41">Pilot said:</a>
      </div>
      <div class="bbCodeBlock-content"><div class="bbCodeBlock-expandContent js-expandContent">
        <p>Original</p>
      </div></div>
    </blockquote>
  </div></div>
</article></body></html>'''
_mq = archiver.extract_posts_from_html(MEMBER_QUOTE, 'https://f.example/threads/x.1/')
check('post author member id is extracted',
      _mq and _mq[0].get('member_id') == '777', _mq[0] if _mq else None)
check('extraction keeps the captured quote href unchanged',
      'href="/goto/post?id=41"' in _mq[0]['html'], _mq[0]['html'])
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
check('green build is Xenforo Thread Manager',
      heading_for(r'C:\00 SOURCE\xenoforo-thread-sequential-downloader.exe') == 'Xenforo Thread Manager',
      heading_for(r'C:\00 SOURCE\xenoforo-thread-sequential-downloader.exe'))
check('manager file also gives Xenforo Thread Manager',
      heading_for(r'C:\00 SOURCE\xenoforo-thread-manager.exe') == 'Xenforo Thread Manager',
      heading_for(r'C:\00 SOURCE\xenoforo-thread-manager.exe'))
check('archiver window title is v.1.4',
      title_for(r'C:\00 SOURCE\xenoforo-thread-archiver.exe') == 'XenForo Thread Archiver v.1.4',
      title_for(r'C:\00 SOURCE\xenoforo-thread-archiver.exe'))
check('green window title is v.1.4m',
      title_for(r'C:\00 SOURCE\xenoforo-thread-sequential-downloader.exe') == 'Xenforo Thread Manager v.1.4m',
      title_for(r'C:\00 SOURCE\xenoforo-thread-sequential-downloader.exe'))
check('changelog exists and lists 1.4 and 1.3',
      '1.4' in archiver.CHANGELOG and '1.3' in archiver.CHANGELOG and '1.2' in archiver.CHANGELOG
      and '1.1' in archiver.CHANGELOG and '1.0' in archiver.CHANGELOG,
      archiver.CHANGELOG.splitlines()[:3])


def footer_for(exe):
    return _with_exe(exe, lambda: archiver.build_archive_html(
        'T', 'https://f.example/t/x/', 1, [], '2026-01-01T00:00:00Z'))


check('blue archive footer uses version 1.4',
      'Generated by xenoforo-thread-archiver version 1.4' in footer_for(r'C:\00 SOURCE\xenoforo-thread-archiver.exe'),
      '')
check('green archive footer uses manager version 1.4m',
      'Generated by Xenforo Thread Manager version 1.4m' in footer_for(r'C:\00 SOURCE\xenoforo-thread-sequential-downloader.exe'),
      '')


def archive_for(exe, moderation=None):
    return _with_exe(exe, lambda: archiver.build_archive_html(
        'T', 'https://f.example/t/x/', 1, _tm, '2026-01-01T00:00:00Z',
        moderation=moderation))


_blue_html = archive_for(r'C:\00 SOURCE\xenoforo-thread-archiver.exe')
_green_html = archive_for(r'C:\00 SOURCE\xenoforo-thread-sequential-downloader.exe')
check('blue archive uses blue palette',
      '--bg: #071426' in _blue_html, '')
check('green archive uses green palette',
      '--bg: #07130d' in _green_html, '')
check('both archives default to bright mode',
      'class="light"' in _blue_html and 'class="light"' in _green_html
      and '||"light"' in _blue_html and '||"light"' in _green_html, '')
check('both archives list users in the by-user dropdown',
      'id="authorSel"' in _blue_html and 'id="authorSel"' in _green_html
      and '<option value="Pilot">Pilot</option>' in _blue_html, '')
check('blue archive has no moderation tools',
      not any(k in _blue_html for k in (
          'mod-check', 'modQuoteBtn', 'modSwitch', 'QUOTE MANAGEMENT',
          'mod-quote-view', 'COPY TO CLIPBOARD', 'SAVE AS TXT', 'post-select')),
      '')
check('green archive has checkmarks and quote management',
      all(k in _green_html for k in (
          'mod-check', 'modQuoteBtn', 'modSwitch', 'QUOTE MANAGEMENT',
          'mod-quote-view', 'COPY TO CLIPBOARD', 'SAVE AS TXT', 'preview-btn')), '')
check('green archive quotes preserve XenForo attributes and nested tags',
      'quoteAttrFromBlock' in _green_html
      and 'data-quote' in _green_html and 'data-attributes' in _green_html
      and 'data-source' in _green_html, '')


def quote_archive_for(exe, posts):
    return _with_exe(exe, lambda: archiver.build_archive_html(
        'T', 'https://f.example/t/x/', 1, posts, '2026-01-01T00:00:00Z'))


_blue_quote_html = quote_archive_for(
    r'C:\00 SOURCE\xenoforo-thread-archiver.exe', _mq)
_green_quote_html = quote_archive_for(
    r'C:\00 SOURCE\xenoforo-thread-sequential-downloader.exe', _mq)
check('blue archive leaves quote hrefs untouched',
      'href="/goto/post?id=41"' in _blue_quote_html
      and 'href="https://f.example/goto/post?id=41"' not in _blue_quote_html,
      '')
check('green archive resolves quote attribution to the live forum URL',
      'href="https://f.example/goto/post?id=41"' in _green_quote_html, '')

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
check('PDF adds to HTML in the selection',
      w._selected_formats() == ['html', 'pdf'] and w.chk_html.isChecked(),
      w._selected_formats())
w.chk_epub.setChecked(True)
check('EPUB adds to HTML and PDF',
      w._selected_formats() == ['html', 'pdf', 'epub'], w._selected_formats())
w.chk_html.setChecked(False)
w.chk_pdf.setChecked(False)
check('the last save format cannot be cleared',
      w._selected_formats() == ['epub'] and w.chk_epub.isChecked(), w._selected_formats())
w.chk_html.setChecked(True)
check('format selection can return to HTML only',
      w._selected_formats() == ['html', 'epub'], w._selected_formats())
w.chk_epub.setChecked(False)
check('single HTML output works after clearing EPUB',
      w._selected_formats() == ['html'], w._selected_formats())

# --------------------------------------------------------------- page range
check('blank page range means the whole thread',
      archiver.clamp_page_range('', '', 12) == (1, 12),
      archiver.clamp_page_range('', '', 12))
check('valid page range is kept',
      archiver.clamp_page_range('5', '12', 12) == (5, 12),
      archiver.clamp_page_range('5', '12', 12))
check('zero and over-max page range clamps to 1..max',
      archiver.clamp_page_range('0', '99', 12) == (1, 12),
      archiver.clamp_page_range('0', '99', 12))
check('invalid page range falls back to 1..max',
      archiver.clamp_page_range('x', '0', 12) == (1, 12),
      archiver.clamp_page_range('x', '0', 12))
check('out-of-order page range is detectable',
      archiver.clamp_page_range('9', '5', 12) == (9, 5),
      archiver.clamp_page_range('9', '5', 12))

w._set_include_mode('all')
w.chk_pages.setChecked(True)
check('Pages mode unchecks ALL and Threadmarks only',
      w.chk_pages.isChecked() and not w.chk_all.isChecked()
      and not w.chk_tm_only.isChecked(),
      (w.chk_pages.isChecked(), w.chk_all.isChecked(), w.chk_tm_only.isChecked()))
check('Pages mode enables the page boxes',
      w.page_from.isEnabled() and w.page_to.isEnabled())
w.chk_tm_only.setChecked(True)
check('Threadmarks only turns Pages off',
      w.chk_tm_only.isChecked() and not w.chk_pages.isChecked())
check('leaving Pages mode disables the page boxes',
      not w.page_from.isEnabled() and not w.page_to.isEnabled())
w.chk_all.setChecked(True)
w.page_from.setText('2')
w.page_to.setText('4')
range_requests = []
w._reset_archive_state()
w._request_page = lambda n, t=None: range_requests.append(n)
w._page_html = LONG
w._total_pages = 0
w._set_include_mode('pages')
w._on_got_page1(w._run_token)
check('page range clamps to the detected thread pages',
      w.page_from.text() == '2' and w.page_to.text() == '4',
      (w.page_from.text(), w.page_to.text()))
check('page range length drives the total',
      w._total_pages == 3 and w._range_mode is True
      and w._range_start == 2 and w._range_end == 4,
      (w._total_pages, w._range_mode, w._range_start, w._range_end))
check('page range starts at the requested first page',
      range_requests == [2], range_requests)
w._set_include_mode('all')
w._request_page = lambda n, t=None: requested.append(n)

token = fresh(total=0, page=2)
w._range_mode = True
w._range_start = 2
w._range_end = 4
w._total_pages = 3
w._saved_files = []
w._page_html = NORMAL
w._save_current_page(2, token)
check('page range advances to the next requested page',
      requested == [3] and w._current_page == 3, (requested, w._current_page))
check('page range progress counts saved range pages',
      w.progress.value() == 33 and w.status_label.text() == 'Saved page 1 of 3',
      (w.progress.value(), w.status_label.text()))

check('checkboxes use outlined selected text',
      isinstance(w.chk_all, archiver.OutlineCheckBox)
      and isinstance(w.chk_html, archiver.OutlineCheckBox),
      type(w.chk_all).__name__)
_green_ss = archiver.build_stylesheet(archiver.GREEN_THEME)
check('green checkbox text uses the dark label colour',
      'QCheckBox' in _green_ss and 'color: #000000;' in _green_ss, '')
check('print stylesheet is present', '@media print' in archiver.CSS)
check('print stylesheet hides the toolbar',
      '.toolbar, header .meta { display: none !important; }' in archiver.CSS)
check('print stylesheet unhooks the scroll frame',
      'main { max-height: none !important; overflow: visible !important;' in archiver.CSS)
check('print stylesheet expands spoilers',
      '.bbCodeSpoiler-content, .bbCodeBlock.block-collapse .block-content { display: block !important; }'
      in archiver.CSS)

# ----------------------------------------------------- threadmarks index parse
check('threadmarks index url comes from the thread root',
      archiver.threadmarks_index_url('https://f.example/threads/some-thread.12345/')
      == 'https://f.example/threads/some-thread.12345/threadmarks/',
      archiver.threadmarks_index_url('https://f.example/threads/some-thread.12345/'))
check('threadmarks index url ignores a page suffix',
      archiver.threadmarks_index_url('https://f.example/threads/some-thread.12345/page-7/')
      == 'https://f.example/threads/some-thread.12345/threadmarks/',
      archiver.threadmarks_index_url('https://f.example/threads/some-thread.12345/page-7/'))

TM_INDEX = ('<html><body>'
            '<a href="/threads/some-thread.12345/post-100">Chapter 1</a>'
            '<a href="/threads/some-thread.12345/post-101#post-101">Chapter 2</a>'
            '<a href="/posts/102/">Chapter 3</a>'
            '<a href="/threads/other-thread.999/post-999">Other thread</a>'
            '<a href="/threads/some-thread.12345/">Thread</a>'
            '<a class="pageNav-page" href="/threads/some-thread.12345/threadmarks/page-2">2</a>'
            '<a href="/threads/some-thread.12345/threadmarks?category_id=2">Sidestory</a>'
            '</body></html>')
_idx = archiver.parse_threadmarks_index(
    TM_INDEX, 'https://f.example/threads/some-thread.12345/threadmarks/')
check('threadmarks index entries are collected',
      [p for p, u in _idx['entries']] == ['100', '101', '102'], _idx['entries'])
check('threadmarks post links from other threads are ignored',
      '999' not in [p for p, u in _idx['entries']], _idx['entries'])
check('threadmark entry urls resolve against the index',
      _idx['entries'][0][1] == 'https://f.example/threads/some-thread.12345/post-100',
      _idx['entries'][0][1])
check('threadmarks index pagination is followed',
      'https://f.example/threads/some-thread.12345/threadmarks/page-2' in _idx['index_urls'],
      _idx['index_urls'])
check('threadmarks category tabs are followed',
      'https://f.example/threads/some-thread.12345/threadmarks?category_id=2' in _idx['index_urls'],
      _idx['index_urls'])

TM_INDEX_REAL = ('<html><head>'
                 '<link rel="next" href="/threads/some-thread.12345/threadmarks?per_page=25&amp;page=2"></head><body>'
                 '<a href="/threads/some-thread.12345/page-7#post-289369">Chapter 1</a>'
                 '<a href="/threads/some-thread.12345/page-7#post-289370">Chapter 2</a>'
                 '<a href="/threads/some-thread.12345/page-9#post-291308">Chapter 3</a>'
                 '<a href="/whats-new/threadmarks/">What\'s new</a>'
                 '<a href="https://other.example/threads/some-thread.12345/page-2#post-1">Offsite</a>'
                 '<a href="/threads/other-thread.999/threadmarks?page=2">Other thread</a>'
                 '<a href="/threads/some-thread.12345/threadmarks?hide_wrapper=1&amp;threadmark_category=2">Wrapped</a>'
                 '</body></html>')
_real = archiver.parse_threadmarks_index(
    TM_INDEX_REAL, 'https://f.example/threads/some-thread.12345/threadmarks')
check('real threadmark entries are collected across duplicate pages',
      [p for p, u in _real['entries']] == ['289369', '289370', '291308'], _real['entries'])
check('threadmark entry fragments are stripped',
      all('#' not in u for p, u in _real['entries'])
      and _real['entries'][0][1] == 'https://f.example/threads/some-thread.12345/page-7',
      _real['entries'])
check('global whats-new threadmarks feed is ignored',
      all('/whats-new/' not in u for u in _real['index_urls']), _real['index_urls'])
check('other hosts and threads are not followed as threadmark index',
      all('other.example' not in u and 'other-thread.999' not in u for u in _real['index_urls']),
      _real['index_urls'])
check('hide_wrapper threadmarks links are ignored',
      all('hide_wrapper' not in u for u in _real['index_urls']), _real['index_urls'])
check('threadmarks rel=next pagination is followed',
      any('page=2' in u and 'per_page=25' in u for u in _real['index_urls']), _real['index_urls'])

# --------------------------------------------------------- threadmarks only run
check('threadmarks only filter keeps marked posts',
      [p['id'] for p in archiver.filter_threadmarked(_tm)] == ['post-1'],
      [p['id'] for p in archiver.filter_threadmarked(_tm)])

TM_INDEX_1 = ('<html><head><title>Some Thread - XenForo</title></head><body>'
              '<a href="/threads/some-thread.12345/post-100">Chapter 1</a>'
              '<a href="/threads/some-thread.12345/post-101">Chapter 2</a>'
              '<a href="/threads/some-thread.12345/post-102">Chapter 3</a>'
              '<a class="pageNav-page" href="/threads/some-thread.12345/threadmarks/page-2">2</a>'
              '</body></html>')
TM_INDEX_2 = ('<html><head><title>Some Thread - XenForo</title></head><body>'
              '<a href="/threads/some-thread.12345/post-103">Chapter 4</a>'
              '</body></html>')
TM_PAGE_1 = ('<html><head><title>Some Thread - XenForo</title></head><body>'
             + TM_POST.format(pid=100) + TM_POST.format(pid=101) + POST.format(pid=200)
             + '</body></html>')
TM_PAGE_3 = ('<html><head><title>Some Thread - XenForo</title></head><body>'
             + TM_POST.format(pid=103) + '</body></html>')
TM_PROBE = ('<html><head><title>Some Thread - XenForo</title></head><body>'
            '<div class="pageNav"><a class="pageNav-page" href="/threads/some-thread.12345/page-12">12</a></div>'
            + TM_POST.format(pid=100) + TM_POST.format(pid=101) + POST.format(pid=200)
            + '</body></html>')
TM_PROBE_SHORT = ('<html><head><title>Some Thread - XenForo</title></head><body>'
                  '<div class="pageNav"><a class="pageNav-page" href="/threads/some-thread.12345/page-2">2</a></div>'
                  + POST.format(pid=200) + '</body></html>')

tm_nav = []


def fresh_tm():
    tm_nav[:] = []
    finalized[:] = []
    requested[:] = []
    w._reset_archive_state()
    w._tm_mode = True
    w._tm_current_url = 'https://f.example/threads/some-thread.12345/threadmarks/'
    w._base_url_str = 'https://f.example/threads/some-thread.12345/'


w._tm_navigate = lambda url: tm_nav.append(url)

fresh_tm()
w._tm_on_index(TM_INDEX_1)
check('threadmarks run reads the index', len(w._tm_entries) == 3, w._tm_entries)
check('successful index load resets the retry count', w._page_attempts == 0, w._page_attempts)
check('threadmarks run follows index pagination',
      bool(tm_nav) and tm_nav[-1].endswith('/threadmarks/page-2'), tm_nav)
w._tm_on_index(TM_INDEX_2)
check('threadmarks run collects every index page', len(w._tm_entries) == 4, w._tm_entries)
check('threadmarks run counts the index pages loaded', w._tm_index_pages == 2, w._tm_index_pages)
check('threadmarks run probes thread page 1 for the page count',
      w._tm_phase == 'probe' and bool(tm_nav) and tm_nav[-1] == w._base_url_str, (w._tm_phase, tm_nav))

w._tm_on_probe(TM_PROBE)
check('probe keeps thread page 1 when it holds threadmarks',
      len(w._saved_files) == 1, w._saved_files)
check('probe resolves threadmarks on page 1',
      set(w._tm_todo) == set(['102', '103']), w._tm_todo)
check('threadmarks estimate uses the measured ratio', w._total_pages == 2, w._total_pages)
check('threadmarks progress counts entries', w.progress.value() == 50, w.progress.value())
check('next threadmark post is opened', tm_nav[-1].endswith('/post-102'), tm_nav)

w._tm_on_page(TM_PAGE_1)
check('missing threadmark post is retried once',
      'retrying' in w.status_label.text(), w.status_label.text())
w._tm_on_page(TM_PAGE_1)
check('missing threadmark post is given up after the retry',
      '102' not in w._tm_todo, w._tm_todo)

w._tm_on_page(TM_PAGE_3)
check('threadmarks run finalizes when every entry is found', bool(finalized), finalized)
check('threadmarks run never requests a whole thread page', requested == [], requested)

# Probe caps the pre-measured estimate at the thread's real page count.
fresh_tm()
w._tm_on_index(TM_INDEX_1)
w._tm_on_index(TM_INDEX_2)
w._tm_on_probe(TM_PROBE_SHORT)
check('probe pages count is read from .pageNav', w._tm_thread_pages == 2, w._tm_thread_pages)
check('threadmarks estimate capped at thread pages', w._total_pages == 2, w._total_pages)
foot = w.info_label.text()
check('threadmarks footer shows the capped estimate',
      'Threadmarks downloading EST: 2 Pages' in foot, foot)
check('probe without hits does not save the page', len(w._saved_files) == 0, len(w._saved_files))

# Time estimate: measured index cycles plus the remaining thread pages.
fresh_tm()
w._page_cycles = [2.0, 2.0, 2.0]
w._tm_index_pages = 2
w._tm_total = 4
w._tm_todo = {'102': 'x', '103': 'y'}
w._tm_thread_pages = 2
w._total_pages = 2
w._saved_files = []
check('time estimate includes index pages and remaining pages',
      abs(w._estimate_seconds() - 10.0) < 1e-6, w._estimate_seconds())
w._saved_files = [(1, 'fake')]
check('time estimate drops a saved page',
      abs(w._estimate_seconds() - 8.0) < 1e-6, w._estimate_seconds())

fresh_tm()
w._page_attempts = 1
w._tm_on_index(TM_INDEX_1)
check('index load resets a prior failed retry even with more index pages',
      w._page_attempts == 0, w._page_attempts)

fresh_tm()
w._page_html = RL
w._on_got_tm_page()
check('threadmarks run handles a rate limit',
      'Rate limited' in w.status_label.text(), w.status_label.text())

# An unrecoverable page load must fall back to the whole thread, not abort.
class _FakeTmBrowser:
    def __init__(self):
        self.current = ''
        self.urls = []
    def setUrl(self, qurl):
        self.current = qurl.toString()
        self.urls.append(self.current)
    def url(self):
        return QUrl(self.current or 'about:blank')

fresh_tm()
w._tm_mode = True
w._tm_phase = 'index'
w._page_attempts = archiver.LOAD_ATTEMPTS - 1
_old_browser = w.browser
_fake_browser = _FakeTmBrowser()
w.browser = _fake_browser
try:
    w._handle_tm_failure('Load failed', load_failure=True)
finally:
    w.browser = _old_browser
check('threadmarks load failure falls back instead of aborting',
      w._tm_mode is False and w._pending_archive is True
      and not finalized and _fake_browser.urls == [w._base_url_str],
      (w._tm_mode, w._pending_archive, finalized, _fake_browser.urls))
check('threadmarks fallback status says it keeps threadmarks',
      'downloading the whole thread' in w.status_label.text()
      and 'keeping threadmarks' in w.status_label.text(), w.status_label.text())

# The built file keeps only threadmarked posts and counts the saved pages.
import tempfile
import shutil
fin_dir = tempfile.mkdtemp(prefix='guards_fin_')
p1 = os.path.join(fin_dir, 'p1.html')
p2 = os.path.join(fin_dir, 'p2.html')
with open(p1, 'w', encoding='utf-8') as f:
    f.write(TM_THREAD)
with open(p2, 'w', encoding='utf-8') as f:
    f.write(MENTIONS_CF)
w._reset_archive_state()
w._tm_mode = True
w._thread_title = 'Some Thread'
w._base_url_str = 'https://f.example/threads/some-thread.12345/'
w._saved_files = [(1, p1), (2, p2)]
w.chk_tm_only.setChecked(True)
w.__dict__.pop('_finalize_archive', None)  # undo the save-path test stub
exported = {}
w._export_archive = lambda html_out, posts, fmts, base_path: exported.update(
    {'html': html_out, 'posts': posts, 'fmts': fmts, 'base': base_path})
_orig_dialog = archiver.QFileDialog.getSaveFileName
archiver.QFileDialog.getSaveFileName = lambda *a, **k: (os.path.join(fin_dir, 'out.htm'), '')
try:
    w._finalize_archive()
finally:
    archiver.QFileDialog.getSaveFileName = _orig_dialog
    w.chk_tm_only.setChecked(False)
check('final archive keeps only threadmarked posts',
      [p['id'] for p in exported.get('posts', [])] == ['post-1'], exported.get('posts'))
check('final archive reports the saved pages',
      'Pages: 2' in exported.get('html', ''), exported.get('html', '')[:400])
check('final archive reports the kept posts',
      'Posts: 1' in exported.get('html', ''))
shutil.rmtree(fin_dir, ignore_errors=True)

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
