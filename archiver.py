#!/usr/bin/env python3
"""XenForo Thread Archiver - Embedded Browser (PyQt6 QWebEngineView).

Browser is EMBEDDED inside the app window. You solve Cloudflare/CAPTCHA there.
Pages saved via runJavaScript callback. No WebChannel bridge.
"""

import os
import random
import re
import sys
import time
import datetime
import threading
from urllib.parse import urlparse, urlunparse, parse_qs, parse_qsl, urlencode, urljoin
import tempfile
import shutil
import io
import uuid
import zipfile
import mimetypes
import html as htmllib
import urllib.request
from concurrent.futures import ThreadPoolExecutor

# Set up WebEngine process path BEFORE importing PyQt6 (critical for PyInstaller)
if getattr(sys, 'frozen', False):
    _base = sys._MEIPASS
else:
    import PyQt6
    _base = os.path.dirname(PyQt6.__file__)
_webengine_proc = None
for _candidate in (
    os.path.join(_base, 'Qt6', 'bin', 'QtWebEngineProcess.exe'),
    os.path.join(_base, 'PyQt6', 'Qt6', 'bin', 'QtWebEngineProcess.exe'),
):
    if os.path.exists(_candidate):
        _webengine_proc = _candidate
        break
if _webengine_proc:
    os.environ['QTWEBENGINEPROCESS_PATH'] = _webengine_proc

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLineEdit, QPushButton, QLabel, QFileDialog, QMessageBox,
    QProgressBar, QStyleFactory, QStyle, QSizePolicy, QCheckBox,
    QStyleOptionButton
)
from PyQt6.QtCore import QUrl, Qt, QTimer, QRect, QPoint, QSize, QLockFile, QDir
from PyQt6.QtGui import QPainter, QColor, QBrush, QPen, QFont, QIcon, QPixmap, QPainterPath
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWebEngineCore import QWebEnginePage

from bs4 import BeautifulSoup

# Internal safety ceiling - not user visible. Guards a mis-detected page count.
PAGE_CEILING = 5000

# App version, shown in the archived footer.
APP_VERSION = '1.4'

# Random pause between pages (ms). One value is drawn per page.
DELAY_MIN_MS = 1500
DELAY_MAX_MS = 2500
DELAY_MID_MS = (DELAY_MIN_MS + DELAY_MAX_MS) // 2

# Per-page watchdog: a page that has not finished loading in this time is a failure.
PAGE_TIMEOUT_MS = 60000

# Failure policy. LOAD = a page that will not load. CONTENT = a page that is
# not a thread page (Cloudflare interstitial, block page, zero posts).
LOAD_ATTEMPTS = 2       # 1 retry, then the run stops
CONTENT_ATTEMPTS = 4    # 3 auto-retries with backoff, then manual [RESUME]
RETRY_BACKOFF_MS = (5000, 15000, 30000)
RATE_LIMIT_BACKOFF_MS = (30000, 60000, 120000, 300000)
RATE_LIMIT_DELAY_FACTOR = 2
RATE_LIMIT_DELAY_PAGES = 5

# A thread at least this long asks for confirmation before the run starts.
LONG_RUN_PAGES = 200

# Fallback per-page cycle estimate (seconds) when nothing has been measured yet.
DEFAULT_PAGE_SECONDS = 3.5

UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36')

# Theme colour sets. The EXE file name picks the theme: the sequential
# downloader build is green, the archiver build is Royale Energy Blue.
ROYALE_THEME = {
    'body_top': '#4a8fe0', 'body_bot': '#1a4f9e', 'body_border': '#08295f',
    'title_top': '#6aa7ea', 'title_bot': '#0f3f8f', 'title_edge': '#08295f',
    'title_btn_hover': '#4a90e2',
    'heading_text': '#ffffff', 'label_text': '#ffffff', 'title_text': '#ffffff',
    'dim_text': '#dbe9ff', 'status_text': '#dbe9ff',
    'ok_text': '#7fc97f', 'err_text': '#e86a6a',
    'focus': '#6aa7ea',
    'pri_top': '#6aa7ea', 'pri_bot': '#14489c', 'pri_edge': '#0f3f8f',
    'pri_hover_top': '#8cc0f5', 'pri_hover_bot': '#2f6fc0',
    'sec_top': '#c3d5ea', 'sec_bot': '#9fb6d4', 'sec_edge': '#7f9abf',
    'sec_hover_top': '#d8e6f6', 'sec_hover_bot': '#b3c7e2', 'sec_text': '#16355e',
    'open_top': '#7ab4f2', 'open_bot': '#1a5fb5',
    'open_hover_top': '#9ccdf7', 'open_hover_bot': '#2f6fc0',
    'dis_text': '#6b7f99', 'dis_top': '#cfdae8', 'dis_bot': '#b9c8dc',
    'dis_edge': '#9fb6d4',
}

GREEN_THEME = {
    'body_top': '#ece9d8', 'body_bot': '#ece9d8', 'body_border': '#7a7a7a',
    'title_top': '#4f9b4f', 'title_bot': '#2f6b34', 'title_edge': '#1e4d23',
    'title_btn_hover': '#357a3b',
    'heading_text': '#000000', 'label_text': '#000000', 'title_text': '#ffffff',
    'dim_text': '#404040', 'status_text': '#4a4a4a',
    'ok_text': '#2f6b34', 'err_text': '#a33a3a',
    'focus': '#3f8f43',
    'pri_top': '#4f9b4f', 'pri_bot': '#2f6b34', 'pri_edge': '#357a3b',
    'pri_hover_top': '#5ab35e', 'pri_hover_bot': '#357a3b',
    'sec_top': '#f0f0f0', 'sec_bot': '#d8d8d8', 'sec_edge': '#e0e0e0',
    'sec_hover_top': '#f8f8f8', 'sec_hover_bot': '#e0e0e0', 'sec_text': '#000000',
    'open_top': '#5ab35e', 'open_bot': '#2f6b34',
    'open_hover_top': '#6ac46e', 'open_hover_bot': '#3f7a44',
    'dis_text': '#808080', 'dis_top': '#f0f0f0', 'dis_bot': '#e0e0e0',
    'dis_edge': '#c0c0c0',
}

_COLORS = ROYALE_THEME


def btn_primary(c=None):
    c = c or _COLORS
    return '''
    QPushButton {
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 %(pri_top)s, stop:1 %(pri_bot)s);
        color: #ffffff;
        border: 2px outset %(pri_edge)s;
        padding: 6px 12px; font: bold 8pt Tahoma;
        min-width: 80px;
    }
    QPushButton:hover {
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 %(pri_hover_top)s, stop:1 %(pri_hover_bot)s);
    }
    QPushButton:pressed {
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 %(pri_bot)s, stop:1 %(pri_edge)s);
        border: 2px inset %(pri_edge)s;
    }
    QPushButton:disabled {
        color: %(dis_text)s;
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 %(dis_top)s, stop:1 %(dis_bot)s);
        border: 2px outset %(dis_edge)s;
    }
''' % c


def btn_secondary(c=None):
    c = c or _COLORS
    return '''
    QPushButton {
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 %(sec_top)s, stop:1 %(sec_bot)s);
        color: %(sec_text)s;
        border: 2px outset %(sec_edge)s;
        padding: 6px 12px; font: 8pt Tahoma;
        min-width: 70px;
    }
    QPushButton:hover {
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 %(sec_hover_top)s, stop:1 %(sec_hover_bot)s);
    }
    QPushButton:pressed {
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 %(sec_bot)s, stop:1 %(sec_top)s);
        border: 2px inset %(sec_edge)s;
    }
    QPushButton:disabled {
        color: %(dis_text)s;
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 %(dis_top)s, stop:1 %(dis_bot)s);
        border: 2px outset %(dis_edge)s;
    }
''' % c


# OPEN button states: taskbar blue while a valid URL sits in the input box,
# muted while the URL is loaded (or the input is empty/invalid).
def btn_open_active(c=None):
    c = c or _COLORS
    return '''
    QPushButton {
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 %(open_top)s, stop:1 %(open_bot)s);
        color: #ffffff;
        border: 2px outset %(pri_edge)s;
        padding: 6px 12px; font: bold 8pt Tahoma;
        min-width: 100px;
    }
    QPushButton:hover {
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 %(open_hover_top)s, stop:1 %(open_hover_bot)s);
    }
    QPushButton:pressed {
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 %(open_bot)s, stop:1 %(pri_edge)s);
        border: 2px inset %(pri_edge)s;
    }
    QPushButton:disabled {
        color: %(dis_text)s;
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 %(dis_top)s, stop:1 %(dis_bot)s);
        border: 2px outset %(dis_edge)s;
    }
''' % c


def btn_open_inactive(c=None):
    c = c or _COLORS
    return '''
    QPushButton {
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 %(sec_top)s, stop:1 %(sec_bot)s);
        color: %(sec_text)s;
        border: 2px outset %(sec_edge)s;
        padding: 6px 12px; font: 8pt Tahoma;
        min-width: 100px;
    }
    QPushButton:hover {
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 %(sec_hover_top)s, stop:1 %(sec_hover_bot)s);
    }
    QPushButton:pressed {
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 %(sec_bot)s, stop:1 %(sec_top)s);
        border: 2px inset %(sec_edge)s;
    }
    QPushButton:disabled {
        color: %(dis_text)s;
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 %(dis_top)s, stop:1 %(dis_bot)s);
        border: 2px outset %(dis_edge)s;
    }
''' % c


def build_stylesheet(c=None):
    c = c or _COLORS
    return '''
            /* Main window - XP theme body */
            QMainWindow {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 %(body_top)s, stop:1 %(body_bot)s);
            }
            #mainContainer {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 %(body_top)s, stop:1 %(body_bot)s);
                border: 2px solid %(body_border)s;
                border-radius: 6px;
            }
            #titleBar {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 %(title_top)s, stop:1 %(title_bot)s);
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
                border-bottom: 1px solid %(title_edge)s;
            }
            QLabel {
                color: %(label_text)s;
                font: 8pt Tahoma;
            }
            QCheckBox {
                color: %(label_text)s;
                font: 8pt Tahoma;
            }
            QLineEdit {
                background: #ffffff;
                color: #000000;
                border: 2px inset #7a7a7a;
                padding: 4px 6px;
                font: 8pt Tahoma;
            }
            QLineEdit:focus { border: 2px inset %(focus)s; }
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 %(sec_top)s, stop:1 %(sec_bot)s);
                color: %(sec_text)s;
                border: 2px outset %(sec_edge)s;
                padding: 4px 12px;
                font: 8pt Tahoma;
                min-width: 70px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 %(sec_hover_top)s, stop:1 %(sec_hover_bot)s);
            }
            QPushButton:pressed {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 %(sec_bot)s, stop:1 %(sec_top)s);
                border: 2px inset %(sec_edge)s;
            }
            QPushButton:disabled {
                color: %(dis_text)s;
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 %(dis_top)s, stop:1 %(dis_bot)s);
            }
            QProgressBar {
                border: 2px inset #7a7a7a;
                background: #ffffff;
                color: #000000;
                border-radius: 2px;
                text-align: center;
                font: 8pt Tahoma;
            }
            QProgressBar::chunk {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 %(title_top)s, stop:1 %(title_bot)s);
                border-radius: 1px;
            }
            QWidget#titleBar {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 %(title_top)s, stop:1 %(title_bot)s);
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
                border-bottom: 1px solid %(title_edge)s;
            }
            QWidget#mainContainer {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 %(body_top)s, stop:1 %(body_bot)s);
                border: 2px solid %(body_border)s;
                border-radius: 6px;
            }
        ''' % c


def apply_theme(name):
    """Select the colour set for this build."""
    global _COLORS
    _COLORS = GREEN_THEME if name == 'green' else ROYALE_THEME
    return _COLORS


class OutlineCheckBox(QCheckBox):
    """Checkbox whose selected label gets a black outline."""

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self.isChecked() or not self.text():
            return
        opt = QStyleOptionButton()
        self.initStyleOption(opt)
        rect = self.style().subElementRect(
            QStyle.SubElement.SE_CheckBoxContents, opt, self)
        if not rect.isValid() or rect.isEmpty():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setFont(self.font())
        metrics = painter.fontMetrics()
        baseline = rect.y() + (rect.height() - metrics.height()) // 2 + metrics.ascent()
        path = QPainterPath()
        path.addText(rect.x(), baseline, self.font(), self.text())
        pen = QPen(QColor('#000000'), 2.0)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.strokePath(path, pen)
        painter.fillPath(path, QColor(_COLORS['label_text']))

ARCHIVE_CSS_TEMPLATE = r"""
:root { --bg: {{bg}}; --panel: {{panel}}; --line: {{line}}; --text: {{text}}; --muted: {{muted}}; --accent: {{accent}}; --accent-hover: {{accent_hover}}; --on-accent: {{on_accent}}; --link: {{link}}; --code-bg: {{code_bg}}; --focus: {{focus}}; --font: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif; --size: 14px; }
html.light { --bg: {{lbg}}; --panel: {{lpanel}}; --line: {{lline}}; --text: {{ltext}}; --muted: {{lmuted}}; --accent: {{laccent}}; --accent-hover: {{laccent_hover}}; --on-accent: {{lon_accent}}; --link: {{llink}}; --code-bg: {{lcode_bg}}; --focus: {{lfocus}}; }
* { box-sizing: border-box; }
html { background: var(--bg); color: var(--text); font-family: var(--font); font-size: var(--size); line-height: 1.45; }
body { max-width: 900px; margin: 24px auto; padding: 0 16px; }
header { border-bottom: 1px solid var(--line); padding-bottom: 6px; margin-bottom: 8px; }
h1 { font-size: 17px; margin: 0 0 4px; letter-spacing: 0.4px; text-transform: uppercase; }
.meta { color: var(--muted); font-size: 12px; }
.meta a { color: var(--link); text-decoration: underline; }
.toolbar { position: sticky; top: 0; z-index: 5; display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; margin: 0 0 8px; padding: 4px 0; border-bottom: 1px solid var(--line); background: var(--bg); }
.filters { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
main { max-height: 75vh; overflow-y: auto; padding-right: 4px; }
.toolbar .controls { display: flex; gap: 6px; align-items: center; }
.toolbar select, .toolbar button { background: var(--panel); color: var(--text); border: 1px solid var(--line); padding: 4px 8px; font: 11px var(--font); cursor: pointer; }
.toolbar button { min-width: 30px; }
.tm-filter { display: flex; gap: 6px; flex-wrap: wrap; }
.tm-filter button { background: var(--panel); color: var(--text); border: 1px solid var(--line); padding: 4px 10px; font: 11px var(--font); cursor: pointer; }
.tm-filter button:hover, .toolbar select:hover, .toolbar button:hover { border-color: var(--accent); }
.tm-filter button.active { background: var(--accent); color: var(--on-accent); border-color: var(--accent); }
.by-user { display: inline-flex; align-items: center; gap: 5px; color: var(--muted); font-size: 11px; white-space: nowrap; }
.by-user select { background: var(--panel); color: var(--text); border: 1px solid var(--line); padding: 4px 8px; font: 11px var(--font); cursor: pointer; }
.post { background: var(--panel); border: 1px solid var(--line); border-left: 3px solid var(--accent); margin: 0 0 14px; padding: 10px 14px; }
.post-head { display: flex; gap: 14px; flex-wrap: wrap; align-items: baseline; margin-bottom: 8px; font-size: 11.5px; }
.post-author { color: var(--text); font-weight: bold; }
.post-date { color: var(--muted); }
.post-id { color: var(--muted); margin-left: auto; }
.threadmark-badge { color: var(--link); border: 1px solid var(--accent); padding: 1px 6px; font-size: 10.5px; }
.threadmark-line { margin: 0 0 8px; text-align: left; }
.post-body { color: var(--text); }
.post-body a { color: var(--link); text-decoration: underline; }
.post-body img { max-width: 100%; height: auto; display: block; margin: 6px 0; }
.post-body blockquote { border-left: 2px solid var(--line); margin: 6px 0 6px 14px; padding-left: 10px; color: var(--muted); }
.post-body code, .post-body pre { background: var(--code-bg); padding: 2px 6px; font-family: inherit; font-size: 12px; }
.post-body pre { padding: 8px 10px; overflow: auto; }
.bbCodeBlock.block-collapse .block-content { display: none; }
.bbCodeBlock.block-collapse .block-collapse-header { cursor: pointer; user-select: none; }
.bbCodeBlock.block-collapse .block-collapse-header:hover { opacity: 0.85; }
.bbCodeSpoiler-content { display: none; }
.bbCodeSpoiler-button { cursor: pointer; }
.bbCodeBlock--expandable .bbCodeBlock-expandContent { max-height: 4.5em; overflow: hidden; position: relative; }
.bbCodeBlock--expandable .bbCodeBlock-expandContent:after { content: ''; position: absolute; bottom: 0; left: 0; right: 0; height: 1.4em; background: linear-gradient(to bottom, transparent, var(--panel)); pointer-events: none; }
.bbCodeBlock--expandable .bbCodeBlock-shrinkLink { display: none; }
.bbCodeBlock--expandable.expanded .bbCodeBlock-expandContent { max-height: none; }
.bbCodeBlock--expandable.expanded .bbCodeBlock-expandContent:after { display: none; }
.bbCodeBlock--expandable.expanded .bbCodeBlock-expandLink { display: none; }
.bbCodeBlock--expandable.expanded .bbCodeBlock-shrinkLink { display: block; }
.bbCodeBlock--expandable .js-expandLink, .bbCodeBlock--expandable .bbCodeBlock-shrinkLink { cursor: pointer; }
/* MODERATION */
.mod-toolbar .controls { margin-left: auto; }
.big-switch { width: 64px; height: 48px; min-width: 64px !important; padding: 3px 4px; display: inline-flex; flex-direction: column; align-items: center; justify-content: center; gap: 1px; line-height: 1; color: var(--on-accent); background: var(--accent); border-color: var(--accent); margin-left: 4px; }
.big-switch .arrow { font: bold 22px/1 var(--font); }
.big-switch .sub { font: 10px/1.1 var(--font); }
.big-switch:hover { background: var(--accent-hover); color: var(--on-accent); }
.quote-btn { border-color: var(--accent) !important; color: var(--accent) !important; font-weight: bold; }
.quote-btn:disabled { opacity: 0.45; cursor: default; border-color: var(--line) !important; color: var(--muted) !important; }
.mod-post .post-head { align-items: center; }
.post-select { display: inline-flex; align-items: center; cursor: pointer; margin-right: 2px; position: relative; }
.post-select input { position: absolute; opacity: 0; width: 0; height: 0; }
.post-select .box { width: 16px; height: 16px; border: 1px solid var(--accent); background: var(--bg); display: inline-flex; align-items: center; justify-content: center; font-size: 12px; line-height: 1; color: var(--accent); border-radius: 2px; }
.post-select input:checked + .box { background: var(--accent); color: var(--on-accent); }
.post-select input:checked + .box::after { content: "\2713"; font-weight: bold; }
.post-select input:focus-visible + .box { outline: 2px solid var(--focus); outline-offset: 1px; }
.quote-sheet { border: 1px solid var(--line); background: var(--panel); padding: 12px 14px; margin-top: 8px; }
.quote-page-head { color: var(--muted); font-size: 11.5px; margin-bottom: 8px; display: flex; justify-content: space-between; gap: 10px; }
.quote-editor { width: 100%; min-height: 320px; resize: vertical; background: var(--bg); color: var(--text); border: 1px solid var(--line); padding: 12px; font: 13px/1.5 Consolas, "Courier New", monospace; white-space: pre-wrap; }
.quote-editor:focus { outline: none; border-color: var(--accent); }
.quote-actions { display: flex; gap: 8px; margin-top: 10px; }
.quote-actions button { padding: 6px 12px; font-size: 11px; font-weight: bold; border-color: var(--accent); color: var(--accent); }
.quote-actions button:hover { background: var(--accent); color: var(--on-accent); }
.quote-actions .preview-btn { margin-left: auto; }
.quote-actions .preview-btn.active { background: var(--accent); color: var(--on-accent); }
.quote-stage { position: relative; }
.quote-stage.previewing .quote-editor { display: none; }
.quote-stage:not(.previewing) .quote-preview { display: none; }
.quote-preview { min-height: 320px; max-height: 460px; overflow-y: auto; border: 1px solid var(--line); background: var(--bg); padding: 12px 14px; line-height: 1.45; white-space: pre-wrap; }
.quote-preview .preview-quote { border-left: 3px solid var(--accent); margin: 8px 0; padding: 2px 0 2px 10px; }
.quote-preview .preview-quote .preview-quote { margin-left: 12px; border-left-color: var(--muted); }
.quote-preview .preview-attr { color: var(--muted); font-size: 11px; margin-bottom: 4px; white-space: normal; }
.quote-preview .preview-attr a { color: var(--link); text-decoration: underline; }
.quote-preview strong, .quote-preview b { font-weight: bold; }
.quote-preview em, .quote-preview i { font-style: italic; }
.quote-preview u { text-decoration: underline; }
.quote-preview s, .quote-preview del { text-decoration: line-through; }
.quote-preview ul, .quote-preview ol { margin: 4px 0 4px 22px; padding: 0; }
.quote-preview pre { margin: 4px 0; padding: 6px 8px; background: var(--code-bg); white-space: pre-wrap; }
.quote-preview code { padding: 1px 4px; background: var(--code-bg); }
.quote-preview img { max-width: 100%; }
@media print { .post-select, #mod-quote-view { display: none !important; } }
/* END MODERATION */
hr { border: none; border-top: 1px solid var(--line); margin: 16px 0; }
small { color: var(--muted); }
@media print {
  :root, html, html.light { --bg: #ffffff; --panel: #ffffff; --line: #bbbbbb; --text: #000000; --muted: #444444; --accent: #1a5c1a; --accent-hover: #1a5c1a; --on-accent: #ffffff; --link: #1a5c1a; --code-bg: #f0f0f0; }
  html, body { background: #ffffff !important; color: #000000 !important; }
  body { max-width: none; margin: 0; padding: 0; }
  .toolbar, header .meta { display: none !important; }
  main { max-height: none !important; overflow: visible !important; padding-right: 0; }
  .post { break-inside: avoid; page-break-inside: avoid; border: 1px solid #bbbbbb; border-left: 3px solid #444444; margin: 0 0 10px; background: #ffffff; }
  .post-body a, .meta a { color: #000000 !important; }
  .post-body img { max-width: 100% !important; height: auto !important; }
  .post-body code, .post-body pre { background: #f0f0f0; color: #000000; }
  .bbCodeSpoiler-content, .bbCodeBlock.block-collapse .block-content { display: block !important; }
  .bbCodeBlock--expandable .bbCodeBlock-expandContent { max-height: none !important; }
  .bbCodeBlock--expandable .bbCodeBlock-expandContent:after,
  .bbCodeBlock--expandable .js-expandLink,
  .bbCodeBlock--expandable .bbCodeBlock-shrinkLink { display: none !important; }
}
"""

ARCHIVE_PALETTES = {
    'green': {
        'bg': '#07130d', 'panel': '#0c2015', 'line': '#1b3b28', 'text': '#e6f4ea',
        'muted': '#8fb39d', 'accent': '#4CAF50', 'accent_hover': '#66d46a',
        'on_accent': '#07130d', 'link': '#66d978', 'code_bg': '#0a1a11', 'focus': '#6aa7ea',
        'lbg': '#eef7ef', 'lpanel': '#ffffff', 'lline': '#c8e0cc', 'ltext': '#12261a',
        'lmuted': '#526d59', 'laccent': '#2e7d32', 'laccent_hover': '#3f9a45',
        'lon_accent': '#ffffff', 'llink': '#2e7d32', 'lcode_bg': '#e6efe7', 'lfocus': '#1f6fd0',
    },
    'blue': {
        'bg': '#071426', 'panel': '#0c2038', 'line': '#1b3b67', 'text': '#e8f0fb',
        'muted': '#8fa7c9', 'accent': '#3b8fe8', 'accent_hover': '#5aa9ff',
        'on_accent': '#ffffff', 'link': '#66b3ff', 'code_bg': '#0a1a2e', 'focus': '#6aa7ea',
        'lbg': '#eef4fc', 'lpanel': '#ffffff', 'lline': '#c7d8ec', 'ltext': '#10233b',
        'lmuted': '#516a86', 'laccent': '#1f6fd0', 'laccent_hover': '#3b8fe8',
        'lon_accent': '#ffffff', 'llink': '#1f6fd0', 'lcode_bg': '#e2ecf8', 'lfocus': '#1f6fd0',
    },
}


def archive_css(theme='green', moderation=True):
    palette = ARCHIVE_PALETTES.get(theme, ARCHIVE_PALETTES['green'])
    css = ARCHIVE_CSS_TEMPLATE
    if not moderation:
        a = css.find('/* MODERATION */')
        b = css.find('/* END MODERATION */')
        if a >= 0 and b >= 0:
            css = css[:a] + css[b + len('/* END MODERATION */'):]
    for key, value in palette.items():
        css = css.replace('{{%s}}' % key, value)
    return css


CSS = archive_css('green')


def escape(s):
    s = str(s or '')
    return (s.replace('&', '&amp;')
             .replace('<', '&lt;')
             .replace('>', '&gt;')
             .replace('"', '&quot;')
             .replace("'", '&#039;'))


def slugify(url):
    try:
        u = urlparse(url)
        # Drop a /page-N/ tail so a multi page run still names the thread.
        path = re.sub(r'/page-\d+/?$', '/', u.path)
        m = re.search(r'/threads/([^/?]+?)(?:\.\d+)?/?$', path)
        return (m.group(1) if m else 'thread')
    except Exception:
        return 'thread'


class ArchiverError(Exception):
    pass


def exe_name():
    """Lower-case file name of the running executable."""
    if getattr(sys, 'frozen', False):
        return os.path.basename(sys.executable or '').lower()
    return os.path.basename(sys.argv[0] if sys.argv else '').lower()


def is_sequential_build():
    return ('sequential' in exe_name() or 'downloader' in exe_name()
            or 'manager' in exe_name())


def app_version():
    return APP_VERSION + 'm' if is_sequential_build() else APP_VERSION


def app_heading():
    """In-window heading. The EXE file name selects the product label, so the
    archiver build and the manager build are separate files that never
    overwrite each other."""
    if is_sequential_build():
        return 'Xenforo Thread Manager'
    return "Bluepencil's XenForo Thread Archiver"


def app_window_title():
    """Window title and title bar caption. Follows the same file name rule."""
    if is_sequential_build():
        return 'Xenforo Thread Manager v.%s' % app_version()
    return 'XenForo Thread Archiver v.%s' % app_version()


def app_footer_name():
    if is_sequential_build():
        return 'Xenforo Thread Manager'
    return 'xenoforo-thread-archiver'


CHANGELOG = '''--------------------
Data scraping is bad. But AO3 going down also proves the necessity of readers being able to keep offline copies of their favorite works. Don't abuse this. 

1.0
First release.

1.1 
Added threadmark functionality to filter between All - Threadmarks - Sidestory - Media - Informational - etc. 
Added font selector
Added bright and dark modes

1.2
Threadmarks only now reads the threadmarks index and downloads just the pages that hold threadmarked posts, with a threadmark page/time estimate.

1.3
Fixed threadmarks-only runs stopping on a failed page load. They now retry, then fall back to downloading the whole thread and keeping only threadmarked posts. Also ignores foreign/global threadmark index links, strips post fragments from page links, follows rel=next pagination, and resets retry counts on successful index pages.

1.4
Blue build is XenForo Thread Archiver v.1.4. Green build is renamed Xenforo Thread Manager v.1.4m.
--------------------'''


# The sequential downloader file is green, the archiver file is Royale blue.
apply_theme('green' if is_sequential_build() else 'royale')


THREAD_PATH_RE = re.compile(r'^(?P<root>.*/threads/[^/]+?)(?:/page-(?P<page>\d+))?$', re.I)


def thread_url_from_browser(url):
    """(thread root URL, page number) when the URL is a XenForo thread page.

    Returns ('', 0) for a forum directory, a board index, or any other page -
    that is the fail condition for archiving."""
    if not url:
        return '', 0
    try:
        u = urlparse(url)
    except ValueError:
        return '', 0
    if not u.scheme or not u.netloc:
        return '', 0
    path = u.path.rstrip('/')
    m = THREAD_PATH_RE.match(path)
    if not m:
        return '', 0
    root = m.group('root')
    page = int(m.group('page')) if m.group('page') else 1
    q = parse_qs(u.query)
    if q.get('page'):
        try:
            page = max(1, int(q['page'][0]))
        except (TypeError, ValueError):
            pass
    return urlunparse((u.scheme, u.netloc, root + '/', '', '', '')), page


# A link to a thread page: /threads/<slug>.<id>[/page-N]
THREAD_LINK_RE = re.compile(r'^/threads/([^/]+?)(?:/page-(\d+))?/?$')


def _thread_key(path):
    """'slug.id' for a /threads/<slug>.<id> path, '' if it is not a thread."""
    m = THREAD_LINK_RE.match(path or '')
    return m.group(1) if m else ''


def page_count_from_html(html, thread_root=''):
    """Real page count, taken from the thread's own pagination only.

    Links inside posts, profiles and menus are ignored - a post body may
    link to any page number on any thread."""
    soup = BeautifulSoup(html, 'html.parser')
    pages = {1}

    # The thread's page navigation. Only leaf text counts - the container
    # elements glue the numbers together ("1" "2" "584" -> "12584").
    for nav in soup.select('.pageNav, .pageNav-page, .pageNav-jump'):
        for el in nav.find_all(True):
            if el.find(True) is None:
                text = (el.get_text(strip=True) or '')
                if re.fullmatch(r'\d+', text):
                    pages.add(int(text))
        for a in nav.select('a[href]'):
            href = a.get('href') or ''
            m = re.search(r'(?:[?&]page=|page-)(\d+)', href)
            if m:
                pages.add(int(m.group(1)))

    # Fallback for themes without .pageNav: only links to THIS thread.
    if len(pages) == 1:
        cands = []
        link = soup.find('link', rel='canonical')
        if link is not None and link.get('href'):
            cands.append(link.get('href'))
        if thread_root:
            cands.append(thread_root)
        key = ''
        for c in cands:
            key = _thread_key(urlparse(c).path)
            if key:
                break
        if not key:
            for a in soup.select('a[href]'):
                key = _thread_key(urlparse(a.get('href') or '').path)
                if key:
                    break
        if key:
            for a in soup.select('a[href]'):
                m = THREAD_LINK_RE.match(urlparse(a.get('href') or '').path)
                if m and m.group(1) == key and m.group(2):
                    pages.add(int(m.group(2)))

    return min(max(pages), PAGE_CEILING)


def thread_title_from_html(html):
    soup = BeautifulSoup(html, 'html.parser')
    h = soup.select_one('h1.p-title-value, h1')
    if h:
        return h.get_text(strip=True)
    t = soup.select_one('title')
    if t:
        return re.sub(r'\s*[-|]\s*.*$', '', t.get_text(strip=True))
    return 'Thread'


# A link to a post: /post-<id>, #post-<id> or the /posts/<id>/ route.
POST_LINK_RE = re.compile(r'(?:/post-|#post-|/posts/)(\d+)')
# A threadmarks index page or category tab: .../threadmarks[...].
TM_INDEX_RE = re.compile(r'/threadmarks(?:/|$)', re.I)


def post_id_of(value):
    """Numeric post id from 'post-123', '123' or a post URL. '' when absent."""
    m = re.search(r'(\d+)', str(value or ''))
    return m.group(1) if m else ''


def threadmarks_index_url(thread_root):
    """.../threads/<slug>.<id>/ -> .../threads/<slug>.<id>/threadmarks/"""
    u = urlparse(thread_root or '')
    path = re.sub(r'/page-\d+/?$', '', u.path).rstrip('/')
    if not path:
        return ''
    return urlunparse((u.scheme, u.netloc, path + '/threadmarks/', '', '', ''))


def _tm_thread_key(path):
    """'<slug>.<id>' from a /threads/<slug>.<id>/... path, '' otherwise."""
    m = re.match(r'^/threads/([^/]+)(?:/|$)', path or '')
    return m.group(1) if m else ''


def _tm_index_key(url):
    """Canonical same-thread threadmarks index URL ('' if not one).

    Keeps category and page query parameters, drops fragments and wrapper
    fragments, and normalizes a trailing slash so each index page is visited
    once."""
    u = urlparse(url or '')
    if not u.scheme or not u.netloc:
        return ''
    if not re.match(r'^/threads/[^/]+/threadmarks(?:/page-\d+)?/?$', u.path, re.I):
        return ''
    qsl = [(k, v) for k, v in parse_qsl(u.query, keep_blank_values=True)
           if k.lower() not in ('hide_wrapper', 'wrapper')]
    qsl.sort()
    path = u.path.rstrip('/')
    return urlunparse((u.scheme, u.netloc, path, '', urlencode(qsl), ''))


def _tm_same_thread(url, page_url, thread_key):
    """True when url is on the same host/thread as the index page."""
    try:
        u = urlparse(url)
        p = urlparse(page_url)
    except ValueError:
        return False
    if u.netloc.lower() != p.netloc.lower():
        return False
    key = _tm_thread_key(u.path)
    if thread_key:
        return not key or key == thread_key
    return True


def parse_threadmarks_index(html, page_url):
    """Entries and further index urls from one threadmarks index page.

    Entries are (post id, post url). The run tracks post ids, so a threadmark
    listed twice (category tabs, overlapping index pages) is downloaded once.
    Only this thread's own threadmarks index links are followed; the global
    /whats-new/threadmarks/ feed and other threads are ignored."""
    soup = BeautifulSoup(html, 'html.parser')
    page_u = urlparse(page_url)
    thread_key = _tm_thread_key(page_u.path)
    entries = []
    seen = set()
    index_urls = []
    index_seen = set()
    own_index = _tm_index_key(page_url)
    if own_index:
        index_seen.add(own_index)

    def add_index_url(raw):
        if not raw:
            return
        try:
            joined = urljoin(page_url, raw)
        except ValueError:
            return
        key = _tm_index_key(joined)
        if not key or key in index_seen:
            return
        if not _tm_same_thread(key, page_url, thread_key):
            return
        # The path must be this exact thread's threadmarks route.
        if thread_key and _tm_thread_key(urlparse(key).path) != thread_key:
            return
        index_seen.add(key)
        index_urls.append(key)

    for a in soup.select('a[href]'):
        href = a.get('href') or ''
        m = POST_LINK_RE.search(href)
        if m:
            try:
                target_url = urljoin(page_url, href)
            except ValueError:
                continue
            if not _tm_same_thread(target_url, page_url, thread_key):
                continue
            pid = m.group(1)
            if pid in seen:
                continue
            href_path = urlparse(href).path
            if href_path:
                target = urlparse(target_url)._replace(fragment='')
                target = urlunparse(target)
            else:
                # A bare #post-<id> link is not a page: use the post route.
                target = urljoin(page_url, '/posts/%s/' % pid)
            seen.add(pid)
            entries.append((pid, target))
            continue
        add_index_url(href)
    for link in soup.select('link[href]'):
        rel = [r.lower() for r in (link.get('rel') or [])]
        if 'next' in rel:
            add_index_url(link.get('href') or '')
    for opt in soup.select('option[value]'):
        add_index_url(opt.get('value') or '')
    return {'entries': entries, 'index_urls': index_urls}


def filter_threadmarked(posts):
    """Threadmarks only: keep posts that carry a threadmark category."""
    return [p for p in posts if (p.get('threadmark') or '').strip()]


# Cloudflare / interstitial detection. A blocked page is never counted as a page.
CHALLENGE_DOM_MARKERS = (
    'cf-challenge-form',
    'cf_chl_opt',
    'cf-turnstile',
    'challenge-platform',
    'cf-browser-verification',
    'cf-error-details',
)

CHALLENGE_PHRASE_MARKERS = (
    'enable javascript and cookies to continue',
    'verify you are human',
    'checking your browser',
    'just a moment',
)

CHALLENGE_TITLE_MARKERS = (
    'just a moment',
    'attention required',
    'checking your browser',
    'access denied',
    'forbidden',
    'error 1015',
    'error 1020',
    'ray id',
)

RATE_LIMIT_TITLE_MARKERS = (
    'too many requests',
    '429 too many',
    '529 too many',
    'error 429',
    'error 529',
    'rate limit',
    'rate limited',
    'service unavailable',
)

RATE_LIMIT_PHRASE_MARKERS = (
    'too many requests',
    'rate limit exceeded',
    'rate limited',
    'you are being rate limited',
    'please try again in',
    'try again in a few minutes',
    'error 529',
    'error 429',
)

RETRY_AFTER_RE = re.compile(
    r'(?:try again in|retry after|wait(?:\s+for)?|please wait)\s+(\d+)\s*(second|minute|hour)s?',
    re.IGNORECASE)


def parse_retry_after(html):
    """Seconds requested by a rate-limit page, or None."""
    if not html:
        return None
    text = re.sub(r'<[^>]+>', ' ', html[:20000])
    text = re.sub(r'\s+', ' ', text)
    m = RETRY_AFTER_RE.search(text)
    if not m:
        return None
    n = int(m.group(1))
    unit = m.group(2).lower()
    if unit.startswith('minute'):
        n *= 60
    elif unit.startswith('hour'):
        n *= 3600
    return n


def inspect_page(html):
    """One parse: flag an interstitial / block page and count real posts."""
    out = {'challenge': False, 'rate_limited': False, 'retry_after': None,
           'posts': 0, 'title': '', 'marker': None}
    if not html or len(html) < 100:
        out['challenge'] = True
        out['marker'] = 'empty/too-short html'
        return out
    try:
        soup = BeautifulSoup(html, 'html.parser')
        title = (soup.title.get_text(strip=True) if soup.title else '')
        posts = len(soup.select('article.message--post, article.js-post'))
    except Exception:
        out['challenge'] = True
        out['marker'] = 'parse error'
        return out
    out['title'] = title
    out['posts'] = posts

    # Chrome only: drop posts and links so a marker word inside a post body or
    # a link URL cannot masquerade as a Cloudflare interstitial.
    try:
        chrome = BeautifulSoup(html, 'html.parser')
        for tag in chrome.select('article, a, script'):
            tag.decompose()
        low = str(chrome).lower()
    except Exception:
        low = html.lower()

    for marker in CHALLENGE_DOM_MARKERS:
        if marker in low:
            out['challenge'] = True
            out['marker'] = marker
            return out
    if posts == 0:
        head = html.lower()[:3000]
        t_low = title.lower()
        for marker in RATE_LIMIT_PHRASE_MARKERS:
            if marker in head:
                out['rate_limited'] = True
                out['marker'] = marker
                out['retry_after'] = parse_retry_after(html)
                return out
        for marker in RATE_LIMIT_TITLE_MARKERS:
            if marker in t_low:
                out['rate_limited'] = True
                out['marker'] = marker
                out['retry_after'] = parse_retry_after(html)
                return out
        for marker in CHALLENGE_PHRASE_MARKERS:
            if marker in head:
                out['challenge'] = True
                out['marker'] = marker
                return out
        for marker in CHALLENGE_TITLE_MARKERS:
            if marker in t_low:
                out['challenge'] = True
                out['marker'] = marker
                break
    return out


def extract_posts_from_html(html, page_url):
    soup = BeautifulSoup(html, 'html.parser')
    for tag in soup(('script', 'style', 'link', 'iframe', 'nav', 'header', 'footer', 'aside',
                     '.u-xfAd', '.p-nav', '.p-header', '.p-footer', '.p-page-title', '.pageNav',
                     '.button', 'input', 'form')):
        tag.decompose()
    posts = []
    for art in soup.select('article.message--post, article.js-post'):
        content = art.select_one('.bbWrapper')
        if not content:
            continue
        for tag in content(['script', 'style']):
            tag.decompose()
        for sel in ('.u-xfAd', '.signature', '.u-ignore'):
            for el in content.select(sel):
                el.decompose()
        author_el = art.select_one('.message-name .username, .message-user .username, .u-xfUsername, [data-author]')
        author = author_el.get_text(strip=True) if author_el else 'Unknown'
        member_id = ''
        for el in (author_el, art.select_one('.message-name a.username, .message-user a.username')):
            if not el:
                continue
            for attr in ('data-user-id', 'data-member-id'):
                if el.get(attr):
                    member_id = re.sub(r'\D', '', str(el.get(attr)))
                    break
            if not member_id:
                hm = re.search(r'/members/(?:[^/?#]+\.)?(\d+)', el.get('href') or '')
                if hm:
                    member_id = hm.group(1)
            if member_id:
                break
        time_el = art.select_one('time')
        date = ''
        if time_el:
            date = time_el.get('datetime') or time_el.get_text(strip=True)
        if not date:
            udt = art.select_one('.u-dt')
            date = udt.get_text(strip=True) if udt else ''
        pid = art.get('id') or art.get('data-postid') or ''

        # Threadmarks (SV Threadmarks): a marked post carries hasThreadmark +
        # threadmark-category-N in its class; the category name and the
        # threadmark title are rendered inside the post.
        threadmark = ''
        threadmark_title = ''
        if 'hasThreadmark' in (art.get('class') or []):
            tm_label_el = art.select_one('label[for^="threadmark-"]')
            threadmark = tm_label_el.get_text(strip=True) if tm_label_el else 'Threadmark'
            tm_title_el = art.select_one('.threadmarkLabel')
            threadmark_title = tm_title_el.get_text(strip=True) if tm_title_el else ''

        posts.append({
            'page': page_url, 'author': author, 'date': date, 'id': pid,
            'member_id': member_id, 'html': str(content),
            'threadmark': threadmark, 'threadmark_title': threadmark_title,
        })
    return posts


def page_url(base, n):
    u = urlparse(base)
    path = u.path
    if re.search(r'/page-\d+/?$', path):
        path = re.sub(r'/page-\d+/?$', '/page-%d/' % n, path)
    else:
        path = path.rstrip('/') + '/page-%d/' % n
    return urlunparse((u.scheme, u.netloc, path, u.params, u.query, u.fragment))


def clamp_page_range(raw_from, raw_to, total):
    """Clamp a requested page range to 1..total. Blank/zero/invalid
    from becomes 1; blank/zero/invalid to becomes total."""
    total = max(1, int(total or 1))

    def parse(raw, default):
        text = str(raw or '').strip()
        if not re.match(r'^\d+$', text):
            return default
        value = int(text)
        if value <= 0:
            return default
        return min(value, total)

    start = parse(raw_from, 1)
    end = parse(raw_to, total)
    return start, end


def _absolute_quote_links(html, base_url):
    """Resolve captured quote attribution links against the forum URL."""
    soup = BeautifulSoup(html or '', 'html.parser')
    changed = False
    for link in soup.select('a.bbCodeBlock-sourceJump[href]'):
        href = link.get('href') or ''
        if href and not re.match(r'^[a-z][a-z0-9+.-]*:', href, re.I):
            link['href'] = urljoin(base_url or '', href)
            changed = True
    return str(soup) if changed else html


def build_archive_html(title, base_str, total, posts, archived_at, version=None, moderation=None):
    if version is None:
        version = app_version()
    if moderation is None:
        moderation = is_sequential_build()
    theme = 'green' if is_sequential_build() else 'blue'
    css = archive_css(theme, moderation)

    categories = []
    seen_cats = set()
    for p in posts:
        c = (p.get('threadmark') or '').strip()
        if c and c not in seen_cats:
            seen_cats.add(c)
            categories.append(c)

    users = []
    seen_users = set()
    for p in posts:
        author = (p.get('author') or 'Unknown').strip() or 'Unknown'
        if author not in seen_users:
            seen_users.add(author)
            users.append(author)

    rows = []
    for i, p in enumerate(posts, 1):
        cat = (p.get('threadmark') or '').strip()
        tm_title = (p.get('threadmark_title') or '').strip()
        author = (p.get('author') or 'Unknown').strip() or 'Unknown'
        pid_num = post_id_of(p.get('id'))
        member_id = str(p.get('member_id') or '')
        badge = ''
        if cat:
            badge = ('<span class="threadmark-badge">%s%s</span>'
                     % (escape(cat),
                        (': ' + escape(tm_title)) if tm_title else ''))
        select = ''
        if moderation:
            select = (
                '<label class="post-select" title="Select post for quoting">'
                '<input type="checkbox" class="mod-check" data-pid="%s" '
                'aria-label="Select post %s by %s"><span class="box"></span></label>'
                % (escape(pid_num), escape(pid_num), escape(author))
            )
        post_html = p['html']
        if moderation:
            post_html = _absolute_quote_links(post_html, base_str)
        rows.append(
            '<div class="%s" id="post-%d" data-category="%s" data-author="%s" '
            'data-pid="%s" data-member-id="%s">'
            '<div class="post-head">'
            '%s'
            '<span class="post-author">%s</span>'
            '<span class="post-date">%s</span>'
            '%s'
            '</div>'
            '%s'
            '<div class="post-body">%s</div>'
            '</div>' % (
                'post mod-post' if moderation else 'post',
                i, escape(cat), escape(author), escape(pid_num), escape(member_id),
                select,
                escape(author), escape(p['date']),
                ('<span class="post-id">#%s</span>' % escape(p['id'])) if p.get('id') else '',
                ('<div class="threadmark-line">%s</div>' % badge) if badge else '',
                post_html,
            )
        )

    filter_parts = []
    if categories:
        btns = ['<button type="button" data-cat="all" class="active">All</button>']
        for c in categories:
            btns.append('<button type="button" data-cat="%s">%s</button>'
                        % (escape(c), escape(c)))
        filter_parts.append('<div class="tm-filter" id="tm-filter">%s</div>'
                            % ''.join(btns))
    user_opts = ['<option value="all">All users</option>']
    for u in users:
        user_opts.append('<option value="%s">%s</option>' % (escape(u), escape(u)))
    filter_parts.append(
        '<span class="by-user">By user: '
        '<select id="authorSel" aria-label="By user">%s</select></span>'
        % ''.join(user_opts))
    filters_html = '<div class="filters">%s</div>' % ''.join(filter_parts)

    quote_btn = ''
    switch_btn = ''
    if moderation:
        quote_btn = ('<button type="button" class="quote-btn" id="modQuoteBtn" '
                     'disabled>QUOTE (0)</button>')
        switch_btn = ('<button type="button" class="big-switch" id="modSwitch" '
                      'title="Open QUOTE MANAGEMENT"><span class="arrow">&gt;</span>'
                      '<span class="sub">quotes</span></button>')

    controls = ('<div class="controls">'
                '%s'
                '<select id="fontSel" aria-label="Font">'
                '<option value="system">System (SB)</option>'
                '<option value="consolas">Consolas</option>'
                '<option value="courier">Courier New</option>'
                '<option value="roboto">Roboto</option>'
                '<option value="inter">Inter</option>'
                '<option value="literata">Literata</option>'
                '<option value="atkinson">Atkinson Hyperlegible</option>'
                '<option value="opendyslexic">OpenDyslexic</option>'
                '<option value="jetbrains">JetBrains Mono</option>'
                '</select>'
                '<select id="sizeSel" aria-label="Size">'
                '<option value="11">11</option>'
                '<option value="12">12</option>'
                '<option value="14" selected>14</option>'
                '<option value="16">16</option>'
                '<option value="18">18</option>'
                '<option value="20">20</option>'
                '</select>'
                '<button type="button" id="themeToggle" title="Toggle theme">&#9728;</button>'
                '%s'
                '</div>') % (quote_btn, switch_btn)

    toolbar = '<div class="%s">%s%s</div>' % (
        'toolbar mod-toolbar' if moderation else 'toolbar', filters_html, controls)

    basic_script = (
        'var FONTS={system:"system-ui,-apple-system,BlinkMacSystemFont,\\"Segoe UI\\",Roboto,\\"Helvetica Neue\\",Arial,sans-serif",'
        'consolas:"Consolas,\\"Courier New\\",monospace",'
        'courier:"\\"Courier New\\",Courier,monospace",'
        'roboto:"Roboto,\\"Helvetica Neue\\",Arial,sans-serif",'
        'inter:"Inter,\\"Helvetica Neue\\",Arial,sans-serif",'
        'literata:"Literata,Georgia,serif",'
        'atkinson:"\\"Atkinson Hyperlegible\\",Arial,sans-serif",'
        'opendyslexic:"\\"OpenDyslexic\\",Arial,sans-serif",'
        'jetbrains:"\\"JetBrains Mono\\",Consolas,monospace"};'
        '(function(){'
        'var root=document.documentElement;'
        'function setTheme(t){root.classList.toggle("light",t==="light");localStorage.setItem("archiver-theme",t);var b=document.getElementById("themeToggle");if(b)b.textContent=(t==="light")?"\\u2600":"\\u263E";}'
        'function setFont(k){root.style.setProperty("--font",FONTS[k]||FONTS.system);localStorage.setItem("archiver-font",k);}'
        'function setSize(n){root.style.setProperty("--size",n+"px");localStorage.setItem("archiver-size",n);}'
        'var t=localStorage.getItem("archiver-theme")||"light";setTheme(t);'
        'var f=localStorage.getItem("archiver-font")||"system";setFont(f);var fs=document.getElementById("fontSel");if(fs)fs.value=f;'
        'var s=localStorage.getItem("archiver-size")||"14";setSize(s);var ss=document.getElementById("sizeSel");if(ss)ss.value=s;'
        'var tt=document.getElementById("themeToggle");if(tt)tt.addEventListener("click",function(){setTheme(root.classList.contains("light")?"dark":"light");});'
        'var fs2=document.getElementById("fontSel");if(fs2)fs2.addEventListener("change",function(){setFont(fs2.value);});'
        'var ss2=document.getElementById("sizeSel");if(ss2)ss2.addEventListener("change",function(){setSize(ss2.value);});'
        'var bar=document.getElementById("tm-filter");'
        'var authorSel=document.getElementById("authorSel");'
        'var allPosts=document.querySelectorAll(".post");'
        'var activeCat="all";var activeAuthor="all";'
        'function applyFilters(){allPosts.forEach(function(p){var c=p.getAttribute("data-category")||"";var a=p.getAttribute("data-author")||"";var ok=(activeCat==="all"||c===activeCat)&&(activeAuthor==="all"||a===activeAuthor);p.style.display=ok?"":"none";});}'
        'if(bar){var btns=bar.querySelectorAll("button[data-cat]");btns.forEach(function(b){b.addEventListener("click",function(){activeCat=b.getAttribute("data-cat");btns.forEach(function(x){x.classList.toggle("active",x===b);});applyFilters();});});}'
        'if(authorSel){authorSel.addEventListener("change",function(){activeAuthor=authorSel.value;applyFilters();});}'
        'document.querySelectorAll(".bbCodeBlock.block-collapse .block-collapse-header").forEach(function(h){'
        'h.style.cursor="pointer";'
        'h.addEventListener("click",function(){'
        'var block=h.closest(".bbCodeBlock");'
        'var content=block?block.querySelector(".block-content"):null;'
        'var explain=h.querySelector(".block-explain");'
        'if(!content)return;'
        'var open=content.style.display!=="block";'
        'content.style.display=open?"block":"none";'
        'if(explain)explain.textContent=open?"Click to collapse":"Click to expand";'
        '});});'
        'document.querySelectorAll(".bbCodeSpoiler-button").forEach(function(btn){'
        'btn.addEventListener("click",function(){'
        'var content=btn.nextElementSibling;'
        'while(content&&content.nodeType!==1)content=content.nextElementSibling;'
        'while(content&&!content.classList.contains("bbCodeSpoiler-content"))content=content.nextElementSibling;'
        'if(!content)return;'
        'var open=content.style.display!=="block";'
        'content.style.display=open?"block":"none";'
        '});});'
        'document.querySelectorAll(".bbCodeBlock--expandable .js-expandLink").forEach(function(el){'
        'el.addEventListener("click",function(e){e.preventDefault();var block=el.closest(".bbCodeBlock");if(block)block.classList.add("expanded");});});'
        'document.querySelectorAll(".bbCodeBlock--expandable .bbCodeBlock-shrinkLink").forEach(function(el){'
        'el.addEventListener("click",function(e){e.preventDefault();var block=el.closest(".bbCodeBlock");if(block)block.classList.remove("expanded");});});'
        '})();'
    )

    mod_script = ''
    mod_main = ''
    if moderation:
        mod_main = (
            '<main id="mod-posts">' + ''.join(rows) + '</main>'
            '<main id="mod-quote-view" style="display:none;">'
            '<div class="quote-sheet">'
            '<div class="quote-page-head"><span>QUOTE MANAGEMENT</span>'
            '<span id="modQuoteCount"></span></div>'
            '<div class="quote-stage" id="modQuoteStage">'
            '<textarea class="quote-editor" id="modQuoteEditor" spellcheck="false" '
            'aria-label="QUOTE MANAGEMENT editor"></textarea>'
            '<div class="quote-preview" id="modQuotePreview"></div>'
            '</div>'
            '<div class="quote-actions">'
            '<button type="button" id="modCopy">COPY TO CLIPBOARD</button>'
            '<button type="button" id="modSave">SAVE AS TXT</button>'
            '<button type="button" id="modPreview" class="preview-btn" '
            'aria-pressed="false">PREVIEW</button>'
            '</div>'
            '</div>'
            '</main>'
        )
        mod_script = r"""
(function(){
  var checks=document.querySelectorAll('.mod-check');
  var quoteBtn=document.getElementById('modQuoteBtn');
  var switchBtn=document.getElementById('modSwitch');
  var archiveView=document.getElementById('mod-posts');
  var quoteView=document.getElementById('mod-quote-view');
  var editor=document.getElementById('modQuoteEditor');
  var quoteCountEl=document.getElementById('modQuoteCount');
  var copyBtn=document.getElementById('modCopy');
  var saveBtn=document.getElementById('modSave');
  var previewBtn=document.getElementById('modPreview');
  var previewStage=document.getElementById('modQuoteStage');
  var previewBox=document.getElementById('modQuotePreview');
  var previewOn=false;
  var combinedQuote='';
  var quoteCount=0;
  var inQuoteView=false;
  function livePostUrl(pid){
    try{var meta=document.querySelector('.meta a');if(meta){var u=new URL(meta.href);return u.origin+'/goto/post?id='+encodeURIComponent(pid);}}catch(e){}
    return '/goto/post?id='+encodeURIComponent(pid);
  }
  function checkedIds(){
    return Array.prototype.slice.call(checks).filter(function(c){return c.checked;}).map(function(c){return c.getAttribute('data-pid');});
  }
  function checkedPosts(){
    return Array.prototype.slice.call(checks).filter(function(c){return c.checked;}).map(function(c){return c.closest('.mod-post');});
  }
  function quoteAttrFromBlock(el){
    var name=el.getAttribute('data-quote')||'';
    var postMatch=/post:\s*(\d+)/.exec(el.getAttribute('data-source')||'');
    var memberMatch=/member:\s*(\d+)/.exec(el.getAttribute('data-attributes')||'');
    var parts=[];if(name)parts.push(name);if(postMatch)parts.push('post: '+postMatch[1]);if(memberMatch)parts.push('member: '+memberMatch[1]);
    return parts.join(', ');
  }
  function nodeToBbcode(node){
    var out='';
    Array.prototype.forEach.call(node.childNodes,function(child){
      if(child.nodeType===3){if(/^\s*$/.test(child.nodeValue))return;out+=child.nodeValue;}
      else if(child.nodeType===1){
        var tag=child.tagName.toLowerCase();
        if(tag==='blockquote'&&child.classList.contains('bbCodeBlock--quote')){
          var content=child.querySelector('.bbCodeBlock-expandContent, .bbCodeBlock-content')||child;
          out+='[QUOTE="'+quoteAttrFromBlock(child)+'"]\n'+nodeToBbcode(content).trim()+'\n[/QUOTE]\n';
        }else if(tag==='p'){var text=nodeToBbcode(child).trim();if(text)out+=text+'\n';}
        else if(tag==='br'){out+='\n';}
        else if(tag==='strong'||tag==='b'){out+='[B]'+nodeToBbcode(child)+'[/B]';}
        else if(tag==='em'||tag==='i'){out+='[I]'+nodeToBbcode(child)+'[/I]';}
        else if(tag==='u'){out+='[U]'+nodeToBbcode(child)+'[/U]';}
        else if(tag==='s'||tag==='strike'||tag==='del'){out+='[S]'+nodeToBbcode(child)+'[/S]';}
        else if(tag==='a'){var href=child.getAttribute('href')||'';var label=nodeToBbcode(child).trim();if(href)out+=label&&label!==href?"[URL='"+href+"']"+label+'[/URL]':'[URL]'+href+'[/URL]';else out+=label;}
        else if(tag==='img'){var src=child.getAttribute('src')||child.getAttribute('data-src')||'';if(src)out+='[IMG]'+src+'[/IMG]';}
        else if(tag==='ul'||tag==='ol'){var items=nodeToBbcode(child).trim();if(items)out+='[LIST]\n'+items+'\n[/LIST]\n';}
        else if(tag==='li'){out+='[*]'+nodeToBbcode(child).trim()+'\n';}
        else if(tag==='pre'){var code=child.textContent.replace(/\s+$/,'');if(code)out+='[CODE]'+code+'[/CODE]\n';}
        else if(tag==='code'){out+='[ICODE]'+child.textContent+'[/ICODE]';}
        else{out+=nodeToBbcode(child);}
      }
    });
    return out;
  }
  function buildPostQuote(postEl){
    var name=postEl.getAttribute('data-author')||'';
    var pid=postEl.getAttribute('data-pid')||'';
    var mid=postEl.getAttribute('data-member-id')||'';
    var attr=name+', post: '+pid+(mid?', member: '+mid:'');
    var body=postEl.querySelector('.post-body');
    return '[QUOTE="'+attr+'"]\n'+nodeToBbcode(body).trim()+'\n[/QUOTE]';
  }
  function updateQuoteBtn(){
    var n=checkedIds().length;
    quoteBtn.textContent='QUOTE ('+n+')';
    quoteBtn.disabled=inQuoteView||n===0;
  }
  function updateSwitch(){
    switchBtn.disabled=false;
    switchBtn.querySelector('.arrow').textContent=inQuoteView?'<':'>';
    switchBtn.querySelector('.sub').textContent=inQuoteView?'thread':'quotes';
    switchBtn.title=inQuoteView?'Back to thread':'Open QUOTE MANAGEMENT';
  }
  function showArchive(){
    inQuoteView=false;archiveView.style.display='';quoteView.style.display='none';
    updateQuoteBtn();updateSwitch();
  }
  function buildFromChecked(){
    var selected=checkedPosts();if(!selected.length)return false;
    quoteCount=selected.length;combinedQuote=selected.map(buildPostQuote).join('\n\n');return true;
  }
  function showQuote(){
    inQuoteView=true;archiveView.style.display='none';quoteView.style.display='';
    editor.value=combinedQuote;updatePreview();
    quoteCountEl.textContent=quoteCount+(quoteCount===1?' quote':' quotes');
    updateQuoteBtn();updateSwitch();
  }
  checks.forEach(function(c){c.addEventListener('change',updateQuoteBtn);});
  quoteBtn.addEventListener('click',function(){if(buildFromChecked())showQuote();});
  switchBtn.addEventListener('click',function(){
    if(inQuoteView){showArchive();}else{if(!combinedQuote)buildFromChecked();showQuote();}
  });
  function parseQuoteAttr(value){
    var m=/^(.*?),\s*post:\s*(\d+)(?:,\s*member:\s*(\d+))?(?:,\s*expand:\s*([a-z]+))?$/i.exec(value||'');
    if(!m)return {name:value||'',post:'',member:''};
    return {name:m[1],post:m[2],member:m[3]||''};
  }
  function unquote(value){
    value=value||'';
    if(value.length>=2&&((value.charAt(0)==='"'&&value.charAt(value.length-1)==='"')||(value.charAt(0)==="'"&&value.charAt(value.length-1)==="'"))){return value.slice(1,-1);}
    return value;
  }
  function renderPreview(text){
    previewBox.innerHTML='';
    var tagRe=/\[(\/?)([A-Z*]+)(?:=("[^"]*"|'[^']*'|[^\]]*))?\]/gi;
    var stack=[{el:previewBox,tag:'ROOT'}];var last=0;var m;
    function current(){return stack[stack.length-1];}
    function appendText(str){str=str.replace(/^\n+|\n+$/g,'');if(str)current().el.appendChild(document.createTextNode(str));}
    function appendElement(el,tag){current().el.appendChild(el);stack.push({el:el,tag:tag});}
    while((m=tagRe.exec(text))){
      appendText(text.slice(last,m.index));
      var closing=m[1]==='/';var tag=m[2].toUpperCase();var attr=unquote(m[3]);
      if(tag==='*'&&!closing){
        while(stack.length>1&&current().tag!=='LIST')stack.pop();
        if(current().tag==='LIST'){var li=document.createElement('li');current().el.appendChild(li);stack.push({el:li,tag:'LI'});}
        else{current().el.appendChild(document.createTextNode(m[0]));}
      }else if(closing){
        var found=-1;for(var i=stack.length-1;i>0;i--){if(stack[i].tag===tag){found=i;break;}}
        if(found>0){var closingEntry=stack[found];stack.length=found;if(closingEntry.tag==='BAREURL'){closingEntry.el.href=closingEntry.el.textContent.trim();}}
        else{current().el.appendChild(document.createTextNode(m[0]));}
      }else if(tag==='QUOTE'){
        var info=parseQuoteAttr(attr);var q=document.createElement('blockquote');
        q.className='preview-quote bbCodeBlock bbCodeBlock--expandable bbCodeBlock--quote js-expandWatch';
        if(info.name)q.setAttribute('data-quote',info.name);
        if(info.post)q.setAttribute('data-source','post: '+info.post);
        if(info.member)q.setAttribute('data-attributes','member: '+info.member);
        if(info.name||info.post){
          var title=document.createElement('div');title.className='preview-attr bbCodeBlock-title';
          if(info.post){var a=document.createElement('a');a.href=livePostUrl(info.post);a.target='_blank';a.rel='noopener';a.className='bbCodeBlock-sourceJump';a.setAttribute('data-xf-click','attribution');a.setAttribute('data-content-selector','#post-'+info.post);a.textContent=info.name+' said:';title.appendChild(a);}
          else{title.textContent=info.name;}
          q.appendChild(title);
        }
        appendElement(q,'QUOTE');
      }else if(tag==='B'){appendElement(document.createElement('strong'),'B');}
      else if(tag==='I'){appendElement(document.createElement('em'),'I');}
      else if(tag==='U'){appendElement(document.createElement('u'),'U');}
      else if(tag==='S'){appendElement(document.createElement('s'),'S');}
      else if(tag==='URL'){
        var link=document.createElement('a');link.target='_blank';link.rel='noopener';
        if(attr){link.href=attr;appendElement(link,'URL');}else{appendElement(link,'BAREURL');}
      }else if(tag==='IMG'){
        var closeImg=/\[\/IMG\]/i.exec(text.slice(tagRe.lastIndex));
        if(closeImg){var img=document.createElement('img');img.src=text.slice(tagRe.lastIndex,tagRe.lastIndex+closeImg.index).trim();previewBox.appendChild(img);tagRe.lastIndex+=closeImg.index+closeImg[0].length;}
        else{current().el.appendChild(document.createTextNode(m[0]));}
      }else if(tag==='LIST'){appendElement(document.createElement(attr==='1'?'ol':'ul'),'LIST');}
      else if(tag==='CODE'||tag==='PRE'){appendElement(document.createElement('pre'),'CODE');}
      else if(tag==='ICODE'){appendElement(document.createElement('code'),'ICODE');}
      else{current().el.appendChild(document.createTextNode(m[0]));}
      last=tagRe.lastIndex;
    }
    appendText(text.slice(last));
    Array.prototype.forEach.call(previewBox.querySelectorAll('a[href=""]'),function(a){a.href=a.textContent.trim();});
  }
  function updatePreview(){if(previewOn)renderPreview(editor.value);}
  editor.addEventListener('input',function(){combinedQuote=editor.value;updatePreview();});
  previewBtn.addEventListener('click',function(){
    previewOn=!previewOn;previewStage.classList.toggle('previewing',previewOn);
    previewBtn.classList.toggle('active',previewOn);
    previewBtn.setAttribute('aria-pressed',previewOn?'true':'false');updatePreview();
  });
  copyBtn.addEventListener('click',function(){
    var text=editor.value;
    function done(){var old=copyBtn.textContent;copyBtn.textContent='COPIED';setTimeout(function(){copyBtn.textContent=old;},1200);}
    function fallback(){editor.focus();editor.select();try{document.execCommand('copy');}catch(e){}done();}
    if(navigator.clipboard&&navigator.clipboard.writeText){navigator.clipboard.writeText(text).then(done,fallback);}else{fallback();}
  });
  function quoteSaveFileName(){
    var h1=document.querySelector('header h1');var title=h1?h1.textContent.replace(/^thread archive of\s*/i,'').trim():'thread';
    var meta=document.querySelector('.meta');var date='';var m=meta?/Archived:\s*(\d{4}-\d{2}-\d{2})/.exec(meta.textContent):null;
    if(m){date=m[1];}else{var d=new Date();date=d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0');}
    var name=(title+' '+date).replace(/[\\/:*?"<>|]+/g,' ').replace(/\s+/g,' ').trim();
    return (name||'quote-management')+'.txt';
  }
  saveBtn.addEventListener('click',function(){
    var blob=new Blob([editor.value],{type:'text/plain'});var a=document.createElement('a');
    a.href=URL.createObjectURL(blob);a.download=quoteSaveFileName();
    document.body.appendChild(a);a.click();document.body.removeChild(a);
    setTimeout(function(){URL.revokeObjectURL(a.href);},1000);
  });
  showArchive();
})();
"""
        script = '<script>' + basic_script + mod_script + '</script>'
        main_html = mod_main
    else:
        script = '<script>' + basic_script + '</script>'
        main_html = '<main id="posts">' + ''.join(rows) + '</main>'

    return ('<!DOCTYPE html><html lang="en" class="light"><head><meta charset="utf-8">'
            '<title>Archive: %s</title><style>%s</style></head><body>'
            '<header><h1>Thread Archive of %s</h1>'
            '<div class="meta">Source: <a href="%s" target="_blank" rel="noopener">%s</a> '
            '&middot; Pages: %d &middot; Posts: %d &middot; Archived: %s</div>'
            '</header>%s%s%s'
            '<footer style="margin-top:26px;padding-top:10px;border-top:1px solid var(--line);color:var(--muted);font-size:11.5px;">'
            'Generated by %s version %s</footer>'
            '</body></html>') % (
        escape(title), css, escape(title), escape(base_str), escape(base_str),
        total, len(posts), archived_at, toolbar, main_html, script,
        app_footer_name(), version
    )

def escape(s):
    s = str(s or '')
    return (s.replace('&', '&amp;')
             .replace('<', '&lt;')
             .replace('>', '&gt;')
             .replace('"', '&quot;')
             .replace("'", '&#039;'))


def slugify(url):
    try:
        u = urlparse(url)
        # Drop a /page-N/ tail so a multi page run still names the thread.
        path = re.sub(r'/page-\d+/?$', '/', u.path)
        m = re.search(r'/threads/([^/?]+?)(?:\.\d+)?/?$', path)
        return (m.group(1) if m else 'thread')
    except Exception:
        return 'thread'


# Windows file names cannot hold these characters or control codes.
BAD_CHARS_RE = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
RESERVED_NAMES = set(['CON', 'PRN', 'AUX', 'NUL']
                      + ['COM%d' % i for i in range(1, 10)]
                      + ['LPT%d' % i for i in range(1, 10)])


def safe_filename(name, fallback='thread', maxlen=60):
    """Windows-safe file name from a thread title.

    Forbidden characters become '-', whitespace runs collapse, trailing dots,
    spaces and dashes are dropped, reserved device names get an underscore.
    An empty result falls back to the URL slug."""
    s = BAD_CHARS_RE.sub('-', str(name or ''))
    s = re.sub(r'\s+', ' ', s).strip()
    s = re.sub(r'-{2,}', '-', s)
    s = s.strip(' .-')
    if len(s) > maxlen:
        s = s[:maxlen].strip(' .-')
    if not s:
        s = BAD_CHARS_RE.sub('-', str(fallback or '')).strip(' .-')
        if len(s) > maxlen:
            s = s[:maxlen].strip(' .-')
    if not s:
        s = 'thread'
    if s.split('.')[0].strip().upper() in RESERVED_NAMES:
        s = '_' + s
    return s


def default_archive_name(title, url, maxlen=60):
    """Default .htm name for an archive: the thread title, cleaned for Windows."""
    slug = re.sub(r'[^A-Za-z0-9-]', '-', slugify(url)).strip('-')[:maxlen] or 'thread'
    return safe_filename(title, slug, maxlen) + '.htm'


# ---------------------------------------------------------------------------
# EPUB export - stdlib zipfile + BeautifulSoup, embedded images.
# ---------------------------------------------------------------------------

EPUB_CHUNK_POSTS = 40

EPUB_DROP_TAGS = ('script', 'style', 'iframe', 'object', 'embed', 'form',
                  'input', 'button', 'select', 'textarea', 'nav', 'aside', 'link')

EPUB_FONT_SIZES = {'1': '0.8em', '2': '0.9em', '3': '1em', '4': '1.15em',
                   '5': '1.3em', '6': '1.5em', '7': '1.8em'}

EPUB_CSS = '''body { font-family: Georgia, serif; line-height: 1.5; margin: 0 4%; color: #111; }
h1 { font-size: 1.5em; }
h2 { font-size: 1.2em; }
.title-page { margin-top: 30%; text-align: center; }
.post { margin: 0 0 1.6em; padding-bottom: 1em; border-bottom: 1px solid #ccc; }
.post-head { font-size: 0.85em; color: #444; margin-bottom: 0.6em; }
.post-head .author { font-weight: bold; color: #111; }
.post-head .date { margin-left: 0.8em; }
.post-head .threadmark { display: block; margin-top: 0.3em; color: #1a5c1a; }
.post-body a { color: #1a5c1a; }
.post-body img { max-width: 100%; height: auto; }
.post-body blockquote { border-left: 2px solid #ccc; margin: 0.6em 0 0.6em 1em; padding-left: 0.8em; color: #444; }
.post-body pre { white-space: pre-wrap; background: #f2f2f2; padding: 0.6em; }
.bbCodeBlock { margin: 0.6em 0; }
.bbCodeBlock-title { font-weight: bold; }
'''


def _fetch_epub_image(url):
    """Return (bytes, content-type) for an image URL; ('', '') on failure."""
    try:
        req = urllib.request.Request(url, headers={
            'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                           'AppleWebKit/537.36 (KHTML, like Gecko) '
                           'Chrome/120.0.0.0 Safari/537.36'),
            'Accept': 'image/avif,image/webp,image/*,*/*;q=0.8',
        })
        with urllib.request.urlopen(req, timeout=20) as resp:
            ctype = resp.headers.get_content_type() if resp.headers else ''
            data = resp.read(12 * 1024 * 1024)
        return data, ctype
    except Exception:
        return b'', ''


def _epub_clean(soup):
    """Strip live-page machinery and map legacy tags to valid HTML5."""
    for tag in soup(EPUB_DROP_TAGS):
        tag.decompose()
    for el in soup.select('.js-expandLink, .bbCodeBlock-expandLink, .bbCodeBlock-shrinkLink'):
        el.decompose()
    for tag in soup.find_all(True):
        name = (tag.name or '').lower()
        if name == 'font':
            style = []
            if tag.get('color'):
                style.append('color:%s' % tag.get('color'))
            if tag.get('face'):
                style.append('font-family:%s' % tag.get('face'))
            if tag.get('size'):
                style.append('font-size:%s' % EPUB_FONT_SIZES.get(tag.get('size'), '1em'))
            tag.name = 'span'
            tag.attrs = {}
            if style:
                tag['style'] = ';'.join(style)
        elif name == 'center':
            tag.name = 'div'
            tag.attrs = {'style': 'text-align:center'}
        elif name in ('strike', 's'):
            tag.name = 'del'
        elif name == 'big':
            tag.name = 'span'
            tag.attrs = {'style': 'font-size:1.2em'}
        elif name == 'tt':
            tag.name = 'code'
        for attr in list(tag.attrs):
            low = attr.lower()
            if low.startswith('on') or low.startswith('data-xf'):
                del tag.attrs[attr]


def _xhtml_doc(title, body, css_href='../styles.css'):
    return ('<?xml version="1.0" encoding="utf-8"?>\n'
            '<!DOCTYPE html>\n'
            '<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="en" lang="en">'
            '<head><meta charset="utf-8"/><title>%s</title>'
            '<link rel="stylesheet" type="text/css" href="%s"/></head>'
            '<body>%s</body></html>'
            % (htmllib.escape(title), css_href, body))


def build_epub(posts, title, base_str, out_path, log=None):
    """Write an EPUB3 archive. Images are downloaded and bundled.

    log, when given, is called with a short progress string per chunk."""
    def note(msg):
        if log:
            try:
                log(msg)
            except Exception:
                pass

    if not posts:
        raise ValueError('no posts to export')

    image_files = {}     # url -> (zip path, bytes) or (None, None)
    image_count = [0]

    def add_images(urls):
        pending = [u for u in urls if u not in image_files]
        if not pending:
            return
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(_fetch_epub_image, pending))
        for url, (data, ctype) in zip(pending, results):
            if not data:
                image_files[url] = (None, None)
                continue
            image_count[0] += 1
            ext = mimetypes.guess_extension(ctype or '') or ''
            if ext in ('.jpe', '.jpeg'):
                ext = '.jpg'
            if ext in ('', '.txt', '.bin'):
                ext = os.path.splitext(urlparse(url).path)[1] or '.img'
            name = 'img%04d%s' % (image_count[0], ext)
            image_files[url] = ('images/' + name, data)

    def absolute_image_src(src):
        src = (src or '').strip()
        if not src or src.startswith('data:'):
            return ''
        if src.startswith('//'):
            return 'https:' + src
        if src.startswith('/'):
            return urljoin(base_str, src)
        if src.startswith('http'):
            return src
        return ''

    chunks = [posts[i:i + EPUB_CHUNK_POSTS]
              for i in range(0, len(posts), EPUB_CHUNK_POSTS)]
    docs = []       # (zip path, xhtml)
    nav = []        # (zip path, label)

    for ci, chunk in enumerate(chunks, 1):
        note('EPUB: section %d of %d (%d images)' % (ci, len(chunks), image_count[0]))
        raw = ''.join('<div class="post">%s</div>' % p.get('html', '') for p in chunk)
        wrapper = BeautifulSoup('<div class="posts">' + raw + '</div>', 'html.parser')
        _epub_clean(wrapper)
        post_els = wrapper.select('.posts > .post')

        # Resolve images for this chunk.
        urls = []
        for el in post_els:
            for img in el.find_all('img'):
                src = absolute_image_src(img.get('src'))
                if src:
                    urls.append(src)
                else:
                    img.decompose()
        add_images(dict.fromkeys(urls))

        for el, p in zip(post_els, chunk):
            cat = (p.get('threadmark') or '').strip()
            tm_title = (p.get('threadmark_title') or '').strip()
            head_html = ('<span class="author">%s</span><span class="date">%s</span>'
                         % (htmllib.escape(p.get('author') or 'Unknown'),
                            htmllib.escape(p.get('date') or '')))
            if p.get('id'):
                head_html += '<span class="post-id"> #%s</span>' % htmllib.escape(p['id'])
            if cat:
                head_html += '<span class="threadmark">%s%s</span>' % (
                    htmllib.escape(cat),
                    (': ' + htmllib.escape(tm_title)) if tm_title else '')
            frag = BeautifulSoup(head_html, 'html.parser')
            head_div = wrapper.new_tag('div')
            head_div['class'] = 'post-head'
            for child in list(frag.contents):
                head_div.append(child.extract())
            el.insert(0, head_div)

            for img in el.find_all('img'):
                src = absolute_image_src(img.get('src'))
                entry = image_files.get(src) if src else None
                if entry and entry[0]:
                    img['src'] = '../' + entry[0]
                    for attr in ('srcset', 'data-src', 'loading'):
                        if attr in img.attrs:
                            del img.attrs[attr]
                else:
                    img.decompose()

        first = (ci - 1) * EPUB_CHUNK_POSTS + 1
        last = first + len(chunk) - 1
        label = ('Post %d' % first) if first == last else ('Posts %d-%d' % (first, last))
        name = 'text/section%03d.xhtml' % ci
        body = ''.join(str(el) for el in post_els)
        docs.append((name, _xhtml_doc('%s - %s' % (title, label), body)))
        nav.append((name, label))

    note('EPUB: packing %d sections, %d images' % (len(docs), image_count[0]))

    now = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    book_id = 'urn:uuid:%s' % uuid.uuid4()
    cover = _xhtml_doc(
        title,
        '<div class="title-page"><h1>%s</h1><p>Thread archive</p>'
        '<p><a href="%s">%s</a></p><p>%d posts &#183; %s</p></div>'
        % (htmllib.escape(title), htmllib.escape(base_str),
           htmllib.escape(base_str), len(posts), htmllib.escape(now)))

    nav_body = ('<nav epub:type="toc" id="toc"><h1>Contents</h1><ol>%s</ol></nav>'
                % ''.join('<li><a href="%s">%s</a></li>'
                          % (path, htmllib.escape(label)) for path, label in nav))
    nav_doc = ('<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE html>\n'
               '<html xmlns="http://www.w3.org/1999/xhtml" '
               'xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="en" lang="en">'
               '<head><meta charset="utf-8"/><title>Contents</title>'
               '<link rel="stylesheet" type="text/css" href="styles.css"/></head>'
               '<body>%s</body></html>' % nav_body)

    manifest = ['<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
                '<item id="css" href="styles.css" media-type="text/css"/>',
                '<item id="cover" href="text/cover.xhtml" media-type="application/xhtml+xml"/>']
    spine = ['<itemref idref="cover"/>']
    for i, (path, _label) in enumerate(docs, 1):
        manifest.append('<item id="sec%03d" href="%s" media-type="application/xhtml+xml"/>'
                        % (i, path))
        spine.append('<itemref idref="sec%03d"/>' % i)
    img_no = 0
    for url, entry in image_files.items():
        if not entry or not entry[0]:
            continue
        img_no += 1
        zip_path, data = entry
        ctype = mimetypes.guess_type(zip_path)[0] or 'application/octet-stream'
        manifest.append('<item id="img%04d" href="%s" media-type="%s"/>'
                        % (img_no, zip_path, ctype))

    opf = ('<?xml version="1.0" encoding="utf-8"?>\n'
           '<package xmlns="http://www.idpf.org/2007/opf" version="3.0" '
           'unique-identifier="bookid">'
           '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
           '<dc:identifier id="bookid">%s</dc:identifier>'
           '<dc:title>%s</dc:title><dc:language>en</dc:language>'
           '<dc:creator>xenoforo-thread-archiver</dc:creator>'
           '<meta property="dcterms:modified">%s</meta>'
           '</metadata><manifest>%s</manifest><spine>%s</spine></package>'
           % (book_id, htmllib.escape(title), now, ''.join(manifest), ''.join(spine)))

    container = ('<?xml version="1.0" encoding="utf-8"?>\n'
                 '<container version="1.0" '
                 'xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
                 '<rootfiles><rootfile full-path="OEBPS/content.opf" '
                 'media-type="application/oebps-package+xml"/></rootfiles></container>')

    with zipfile.ZipFile(out_path, 'w') as z:
        zi = zipfile.ZipInfo('mimetype')
        zi.compress_type = zipfile.ZIP_STORED
        z.writestr(zi, 'application/epub+zip')
        z.writestr('META-INF/container.xml', container, zipfile.ZIP_DEFLATED)
        z.writestr('OEBPS/content.opf', opf, zipfile.ZIP_DEFLATED)
        z.writestr('OEBPS/nav.xhtml', nav_doc, zipfile.ZIP_DEFLATED)
        z.writestr('OEBPS/styles.css', EPUB_CSS, zipfile.ZIP_DEFLATED)
        z.writestr('OEBPS/text/cover.xhtml', cover, zipfile.ZIP_DEFLATED)
        for path, xhtml in docs:
            z.writestr('OEBPS/' + path, xhtml, zipfile.ZIP_DEFLATED)
        for url, entry in image_files.items():
            if entry and entry[0]:
                z.writestr('OEBPS/' + entry[0], entry[1], zipfile.ZIP_STORED)

    note('EPUB: saved %d posts, %d images' % (len(posts), image_count[0]))
    return out_path


class ArchiverWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(app_window_title())
        self.setMinimumSize(1000, 700)
        
        # Frameless window for custom rounded corners
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        
        # Apply Windows XP style
        QApplication.setStyle(QStyleFactory.create('windows'))
        
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText('Paste XenForo thread URL here...')
        self.btn_open = QPushButton('[OPEN IN EMBEDDED BROWSER]')
        self.btn_go = QPushButton('[ARCHIVE]')
        self.btn_clear = QPushButton('[CLEAR]')
        self.status_label = QLabel('')
        self.status_label.setWordWrap(True)
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        self.progress.setRange(0, 100)
        
        # Lazy-load browser - create only when needed
        self.browser = None
        self.browser_container = None
        
        self._temp_dir = None
        self._page_html = None
        self._html_ready = False
        self._current_page = 0
        self._total_pages = 0
        self._thread_title = ''
        self._saved_files = []
        self._base_url = ''
        self._thread_title = ''
        self._saved_files = []
        self._base_url_str = ''
        self._pending_archive = False
        
        # URL entry state (drives the OPEN button colour)
        self._url_loaded = False
        self._suppress_url_signal = False   # true while the box is auto-filled
        self._last_auto_root = ''            # last thread URL written into the box
        self._detected_root = ''            # thread the browser is sitting on
        
        # Run control / guards
        self._run_token = 0          # invalidates callbacks of an aborted run
        self._page_started_at = None  # when the current page request was issued
        self._regrab_attempted = False  # one re-grab before declaring a challenge
        self._range_mode = False      # Pages variant of Download All is active
        self._range_start = 1         # first requested page number
        self._range_end = 1           # last requested page number
        self._thread_pages = 1        # detected total thread pages
        self._page_cycles = []        # measured seconds per page
        self._load_started_at = None  # browser loadStarted timestamp
        self._load_duration = None    # seconds for the last completed page load
        self._page_attempts = 0       # failed attempts on the current page
        self._slow_pages = 0          # pages with stretched delay after a rate limit
        self._paused = False          # paused on a challenge / block page
        self._pause_page = 0
        self._pause_reason = ''
        # Threadmarks-only run state
        self._tm_mode = False
        self._tm_phase = ''
        self._tm_index_queue = []
        self._tm_index_seen = set()
        self._tm_entries = {}
        self._tm_todo = {}
        self._tm_total = 0
        self._tm_seen_post_ids = set()
        self._tm_current_post = ''
        self._tm_current_url = ''
        self._tm_page_pids = []
        self._tm_target_retried = False
        self._watchdog = QTimer(self)
        self._watchdog.setSingleShot(True)
        self._watchdog.timeout.connect(self._on_watchdog_timeout)
        
        # Dragging variables for frameless window
        self._drag_pos = None
        
        # UI Layout with rounded container
        self._setup_ui()
        self._apply_xp_theme()
        
        # Connections
        self.btn_open.clicked.connect(self.on_open)
        self.btn_go.clicked.connect(self.on_archive)
        self.btn_clear.clicked.connect(self.on_clear)
        self.btn_resume.clicked.connect(self.on_resume)
        self.url_edit.textChanged.connect(self._on_url_changed)
        
        # Global exception handler
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)

    def _reset_archive_state(self):
        """Reset all archive-related state for a fresh run."""
        # Invalidate every pending callback of the previous run.
        self._run_token += 1
        self._watchdog.stop()
        self._page_started_at = None
        self._regrab_attempted = False
        self._page_cycles = []
        self._page_attempts = 0
        self._slow_pages = 0
        self._paused = False
        self._pause_page = 0
        self._pause_reason = ''
        self._pending_archive = False
        self._range_mode = False
        self._range_start = 1
        self._range_end = 1
        self._thread_pages = 1
        # Threadmarks-only run state.
        self._tm_mode = False        # include filter is Threadmarks only
        self._tm_phase = ''          # 'index', 'probe' or 'page'
        self._tm_index_pages = 0     # threadmarks index pages loaded
        self._tm_probe_url = ''      # thread page 1, loaded to read its page count
        self._tm_thread_pages = 0    # thread page count from that probe
        self._tm_index_queue = []    # threadmarks index pages left to read
        self._tm_index_seen = set()  # index / category urls already queued
        self._tm_entries = {}        # post id -> post url (all threadmarks)
        self._tm_todo = {}           # post id -> post url (not located yet)
        self._tm_total = 0           # threadmark entries found
        self._tm_seen_post_ids = set()  # posts of captured pages (dupe guard)
        self._tm_current_post = ''   # post the current navigation is for
        self._tm_current_url = ''    # url being loaded (retry / resume)
        self._tm_page_pids = []      # posts expected on the current page
        self._tm_target_retried = False
        self.btn_resume.setEnabled(False)
        self._set_estimate(None, None)
        self._page_html = None
        self._html_ready = False
        self._saved_files = []
        self._current_page = 0
        self._total_pages = 0
        self._thread_title = ''
        self._base_url_str = ''
        # Clean up old temp dir
        if self._temp_dir and os.path.isdir(self._temp_dir):
            try:
                shutil.rmtree(self._temp_dir, ignore_errors=True)
            except Exception:
                pass
        self._temp_dir = tempfile.mkdtemp(prefix='xfa_')

    def set_status(self, msg, kind=''):
        self.status_label.setText(msg)
        color = {'ok': _COLORS['ok_text'], 'err': _COLORS['err_text']}.get(kind, _COLORS['status_text'])
        self.status_label.setStyleSheet('color:%s; font:10pt Consolas;' % color)

    def _show_changelog(self):
        from PyQt6.QtWidgets import QMessageBox
        box = QMessageBox(self)
        box.setWindowTitle('Changelog')
        box.setText(CHANGELOG)
        box.exec()

    def _set_include_mode(self, mode):
        """ALL, Pages and Threadmarks only are mutually exclusive."""
        for box, name in ((self.chk_all, 'all'), (self.chk_pages, 'pages'),
                          (self.chk_tm_only, 'tm')):
            box.blockSignals(True)
            box.setChecked(name == mode)
            box.blockSignals(False)
        pages = mode == 'pages'
        self.page_from.setEnabled(pages)
        self.page_to.setEnabled(pages)

    def _on_all_toggled(self, on):
        if on:
            self._set_include_mode('all')
        elif not self.chk_pages.isChecked() and not self.chk_tm_only.isChecked():
            self._set_include_mode('all')

    def _on_pages_toggled(self, on):
        if on:
            self._set_include_mode('pages')
        elif not self.chk_all.isChecked() and not self.chk_tm_only.isChecked():
            self._set_include_mode('all')

    def _on_tm_only_toggled(self, on):
        if on:
            self._set_include_mode('tm')
        elif not self.chk_all.isChecked() and not self.chk_pages.isChecked():
            self._set_include_mode('all')

    def _selected_formats(self):
        fmts = []
        if self.chk_html.isChecked():
            fmts.append('html')
        if self.chk_pdf.isChecked():
            fmts.append('pdf')
        if self.chk_epub.isChecked():
            fmts.append('epub')
        return fmts

    def _on_fmt_toggled(self, on):
        # Any combination of output formats, but at least one stays selected.
        if not self._selected_formats():
            box = self.sender()
            if isinstance(box, QCheckBox):
                box.blockSignals(True)
                box.setChecked(True)
                box.blockSignals(False)

    def on_clear(self):
        self.url_edit.clear()
        self.status_label.clear()
        self.progress.setVisible(False)
        self.progress.setValue(0)
        self._tm_mode = False
        self._set_estimate(None, None)
        self.btn_resume.setEnabled(False)
        self._paused = False

    def _set_estimate(self, pages=None, value=None):
        """Footer estimate: EST: x Pages = y."""
        p = '--' if not pages else str(pages)
        m = '--' if value is None else str(value)
        what = 'Threadmarks' if getattr(self, '_tm_mode', False) else 'Thread'
        self.info_label.setText(
            '%s downloading EST: %s Pages = %s. Saving PDF or EPUB may be '
            'slower than HTML repacking.' % (what, p, m))

    def _estimate_seconds(self):
        """Estimated total seconds for the run, from the measured page cycles."""
        total = self._total_pages
        if not total:
            return None
        if self._page_cycles:
            avg = sum(self._page_cycles) / len(self._page_cycles)
        elif self._load_duration:
            avg = self._load_duration + DELAY_MID_MS / 1000.0 + 0.2
        else:
            avg = DEFAULT_PAGE_SECONDS
        if self._tm_mode:
            # Index loads and the probed page are already in the measured
            # cycles; the rest are the threadmarked pages still to visit.
            done = len(self._saved_files)
            measured = sum(self._page_cycles)
            if not self._page_cycles:
                measured = self._tm_index_pages * avg
            return measured + avg * max(total - done, 0)
        done = max(len(self._saved_files), len(self._page_cycles))
        return sum(self._page_cycles) + avg * max(total - done, 0)

    def _estimate_label(self):
        """'4 secs' under a minute, '20 mins' from a minute up."""
        secs = self._estimate_seconds()
        if secs is None:
            return None
        if secs < 60:
            return '%d secs' % max(1, int(round(secs)))
        return '%d mins' % max(1, int(round(secs / 60.0)))

    def _update_estimate(self):
        if not self._total_pages:
            self._set_estimate(None, None)
            return
        self._set_estimate(self._total_pages, self._estimate_label())

    def _on_url_changed(self, text):
        """Any edit to the URL field re-arms the OPEN button."""
        if self._suppress_url_signal:
            return
        self._url_loaded = False
        self._update_open_button()

    def _set_url_box(self, text):
        """Write a URL into the box without re-arming the OPEN button."""
        self._suppress_url_signal = True
        try:
            self.url_edit.setText(text)
        finally:
            self._suppress_url_signal = False
        self._url_loaded = True
        self._update_open_button()

    def _on_browser_url_changed(self, url):
        """Mirror the thread the browser is on into the URL box."""
        try:
            text = url.toString() if hasattr(url, 'toString') else str(url)
        except Exception:
            return
        root, page = thread_url_from_browser(text)
        if not root:
            return
        self._detected_root = root
        box = self.url_edit.text().strip()
        if box and box != self._last_auto_root and box != root:
            # The user typed their own URL - leave it alone.
            return
        self._last_auto_root = root
        self._set_url_box(root)

    def _update_open_button(self):
        """Green while the box holds a valid URL and it is not loaded yet."""
        url = self.url_edit.text().strip()
        valid = False
        if url:
            try:
                r = urlparse(url)
                valid = bool(r.scheme and r.netloc)
            except ValueError:
                valid = False
        self._set_open_button_active(valid and not self._url_loaded)

    def _set_open_button_active(self, active):
        self.btn_open.setStyleSheet(btn_open_active() if active else btn_open_inactive())

    def _setup_ui(self):
        """Set up the UI with rounded container and XP theme."""
        # Main container with rounded corners
        self.main_container = QWidget()
        self.main_container.setObjectName('mainContainer')
        self.setCentralWidget(self.main_container)
        
        # Main layout
        main_layout = QVBoxLayout(self.main_container)
        main_layout.setContentsMargins(16, 16, 16, 16)
        main_layout.setSpacing(8)
        
        # Custom title bar
        title_bar = QWidget()
        title_bar.setObjectName('titleBar')
        title_bar.setFixedHeight(32)
        title_layout = QHBoxLayout(title_bar)
        title_layout.setContentsMargins(12, 0, 12, 0)
        title_layout.setSpacing(8)
        
        # Title label
        title_label = QLabel(app_window_title())
        title_label.setStyleSheet('color:%s; font:bold 11pt Tahoma;' % _COLORS['title_text'])
        title_layout.addWidget(title_label)
        title_layout.addStretch()
        
        # Window controls
        self.btn_minimize = QPushButton('_')
        self.btn_maximize = QPushButton('□')
        self.btn_close = QPushButton('×')
        for btn in (self.btn_minimize, self.btn_maximize, self.btn_close):
            btn.setFixedSize(28, 28)
            btn.setStyleSheet('''
                QPushButton {
                    background: transparent;
                    color: #ffffff;
                    border: none;
                    font: bold 10pt Tahoma;
                }
                QPushButton:hover {
                    background: %s;
                    border-radius: 3px;
                }''' % _COLORS['title_btn_hover'])
        self.btn_minimize.clicked.connect(self.showMinimized)
        self.btn_maximize.clicked.connect(self._toggle_maximize)
        self.btn_close.clicked.connect(self.close)
        
        title_layout.addWidget(self.btn_minimize)
        title_layout.addWidget(self.btn_maximize)
        title_layout.addWidget(self.btn_close)
        
        # Enable dragging on title bar
        title_bar.mousePressEvent = self._title_bar_mouse_press
        title_bar.mouseMoveEvent = self._title_bar_mouse_move
        title_bar.mouseReleaseEvent = self._title_bar_mouse_release
        
        # Main content layout
        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(12, 12, 12, 12)
        content_layout.setSpacing(10)
        
        # Header (clickable -> changelog)
        header = QLabel(app_heading())
        header.setStyleSheet('color:%s; font:bold 13pt Tahoma; padding: 6px 8px;' % _COLORS['heading_text'])
        header.setCursor(Qt.CursorShape.PointingHandCursor)
        header.setToolTip('Click for changelog')
        header.mousePressEvent = lambda e: self._show_changelog()
        content_layout.addWidget(header)
        
        # URL input row
        top = QHBoxLayout()
        top.setSpacing(10)
        top.setContentsMargins(8, 0, 8, 8)
        top.addWidget(QLabel('URL:'))
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText('Paste XenForo thread URL...')
        self.url_edit.setStyleSheet('background:#ffffff; color:#000000; border:2px inset #7a7a7a; padding:6px 10px; font:8pt Tahoma;')
        self.url_edit.setMinimumHeight(28)
        top.addWidget(self.url_edit, 1)
        self.btn_open = QPushButton('[OPEN IN EMBEDDED BROWSER]')
        self.btn_open.setFixedHeight(28)
        self.btn_open.setStyleSheet(btn_open_inactive())
        top.addWidget(self.btn_open)
        self.btn_go = QPushButton('[ARCHIVE]')
        self.btn_go.setFixedHeight(28)
        self.btn_go.setStyleSheet(btn_primary())
        top.addWidget(self.btn_go)
        self.btn_clear = QPushButton('[CLEAR]')
        self.btn_clear.setFixedHeight(28)
        self.btn_clear.setStyleSheet(btn_secondary())
        top.addWidget(self.btn_clear)
        self.btn_resume = QPushButton('[RESUME]')
        self.btn_resume.setFixedHeight(28)
        self.btn_resume.setEnabled(False)
        self.btn_resume.setStyleSheet(btn_secondary())
        top.addWidget(self.btn_resume)
        content_layout.addLayout(top)

        # Filters and output formats on one line.
        opt_row = QHBoxLayout()
        opt_row.setContentsMargins(8, 0, 8, 0)
        opt_row.setSpacing(8)
        opt_row.addWidget(QLabel('Include:'))
        self.chk_all = OutlineCheckBox('ALL')
        self.chk_all.setChecked(True)
        self.chk_pages = OutlineCheckBox('Pages')
        self.page_from = QLineEdit()
        self.page_to = QLineEdit()
        for box in (self.page_from, self.page_to):
            box.setFixedSize(28, 20)
            box.setAlignment(Qt.AlignmentFlag.AlignCenter)
            box.setMaxLength(4)
            box.setEnabled(False)
            box.setStyleSheet(
                'QLineEdit { background:#ffffff; color:#000000; border:2px inset #7a7a7a;'
                ' padding:0; font:8pt Tahoma; }'
                'QLineEdit:disabled { background:%s; color:%s; border-color:%s; }'
                % (_COLORS['dis_top'], _COLORS['dis_text'], _COLORS['dis_edge']))
        self.chk_tm_only = OutlineCheckBox('Threadmarks only')
        opt_row.addWidget(self.chk_all)
        opt_row.addWidget(self.chk_pages)
        opt_row.addWidget(self.page_from)
        opt_row.addWidget(QLabel('to'))
        opt_row.addWidget(self.page_to)
        opt_row.addWidget(self.chk_tm_only)

        divider = QLabel('|')
        divider.setStyleSheet('color:%s;' % _COLORS['label_text'])
        opt_row.addSpacing(10)
        opt_row.addWidget(divider)
        opt_row.addSpacing(10)

        opt_row.addWidget(QLabel('Save as:'))
        self.chk_html = OutlineCheckBox('HTML')
        self.chk_html.setChecked(True)
        self.chk_pdf = OutlineCheckBox('PDF')
        self.chk_epub = OutlineCheckBox('EPUB')
        opt_row.addWidget(self.chk_html)
        opt_row.addWidget(self.chk_pdf)
        opt_row.addWidget(self.chk_epub)
        opt_row.addStretch()
        content_layout.addLayout(opt_row)

        # Mutually exclusive include selection, at least one always checked.
        self.chk_all.toggled.connect(self._on_all_toggled)
        self.chk_pages.toggled.connect(self._on_pages_toggled)
        self.chk_tm_only.toggled.connect(self._on_tm_only_toggled)
        # Single output format, at least one always checked.
        for box in (self.chk_html, self.chk_pdf, self.chk_epub):
            box.toggled.connect(self._on_fmt_toggled)

        self.status_label = QLabel('')
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet('color:%s; font:8pt Tahoma;' % _COLORS['dim_text'])
        content_layout.addWidget(self.status_label)
        
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        self.progress.setRange(0, 100)
        self.progress.setStyleSheet('''
            QProgressBar {
                border: 2px inset #7a7a7a;
                background: #ffffff;
                color: #000000;
                border-radius: 2px;
                text-align: center;
                font: 8pt Tahoma;
            }
            QProgressBar::chunk {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #4f9b4f, stop:1 #2f6b34);
                border-radius: 1px;
            }
        ''')
        content_layout.addWidget(self.progress)
        
        # Browser container (lazy-loaded)
        self.browser_container = QWidget()
        self.browser_container.setMinimumHeight(400)
        self.browser_container.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.browser_container.setStyleSheet('border: 2px inset #7a7a7a; background: #ffffff; border-radius: 2px;')
        self.browser_layout = QVBoxLayout(self.browser_container)
        self.browser_layout.setContentsMargins(4, 4, 4, 4)
        self.browser_layout.setSpacing(0)
        content_layout.addWidget(self.browser_container, 1)
        
        # Info bar
        self.info_label = QLabel('Thread downloading EST: -- Pages = --. Saving PDF or EPUB may be slower than HTML repacking.')
        self.info_label.setStyleSheet('color:%s; font:8pt Tahoma; padding: 6px 8px;' % _COLORS['dim_text'])
        content_layout.addWidget(self.info_label)
        
        # Build main layout
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        main_layout.addWidget(title_bar)
        main_layout.addWidget(content)
        
        # Create a container widget for the central widget
        container = QWidget()
        container.setObjectName('mainContainer')
        container.setLayout(main_layout)
        self.setCentralWidget(container)
        
        # Initialize browser as None for lazy loading
        self.browser = None
        
        # Initialize variables
        self._temp_dir = None
        self._page_html = None
        self._html_ready = False
        self._current_page = 0
        self._total_pages = 0
        self._thread_title = ''
        self._saved_files = []
        self._base_url = ''
        self._thread_title = ''
        self._saved_files = []
        self._base_url_str = ''
        self._pending_archive = False
        self._drag_pos = None

    def _apply_xp_theme(self):
        """Apply Windows XP Royale Energy Blue (taskbar / start menu colours)."""
        # Use Windows XP style
        QApplication.setStyle(QStyleFactory.create('windows'))
        
        # Royale Energy Blue: glossy taskbar blue, start-menu blue body
        self.setStyleSheet(build_stylesheet(_COLORS))

        # Set application font to Tahoma (XP default)
        font = QFont('Tahoma', 8)
        self.setFont(font)

    def _create_browser(self):
        """Lazy-create the embedded browser."""
        if self.browser is not None:
            return
        self.browser = QWebEngineView()
        self.browser.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.browser.setStyleSheet('background:#ffffff; border: 2px inset #7a7a7a;')
        self.browser.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.browser.loadStarted.connect(self._on_load_started)
        self.browser.loadFinished.connect(self._on_load_finished)
        self.browser.urlChanged.connect(self._on_browser_url_changed)
        self.browser_layout.addWidget(self.browser)

    # Mouse event handlers for frameless window dragging
    def _title_bar_mouse_press(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def _title_bar_mouse_move(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton and self._drag_pos is not None:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()

    def _title_bar_mouse_release(self, event):
        self._drag_pos = None
        event.accept()

    def _toggle_maximize(self):
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def on_open(self):
        url = self.url_edit.text().strip()
        if not url:
            self.set_status('Enter a thread URL first.', 'err')
            return
        try:
            r = urlparse(url)
            if not r.scheme or not r.netloc:
                raise ValueError
        except ValueError:
            self.set_status('Invalid URL.', 'err')
            return

        self._reset_archive_state()
        
        # Lazy-load browser on first open
        if self.browser is None:
            self._create_browser()
        
        self.browser.setUrl(QUrl(url))
        self._url_loaded = True
        self._set_open_button_active(False)
        self.set_status('Browser loaded. Solve any Cloudflare / CAPTCHA in the embedded window, then click [ARCHIVE].')

    def on_archive(self):
        url = self.url_edit.text().strip()
        if not url:
            # Fall back to the thread the browser is sitting on.
            current = self.browser.url().toString() if self.browser is not None else ''
            root, page = thread_url_from_browser(current)
            if root:
                url = root
                self._last_auto_root = root
                self._set_url_box(root)
            else:
                self.set_status('Not a thread page - browse to a thread first.', 'err')
                return
        try:
            r = urlparse(url)
            if not r.scheme or not r.netloc:
                raise ValueError
        except ValueError:
            self.set_status('Invalid URL.', 'err')
            return

        # Fail condition: a forum directory, board index or any other page.
        root, root_page = thread_url_from_browser(url)
        if not root:
            self.set_status('Not a thread URL - expected .../threads/<slug>/', 'err')
            return
        url = root

        # If URL changed, re-open it and wait for load, then start archive
        if self.browser is None:
            self._create_browser()

        # Threadmarks only: read the threadmarks index first and visit only
        # the pages that hold threadmarked posts.
        if self.chk_tm_only.isChecked():
            self._start_tm_run(url)
            return

        current_url = self.browser.url().toString()
        current_root, current_page = thread_url_from_browser(current_url)
        if current_root != url or current_page != 1:
            self._reset_archive_state()
            self._page_started_at = time.monotonic()
            self.browser.setUrl(QUrl(url))
            self.set_status('Loading new URL...')
            # Wait for load, then start archive
            self._pending_archive = True
            return

        # Same URL - reset archive state and start
        self._reset_archive_state()
        token = self._run_token
        self._page_html = None
        self._html_ready = False
        self._saved_files = []
        self._current_page = 0
        self._total_pages = 0
        self._thread_title = ''
        self._base_url_str = ''
        self.progress.setVisible(True)
        self.progress.setValue(0)
        self.set_status('Getting page 1 HTML...')
        self._get_page_html(self._on_got_page1, token)

    def _get_page_html(self, callback=None, token=None):
        """Get page HTML via runJavaScript with a callback."""
        self._html_ready = False
        self._page_html = None
        if token is not None and token != self._run_token:
            return
        try:
            self.browser.page().runJavaScript(
                "document.documentElement.outerHTML;",
                0,  # default world
                lambda result: self._on_html_got(result, callback, token)
            )
        except Exception as exc:
            self.set_status('JavaScript error: %s' % exc, 'err')

    def _on_html_got(self, result, callback=None, token=None):
        if token is not None and token != self._run_token:
            return
        try:
            self._page_html = result
            self._html_ready = True
            if callback:
                callback(token)
        except Exception as exc:
            self.set_status('Callback error: %s' % exc, 'err')

    def _on_got_page1(self, token=None):
        try:
            if token is not None and token != self._run_token:
                return
            html = self._page_html
            if not html or len(html) < 100:
                self.set_status('Failed to get page 1 HTML. Is the page loaded?', 'err')
                return

            root, page = thread_url_from_browser(
                self.browser.url().toString() if self.browser is not None else '')
            if root:
                self._base_url_str = root
            total = max(1, page_count_from_html(html, self._base_url_str))
            title = thread_title_from_html(html)
            self._thread_pages = total

            if getattr(self, 'chk_pages', None) is not None and self.chk_pages.isChecked():
                start, end = clamp_page_range(
                    self.page_from.text(), self.page_to.text(), total)
                self.page_from.setText(str(start))
                self.page_to.setText(str(end))
                if start > end:
                    self.progress.setVisible(False)
                    self._cleanup_capture()
                    self.set_status('From page must be less than or equal to To page.', 'err')
                    return
                self._range_mode = True
                self._range_start = start
                self._range_end = end
                self._total_pages = end - start + 1
                self._current_page = start
            else:
                self._range_mode = False
                self._range_start = 1
                self._range_end = total
                self._total_pages = total
                self._current_page = 1

            self._thread_title = title
            self._saved_files = []
            self._page_attempts = 0
            self._update_estimate()

            if self._total_pages >= LONG_RUN_PAGES:
                reply = QMessageBox.question(
                    self, 'Long thread',
                    'Thread: %d pages - est. %s - continue?' % (self._total_pages, self._estimate_label()),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No)
                if reply != QMessageBox.StandardButton.Yes:
                    self._abort_run('Cancelled.')
                    return

            if self._range_mode and self._range_start > 1:
                self._request_page(self._range_start, token)
            else:
                # Save page 1
                self._save_current_page(1, token)
        except Exception as exc:
            self.set_status('Page 1 error: %s' % exc, 'err')

    def _save_current_page(self, page_num, token=None):
        """Save current page HTML to file."""
        if token is not None and token != self._run_token:
            return
        try:
            html = self._page_html
            if not html or len(html) < 100:
                self._handle_page_failure(page_num, 'Empty HTML')
                return

            # A Cloudflare interstitial or a page without posts is never a page.
            info = inspect_page(html)
            if info.get('rate_limited'):
                marker = info.get('marker') or 'rate limit'
                self._handle_page_failure(page_num, 'Rate limited (%s)' % marker,
                                          rate_limited=True, retry_after=info.get('retry_after'))
                return
            if info['challenge']:
                if not self._regrab_attempted:
                    self._regrab_attempted = True
                    self.set_status('Page %d looks blocked - re-checking...' % page_num)
                    token = self._run_token
                    QTimer.singleShot(2000, lambda t=token: self._get_page_html(self._on_got_page1, t))
                    return
                self._regrab_attempted = False
                marker = info.get('marker') or 'challenge'
                self._handle_page_failure(page_num, 'Cloudflare challenge (%s)' % marker)
                return
            if info['posts'] <= 0:
                self._handle_page_failure(page_num, 'No posts')
                return
            self._regrab_attempted = False

            # Measure the page cycle (request issued -> validated page in hand).
            # Only valid pages are timed, so a challenge page cannot skew the estimate.
            if self._page_started_at is not None:
                self._page_cycles.append(time.monotonic() - self._page_started_at)
                self._page_started_at = None

            path = os.path.join(self._temp_dir, 'page_%03d.html' % page_num)
            with open(path, 'w', encoding='utf-8') as f:
                f.write(html)
            self._saved_files.append((page_num, path))
            self._page_attempts = 0
            if self._slow_pages > 0:
                self._slow_pages -= 1

            done = len(self._saved_files)
            self.set_status('Saved page %d of %d' % (done, self._total_pages))
            self.progress.setValue(int(done / max(self._total_pages, 1) * 100))
            self._update_estimate()

            if page_num < self._active_last_page():
                self._current_page += 1
                self._request_page(self._current_page, token)
            else:
                self._finalize_archive()
        except Exception as exc:
            self.set_status('Save page error: %s' % exc, 'err')

    def _active_last_page(self):
        """Last actual page number the current run may request."""
        if getattr(self, '_range_mode', False):
            return self._range_end
        return self._total_pages

    def _request_page(self, page_num, token=None):
        """Navigate to a page and arm the per-page watchdog."""
        if token is not None and token != self._run_token:
            return
        try:
            url = page_url(self.browser.url().toString(), page_num)
            self._page_started_at = time.monotonic()
            self._watchdog.start(PAGE_TIMEOUT_MS)
            self.browser.setUrl(QUrl(url))
        except Exception as exc:
            self.set_status('Navigate error: %s' % exc, 'err')

    def _handle_page_failure(self, page_num, reason, load_failure=False,
                             rate_limited=False, retry_after=None):
        """A page failed. It is never counted as a page."""
        self._watchdog.stop()
        self._page_started_at = None
        limit = LOAD_ATTEMPTS if load_failure else CONTENT_ATTEMPTS
        self._page_attempts += 1
        if self._page_attempts < limit:
            if rate_limited:
                backoff = RATE_LIMIT_BACKOFF_MS[min(self._page_attempts - 1, len(RATE_LIMIT_BACKOFF_MS) - 1)]
                if retry_after:
                    backoff = max(backoff, int(retry_after) * 1000)
                self._slow_pages = RATE_LIMIT_DELAY_PAGES
            else:
                backoff = RETRY_BACKOFF_MS[min(self._page_attempts - 1, len(RETRY_BACKOFF_MS) - 1)]
            self.set_status('%s on page %d - retry %d/%d in %d s'
                            % (reason, page_num, self._page_attempts, limit - 1, backoff // 1000), 'err')
            token = self._run_token
            QTimer.singleShot(backoff, lambda t=token: self._retry_page(page_num, t))
            return
        if load_failure:
            # A page that will not load stops the run. Captured pages are kept.
            self._abort_run('%s on page %d - archive stopped' % (reason, page_num), keep_partial=True)
            return
        # Not a thread page: pause for manual intervention.
        self._paused = True
        self._pause_page = page_num
        self._pause_reason = reason
        self.btn_resume.setEnabled(True)
        self.set_status('%s on page %d - solve it in the browser window, then [RESUME]' % (reason, page_num), 'err')

    def _retry_page(self, page_num, token=None):
        if token is not None and token != self._run_token:
            return
        if self._paused:
            return
        self._request_page(page_num, token)

    # ------------------------------------------------------- threadmarks only
    def _start_tm_run(self, url):
        """Threadmarks only: read the index, then visit only its pages."""
        self._reset_archive_state()
        self._tm_mode = True
        self._base_url_str = url
        self._tm_phase = 'index'
        first = _tm_index_key(threadmarks_index_url(url)) or threadmarks_index_url(url)
        self._tm_index_queue = [first]
        self._tm_index_seen = set([first])
        self.progress.setVisible(True)
        self.progress.setValue(0)
        self.set_status('Loading threadmarks index...')
        self._tm_navigate(first)

    def _tm_navigate(self, url):
        """Load one threadmarks index or post page under the run guards."""
        self._tm_current_url = url
        self._page_started_at = time.monotonic()
        self._watchdog.start(PAGE_TIMEOUT_MS)
        self.browser.setUrl(QUrl(url))

    def _tm_measure(self):
        if self._page_started_at is not None:
            self._page_cycles.append(time.monotonic() - self._page_started_at)
            self._page_started_at = None

    def _tm_estimate(self):
        """Pages the threadmarks run needs, from the entries/page seen so far."""
        done_pages = len(self._saved_files)
        resolved = self._tm_total - len(self._tm_todo)
        est = None
        if done_pages and resolved:
            est = (self._tm_total * done_pages + resolved - 1) // resolved
            est = max(done_pages, est)
        if est is None:
            est = max(1, self._tm_total)  # nothing measured: one entry per page
        if self._tm_thread_pages:
            # A threadmarked page cannot be outside the thread itself.
            est = min(est, self._tm_thread_pages)
        self._total_pages = max(1, est)
        self._update_estimate()

    def _tm_on_index(self, html):
        self._tm_measure()
        self._tm_index_pages += 1
        self._page_attempts = 0
        self._regrab_attempted = False
        if self._slow_pages > 0:
            self._slow_pages -= 1
        if not self._thread_title:
            self._thread_title = thread_title_from_html(html)
        parsed = parse_threadmarks_index(html, self._tm_current_url)
        for pid, url in parsed['entries']:
            if pid not in self._tm_entries:
                self._tm_entries[pid] = url
                self._tm_todo[pid] = url
        for url in parsed['index_urls']:
            key = _tm_index_key(url) or url
            if key not in self._tm_index_seen:
                self._tm_index_seen.add(key)
                self._tm_index_queue.append(key)
        if self._tm_index_queue:
            nxt = self._tm_index_queue.pop(0)
            self.set_status('Reading threadmarks index... %d entries' % len(self._tm_entries))
            self._tm_navigate(nxt)
            return
        self._tm_total = len(self._tm_entries)
        if not self._tm_total:
            self.set_status('No threadmarks found in this thread - use ALL to archive it.', 'err')
            self.progress.setVisible(False)
            self._cleanup_capture()
            return
        self._page_attempts = 0
        self._tm_phase = 'probe'
        self._tm_probe_url = self._base_url_str
        self.set_status('Reading thread page count...')
        self._tm_navigate(self._tm_probe_url)

    def _tm_on_probe(self, html):
        """Thread page 1: read the thread's page count, keep the page if it
        holds threadmarked posts, then confirm and start the post pages."""
        self._tm_measure()
        self._page_attempts = 0
        self._regrab_attempted = False
        if self._slow_pages > 0:
            self._slow_pages -= 1
        if not self._thread_title:
            self._thread_title = thread_title_from_html(html)
        self._tm_thread_pages = max(1, page_count_from_html(html, self._base_url_str))
        posts = extract_posts_from_html(html, self._base_url_str)
        page_ids = set(filter(None, (post_id_of(p.get('id')) for p in posts)))
        hits = set(self._tm_todo) & page_ids
        if hits:
            path = os.path.join(self._temp_dir, 'tm_%03d.html' % (len(self._saved_files) + 1))
            with open(path, 'w', encoding='utf-8') as f:
                f.write(html)
            self._saved_files.append((len(self._saved_files) + 1, path))
            self._tm_seen_post_ids |= page_ids
            for pid in hits:
                self._tm_todo.pop(pid, None)
            resolved = self._tm_total - len(self._tm_todo)
            self.progress.setValue(int(resolved / max(self._tm_total, 1) * 100))
        self._tm_phase = 'page'
        self._tm_estimate()
        if self._total_pages >= LONG_RUN_PAGES:
            reply = QMessageBox.question(
                self, 'Long thread',
                'Threadmarks: %d entries - est. %d pages - est. %s - continue?'
                % (self._tm_total, self._total_pages, self._estimate_label()),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if reply != QMessageBox.StandardButton.Yes:
                self._abort_run('Cancelled.')
                return
        self._tm_next()

    def _tm_next(self):
        if not self._tm_todo:
            self._finalize_archive()
            return
        pid, url = next(iter(self._tm_todo.items()))
        page = urlunparse(urlparse(url)._replace(fragment=''))
        # Every threadmark that points at the same page is resolved by one load.
        self._tm_page_pids = [p for p, u in self._tm_todo.items()
                              if urlunparse(urlparse(u)._replace(fragment='')) == page]
        self._tm_current_post = pid
        self._tm_target_retried = False
        self._tm_phase = 'page'
        self._tm_navigate(page)

    def _tm_on_page(self, html):
        self._tm_measure()
        self._page_attempts = 0
        if self._slow_pages > 0:
            self._slow_pages -= 1
        posts = extract_posts_from_html(html, self._base_url_str)
        page_ids = set(filter(None, (post_id_of(p.get('id')) for p in posts)))
        hits = set(self._tm_todo) & page_ids
        expected = (set(self._tm_page_pids)
                    if self._tm_current_post in self._tm_page_pids
                    else set([self._tm_current_post]))
        if not hits:
            # The server returned a page that does not hold the threadmarked
            # post we asked for. One retry, then those entries are given up.
            if not self._tm_target_retried:
                self._tm_target_retried = True
                self.set_status('Threadmark post not found on the page - retrying...')
                token = self._run_token
                QTimer.singleShot(RETRY_BACKOFF_MS[0], lambda t=token: self._retry_tm(t))
                return
            for pid in (expected | set([self._tm_current_post])):
                self._tm_todo.pop(pid, None)
            self._tm_estimate()
            self._tm_next()
            return
        path = os.path.join(self._temp_dir, 'tm_%03d.html' % (len(self._saved_files) + 1))
        with open(path, 'w', encoding='utf-8') as f:
            f.write(html)
        self._saved_files.append((len(self._saved_files) + 1, path))
        self._tm_seen_post_ids |= page_ids
        for pid in hits:
            self._tm_todo.pop(pid, None)
        resolved = self._tm_total - len(self._tm_todo)
        self.progress.setValue(int(resolved / max(self._tm_total, 1) * 100))
        self._tm_estimate()
        self.set_status('Saved threadmark page %d - %d/%d threadmarks'
                        % (len(self._saved_files), resolved, self._tm_total))
        self._tm_next()

    def _on_got_tm_page(self, token=None):
        """HTML of the current threadmarks index or threadmarked post page."""
        try:
            if token is not None and token != self._run_token:
                return
            html = self._page_html
            if not html or len(html) < 100:
                self._handle_tm_failure('Empty HTML')
                return
            info = inspect_page(html)
            if info.get('rate_limited'):
                self._handle_tm_failure('Rate limited (%s)' % (info.get('marker') or 'rate limit'),
                                        rate_limited=True, retry_after=info.get('retry_after'))
                return
            if info['challenge']:
                if not self._regrab_attempted:
                    self._regrab_attempted = True
                    self.set_status('Page looks blocked - re-checking...')
                    token = self._run_token
                    QTimer.singleShot(2000, lambda t=token: self._get_page_html(self._on_got_tm_page, t))
                    return
                self._regrab_attempted = False
                self._handle_tm_failure('Cloudflare challenge (%s)' % (info.get('marker') or 'challenge'))
                return
            self._regrab_attempted = False
            if self._tm_phase == 'index':
                browser_url = (self.browser.url().toString()
                               if self.browser is not None else '')
                root, page = thread_url_from_browser(browser_url)
                if root and '/threadmarks' not in urlparse(browser_url).path.lower() \
                        and info['posts'] > 0:
                    # A threadmarks url that redirects to the thread itself.
                    self._tm_fallback()
                    return
                self._tm_on_index(html)
                return
            if info['posts'] <= 0:
                self._handle_tm_failure('No posts')
                return
            if self._tm_phase == 'probe':
                self._tm_on_probe(html)
                return
            self._tm_on_page(html)
        except Exception as exc:
            self.set_status('Threadmarks error: %s' % exc, 'err')

    def _tm_fallback(self):
        """Threadmarks path unavailable: run the whole thread, keep the filter."""
        self._tm_mode = False
        self._tm_phase = ''
        self._tm_page_pids = []
        self._page_attempts = 0
        self._regrab_attempted = False
        self._pending_archive = True
        self._page_started_at = time.monotonic()
        self.set_status('Threadmarks unavailable - downloading the whole thread, then keeping threadmarks...', 'err')
        self.browser.setUrl(QUrl(self._base_url_str))

    def _handle_tm_failure(self, reason, load_failure=False, rate_limited=False,
                           retry_after=None):
        """A threadmarks index / post page failed. Same policy as thread pages."""
        self._watchdog.stop()
        self._page_started_at = None
        limit = LOAD_ATTEMPTS if load_failure else CONTENT_ATTEMPTS
        self._page_attempts += 1
        if self._page_attempts < limit:
            if rate_limited:
                backoff = RATE_LIMIT_BACKOFF_MS[min(self._page_attempts - 1, len(RATE_LIMIT_BACKOFF_MS) - 1)]
                if retry_after:
                    backoff = max(backoff, int(retry_after) * 1000)
                self._slow_pages = RATE_LIMIT_DELAY_PAGES
            else:
                backoff = RETRY_BACKOFF_MS[min(self._page_attempts - 1, len(RETRY_BACKOFF_MS) - 1)]
            self.set_status('%s on threadmarks - retry %d/%d in %d s'
                            % (reason, self._page_attempts, limit - 1, backoff // 1000), 'err')
            token = self._run_token
            QTimer.singleShot(backoff, lambda t=token: self._retry_tm(t))
            return
        if load_failure:
            # Never throw the run away because one threadmarks page would not
            # load: download the whole thread and let the filter keep marks.
            self._tm_fallback()
            return
        self._paused = True
        self._pause_reason = reason
        self.btn_resume.setEnabled(True)
        self.set_status('%s on threadmarks - solve it in the browser window, then [RESUME]'
                        % reason, 'err')

    def _retry_tm(self, token=None):
        if token is not None and token != self._run_token:
            return
        if self._paused:
            return
        self._tm_navigate(self._tm_current_url)

    def _on_watchdog_timeout(self):
        if self._paused:
            return
        if self._tm_mode:
            self._handle_tm_failure('Load timeout', load_failure=True)
            return
        page = self._current_page
        if page <= 0 or page > self._active_last_page():
            return
        self._handle_page_failure(page, 'Load timeout', load_failure=True)

    def on_resume(self):
        """Continue a paused run on the same page."""
        if not self._paused:
            return
        self._paused = False
        self._pause_page = 0
        self._pause_reason = ''
        self._page_attempts = 0
        self.btn_resume.setEnabled(False)
        token = self._run_token
        if self._tm_mode:
            self.set_status('Resuming threadmarks ...')
            self._tm_navigate(self._tm_current_url)
            return
        self.set_status('Resuming page %d ...' % self._current_page)
        self._request_page(self._current_page, token)

    def _abort_run(self, reason, keep_partial=False):
        """Stop the run. Pending callbacks of this run are invalidated."""
        self._run_token += 1
        self._watchdog.stop()
        self._page_started_at = None
        self._paused = False
        self.btn_resume.setEnabled(False)
        self.progress.setVisible(False)
        if keep_partial and self._saved_files:
            self.set_status('%s - saving %d captured page(s)' % (reason, len(self._saved_files)), 'err')
            self._finalize_archive()
        else:
            self.set_status(reason, 'err')
            if self._temp_dir and os.path.isdir(self._temp_dir):
                shutil.rmtree(self._temp_dir, ignore_errors=True)

    def _next_delay(self):
        """Inter-page pause; stretched while recovering from a rate limit."""
        delay = random.randint(DELAY_MIN_MS, DELAY_MAX_MS)
        if self._slow_pages > 0:
            delay *= RATE_LIMIT_DELAY_FACTOR
        return delay

    def _on_load_started(self):
        self._load_started_at = time.monotonic()

    def _on_load_finished(self, ok):
        """Called when a page finishes loading."""
        now = time.monotonic()
        if self._load_started_at is not None:
            self._load_duration = now - self._load_started_at
        self._watchdog.stop()

        if self._paused:
            # Paused: never capture whatever the user browses to.
            return

        if self._tm_mode:
            if not ok:
                self._page_started_at = None
                self._handle_tm_failure('Load failed', load_failure=True)
                return
            delay = self._next_delay()
            token = self._run_token
            QTimer.singleShot(delay, lambda t=token: self._get_page_html(self._on_got_tm_page, t))
            return

        if not ok:
            # A failed load is a page failure, never a page.
            self._page_started_at = None
            if self._pending_archive:
                self._pending_archive = False
                self.set_status('Page load failed.', 'err')
                return
            if self._current_page > 0 and self._current_page <= self._active_last_page():
                self._handle_page_failure(self._current_page, 'Load failed', load_failure=True)
            return

        if self._pending_archive:
            self._pending_archive = False
            token = self._run_token
            delay = self._next_delay()
            QTimer.singleShot(delay, lambda t=token: self._get_page_html(self._on_got_page1, t))
            return

        if self._current_page > 0 and self._current_page <= self._active_last_page():
            # Give JS a moment to render, then get HTML. The pause is random.
            delay = self._next_delay()
            token = self._run_token
            QTimer.singleShot(delay, lambda t=token: self._get_page_html(self._on_got_next_page, t))

    def _on_got_next_page(self, token=None):
        try:
            if token is not None and token != self._run_token:
                return
            self._save_current_page(self._current_page, token)
        except Exception as exc:
            self.set_status('Next page error: %s' % exc, 'err')

    def _finalize_archive(self):
        try:
            self.set_status('Extracting posts from saved pages...')
            posts = []
            # The source link is the thread root, not the last page visited.
            base_str = self._base_url_str or self.browser.url().toString()
            base = urlparse(base_str)
            base = base._replace(query='', fragment='')
            base_str = urlunparse(base)

            for page_num, path in self._saved_files:
                try:
                    with open(path, 'r', encoding='utf-8', errors='ignore') as f:
                        html = f.read()
                except Exception:
                    continue
                posts.extend(extract_posts_from_html(html, base_str))

            # Optional filter: threadmarked posts only.
            tm_only = getattr(self, 'chk_tm_only', None)
            if tm_only is not None and tm_only.isChecked():
                posts = filter_threadmarked(posts)

            if not posts:
                self.set_status('No posts found in any saved page.', 'err')
                return

            archived_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
            total = len(self._saved_files)
            self._last_posts = posts
            self._base_url_str = base_str
            html_out = build_archive_html(self._thread_title, base_str, total, posts, datetime.datetime.now(datetime.timezone.utc).isoformat())
            fname = default_archive_name(self._thread_title, base_str)

            fmts = self._selected_formats()
            if not fmts:
                self.set_status('Select at least one save format.', 'err')
                self._cleanup_capture()
                return

            # Save to user-selected location
            path, _ = QFileDialog.getSaveFileName(
                self, 'Save archive as',
                os.path.join(os.path.expanduser('~'), 'Downloads', fname),
                'HTML (*.htm *.html);;PDF (*.pdf);;EPUB (*.epub);;All files (*.*)'
            )
            if not path:
                self.set_status('Cancelled.', '')
                self._cleanup_capture()
                return

            base_path = re.sub(r'\.(?:htm|html|pdf|epub)$', '', path, flags=re.IGNORECASE)
            if not base_path:
                base_path = path
            if BAD_CHARS_RE.search(os.path.basename(base_path)):
                self.set_status('Could not save the archive - invalid characters in the file name.', 'err')
                self._cleanup_capture()
                return

            self._export_archive(html_out, posts, fmts, base_path)
        except Exception as exc:
            self.set_status('Finalize error: %s' % exc, 'err')
            self._cleanup_capture()

    def _cleanup_capture(self):
        self.progress.setVisible(False)
        if getattr(self, '_temp_dir', '') and os.path.isdir(self._temp_dir):
            shutil.rmtree(self._temp_dir, ignore_errors=True)
        self._temp_dir = ''

    def _export_archive(self, html_out, posts, fmts, base_path):
        """Write every selected format, then report. PDF finishes async."""
        saved = []
        errors = []

        if 'html' in fmts:
            out = base_path + '.htm'
            try:
                with open(out, 'w', encoding='utf-8') as f:
                    f.write(html_out)
                saved.append(out)
            except OSError as exc:
                errors.append('HTML: %s' % exc)

        if 'epub' in fmts:
            out = base_path + '.epub'
            try:
                self.set_status('Saving EPUB...')
                QApplication.processEvents()
                build_epub(posts, self._thread_title, self._base_url_str,
                           out, log=self._epub_progress)
                saved.append(out)
            except Exception as exc:
                errors.append('EPUB: %s' % exc)

        if 'pdf' in fmts:
            self._start_pdf_export(html_out, base_path + '.pdf', saved, errors)
            return

        self._finish_exports(saved, errors)

    def _epub_progress(self, msg):
        self.set_status(msg)
        QApplication.processEvents()

    def _start_pdf_export(self, html_out, pdf_path, saved, errors):
        self._pdf_saved = saved
        self._pdf_errors = errors
        self._pdf_path = pdf_path
        self._pdf_done = False
        self.set_status('Saving PDF...')
        temp_dir = self._temp_dir if getattr(self, '_temp_dir', '') and os.path.isdir(self._temp_dir) else tempfile.mkdtemp()
        src = os.path.join(temp_dir, 'print_preview.html')
        try:
            with open(src, 'w', encoding='utf-8') as f:
                f.write(html_out)
        except OSError as exc:
            errors.append('PDF: %s' % exc)
            self._finish_exports(saved, errors)
            return

        view = QWebEngineView()
        view.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        view.resize(1100, 1400)
        self._pdf_view = view
        page = view.page()
        page.pdfPrintingFinished.connect(self._on_pdf_finished)
        page.loadFinished.connect(self._on_pdf_loaded)
        try:
            page.renderProcessTerminated.connect(self._on_pdf_crash)
        except Exception:
            pass
        QTimer.singleShot(240000, self._on_pdf_timeout)
        view.load(QUrl.fromLocalFile(src))

    def _on_pdf_loaded(self, ok):
        if not ok:
            self._pdf_errors.append('PDF: could not render the archive')
            self._finish_exports(self._pdf_saved, self._pdf_errors)
            return
        # Give images and fonts a moment to settle before paginating.
        QTimer.singleShot(800, self._print_pdf)

    def _print_pdf(self):
        if self._pdf_done or not getattr(self, '_pdf_view', None):
            return
        page = self._pdf_view.page()
        try:
            from PyQt6.QtCore import QMarginsF
            from PyQt6.QtGui import QPageLayout, QPageSize
            layout = QPageLayout(
                QPageSize(QPageSize.PageSizeId.A4),
                QPageLayout.Orientation.Portrait,
                QMarginsF(12, 12, 12, 12),
                QPageLayout.Unit.Millimeter)
            page.printToPdf(self._pdf_path, layout)
        except Exception:
            page.printToPdf(self._pdf_path)
        self.set_status('Saving PDF... paginating')

    def _on_pdf_finished(self, path, ok):
        if self._pdf_done:
            return
        if ok:
            self._pdf_saved.append(path)
        else:
            self._pdf_errors.append('PDF: printing failed')
        self._finish_exports(self._pdf_saved, self._pdf_errors)

    def _on_pdf_crash(self, *args):
        if self._pdf_done:
            return
        self._pdf_errors.append('PDF: renderer stopped')
        self._finish_exports(self._pdf_saved, self._pdf_errors)

    def _on_pdf_timeout(self):
        if self._pdf_done:
            return
        self._pdf_errors.append('PDF: timed out')
        self._finish_exports(self._pdf_saved, self._pdf_errors)

    def _finish_exports(self, saved, errors):
        self._pdf_done = True
        view = getattr(self, '_pdf_view', None)
        self._pdf_view = None
        if view is not None:
            try:
                view.stop()
                view.deleteLater()
            except Exception:
                pass

        names = ', '.join(os.path.basename(p) for p in saved)
        if saved and not errors:
            self.set_status('Saved: %s (%d posts)' % (names, len(getattr(self, '_last_posts', []))), 'ok')
        elif saved:
            self.set_status('Saved: %s. Failed - %s' % (names, '; '.join(errors)), 'err')
        else:
            self.set_status('Nothing saved. %s' % ('; '.join(errors) or 'unknown error'), 'err')
        self._cleanup_capture()


def _close_splash():
    """Close the PyInstaller bootloader splash once the window is up."""
    try:
        import pyi_splash
        pyi_splash.close()
    except Exception:
        pass


def main():
    app = QApplication(sys.argv)
    app.setApplicationName('XenForo Thread Archiver')

    lock = QLockFile(os.path.join(QDir.tempPath(), 'xenforo-thread-archiver.lock'))
    lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        _close_splash()
        QMessageBox.information(None, app_window_title(), 'Already running.')
        sys.exit(0)
    
    # Global exception handler
    def handle_exception(exc_type, exc_value, exc_traceback):
        import traceback
        error_msg = ''.join(traceback.format_exception(exc_type, exc_value, exc_traceback))
        print('UNHANDLED EXCEPTION:', error_msg)
        _close_splash()
    
    sys.excepthook = handle_exception
    
    win = ArchiverWindow()
    win.show()
    _close_splash()
    sys.exit(app.exec())


if __name__ == '__main__':
    main()