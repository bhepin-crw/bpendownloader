# Build rules

These rules apply to every edit to this project, including `archiver.py`, the PyInstaller spec, tests, README, plan files, and HTML mockups. The current source code is the source of truth. Do not invent XenForo markup, class names, categories, URL patterns, behavior, or UI. Do not rewrite existing output to match assumptions.

## Before editing

- Read the relevant functions in `archiver.py` and the matching checks in `guards_check.py` / `ui_check.py`.
- Treat existing selectors, CSS, JavaScript, output HTML, filenames, and status strings as authoritative unless the user explicitly asks to change them.
- If a XenForo element, threadmark category, URL format, or behavior is not present in `archiver.py`, the tests, README, or a real captured page, do not add it. Ask first.
- Keep planned features in the plan/mockup until implementation is explicitly requested. Do not silently add planned features to `archiver.py`.

## XenForo extraction truth

- Post containers: `article.message--post, article.js-post` in `extract_posts_from_html`.
- Post body: `.bbWrapper`. Strip only the tags/selectors listed in `extract_posts_from_html` and `_epub_clean`.
- Author: `.message-name .username, .message-user .username, .u-xfUsername, [data-author]`.
- Post id: `id` or `data-postid`.
- Date: `time` then `.u-dt`.
- Threadmark category: only from SV Threadmarks markup already parsed (`hasThreadmark` class and `label[for^="threadmark-"]`). Threadmark title: `.threadmarkLabel`.
- Thread page count: `.pageNav` through `page_count_from_html`.
- Thread/page URLs: use existing `thread_url_from_browser`, `page_url`, `threadmarks_index_url`, `parse_threadmarks_index`.
- Do not add guessed XenForo selectors, endpoints, search routes, filters, or category names.

## XenForo quote truth

- XenForo BBCode quote format: `[QUOTE="Name, post: 128356313, member: 44955"]...[/QUOTE]`. `post` is the numeric post id, `member` is the quoted author's numeric user id, and `, expand:full` is optional. Do not use `date` in quote BBCode.
- Captured rendered XenForo quote blocks use `blockquote` with classes `bbCodeBlock bbCodeBlock--expandable bbCodeBlock--quote js-expandWatch` and data attributes:
  - `data-quote="Name"`
  - `data-source="post: 128356313"`
  - `data-attributes="member: 44955"`
- Quote attribution markup is `.bbCodeBlock-title` containing `a.bbCodeBlock-sourceJump` with `data-xf-click="attribution"`, `data-content-selector="#post-128356313"`, and a live post href such as `/goto/post?id=128356313` (or the forum post route).
- Preserve these data attributes when reading existing quotes and when emitting QUOTE MANAGEMENT BBCode; nested quotes keep their own attributes.
- In archive HTML, quote attribution hrefs must be absolute live URLs on the forum host, not relative hrefs that break when the file is opened locally. Resolve from the captured href/page URL; do not guess cross-thread URLs from the current thread.
- Do not replace captured quote HTML with invented simplified blockquotes or lose `post`/`member` ids.

## Archive HTML threadmark UI truth

In `build_archive_html`:

- Categories are collected only from `p['threadmark']` values present in the extracted posts, in first-seen order, skipping empty values.
- The filter bar is rendered only when at least one category exists.
- Markup is `<div class="tm-filter" id="tm-filter">` with buttons `<button type="button" data-cat="...">...</button>`.
- The first button is always `All` with `data-cat="all"` and class `active`.
- Every other button label and `data-cat` value is the exact extracted category string, HTML-escaped. Never hardcode `OOC`, `IC`, or any other category names.
- Each post carries `data-category="<category>"`. The existing filter JavaScript hides posts by comparing `data-category` with the pressed button's `data-cat`.
- The badge line renders `<span class="threadmark-badge">Category: Title</span>` only when the post has a threadmark category.
- Do not rename or replace `.toolbar`, `.tm-filter`, `#tm-filter`, `.post`, `data-category`, `.post-author`, `.post-date`, `.post-id`, `.threadmark-badge`, `.threadmark-line`, or the existing filter variable names when adding features.
- When adding another filter (for example By user), it must combine with the existing category filter, not overwrite its display result.

## Build separation and planned features

- Blue (`xenoforo-thread-archiver.exe`) final archive HTML must never contain quote manager tools: no post checkmarks, no Quote buttons, no QUOTE MANAGEMENT page, no quote copy/save buttons, and no moderation-only switch button.
- Green (`xenoforo-thread-sequential-downloader.exe`) is the only build allowed to output the Moderation tools / QUOTE MANAGEMENT UI in final HTML.
- By user filtering appears in final HTML for both builds. In Green it must keep post checkmarks and checked state.
- Page range inputs are compact number boxes. Use the thread page count detected from `.pageNav` as max pages and cap both boxes to 1..max detected pages. 0 or invalid input becomes 1 in the first box and max detected pages in the second box. Validate from <= to after clamping.
- Do not add planned features to `archiver.py` unless implementation is explicitly requested.

## Mockups and examples

- Mockups must use the real class names, button structure, labels, and behavior from `archiver.py`.
- Use only real extracted category values in examples. The test fixture `TM_POST` in `guards_check.py` extracts category `Threadmarks`; do not invent `OOC`/`IC` categories or an `All OOC IC` filter row.
- If a mockup needs multiple categories, label them from real XenForo threadmark category names already documented in README (for example `Threadmarks`, `Sidestory`, `Apocrypha`, `Media`, `Informational`), or use only `Threadmarks`.
- Mockups are demonstration files and must not be treated as implemented behavior.
- Do not change `archiver.py` output while correcting a mockup unless separately asked.

## Build and test protection

- Both EXEs build from the same `archiver.py`; only splash/theme selection differs by `XFA_SPLASH`.
- Existing tests (`guards_check.py`, `ui_check.py`, `bbcode_check.py`, `layout_check.py`) must stay passing. Add checks for every behavior change.
- Do not remove existing checks or weaken assertions to make a change pass.
- No console window (`console=False`), single EXE, no Python/pip/PowerShell calls from the app.
- Keep version `APP_VERSION` consistent across window titles, archive footer, and release metadata.
- After any source edit: compile, run `guards_check.py`, build both variants, deploy using the backup rotation in project notes, and verify both windows and themes.
