"""Checks the OPEN button colour state machine and both build themes.

- archiver build  -> Royale Energy Blue
- sequential build -> green
"""
import sys
from PyQt6.QtWidgets import QApplication
import archiver

app = QApplication(sys.argv)

results = []


def report(label, ok, extra=''):
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {label:<40} {extra}")


def state(w):
    if w.btn_open.styleSheet() == archiver.btn_open_active():
        return 'ACTIVE'
    if w.btn_open.styleSheet() == archiver.btn_open_inactive():
        return 'INACTIVE'
    return 'UNKNOWN'


BLUE = ('#6aa7ea', '#0f3f8f', '#4a8fe0', '#1a4f9e', '#7ab4f2', '#1a5fb5')
GREEN = ('#4f9b4f', '#2f6b34', '#357a3b', '#5ab35e', '#1e4d23', '#3f8f43',
         '#ece9d8', '#6ac46e')


def theme_check(w, name, want, avoid):
    ss = w.styleSheet()
    present = [c for c in want if c in ss]
    missing = [c for c in avoid if c in ss]
    report(f'{name}: theme colours present', present, f'present={present}')
    report(f'{name}: other theme colours absent', not missing, f'leaked={missing}')
    report(f'{name}: OPEN active uses theme colour',
           archiver._COLORS['open_top'] in archiver.btn_open_active(),
           archiver._COLORS['open_top'])
    report(f'{name}: OPEN inactive uses theme colour',
           archiver._COLORS['sec_top'] in archiver.btn_open_inactive(),
           archiver._COLORS['sec_top'])
    report(f'{name}: primary button uses theme colour',
           archiver._COLORS['pri_top'] in archiver.btn_primary(),
           archiver._COLORS['pri_top'])


# --------------------------------------------------------- archiver build (blue)
archiver.apply_theme('royale')
w = archiver.ArchiverWindow()
w.show()

print('--- OPEN button state machine (archiver / royale) ---')


def check(label, expected):
    got = state(w)
    ok = got == expected
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {label:<38} expected={expected:<16} got={got}")


check('empty input', 'INACTIVE')
w.url_edit.setText('not a url')
check('invalid url', 'INACTIVE')
w.url_edit.setText('https://forums.spacebattles.com/threads/x.1/')
check('valid url', 'ACTIVE')
w.btn_open.click()
check('after OPEN clicked (url loaded)', 'INACTIVE')
w.url_edit.setText('https://forums.spacebattles.com/threads/y.2/')
check('url edited again', 'ACTIVE')
w.btn_clear.click()
check('after CLEAR', 'INACTIVE')

theme_check(w, 'royale', BLUE, GREEN)

print('\n--- geometry (archiver / royale) ---')
w.url_edit.setText('https://example.com/')
w.btn_open.click()
for _ in range(40):
    app.processEvents()
g = w.browser.geometry()
print('  browser', g.width(), 'x', g.height(), '| container inner',
      w.browser_container.geometry().width() - 8)
results.append(g.width() == w.browser_container.geometry().width() - 8)
w.close()

# ---------------------------------------------------- sequential build (green)
print('\n--- sequential downloader build (green) ---')
archiver.apply_theme('green')
w2 = archiver.ArchiverWindow()
w2.show()

theme_check(w2, 'green', GREEN, BLUE)
report('green: heading is dark on the pale body',
       '#000000' in w2.styleSheet(), 'QLabel colour')
report('green: window title bar stays dark green',
       '#4f9b4f' in w2.styleSheet() and '#2f6b34' in w2.styleSheet())

print('\n--- geometry (sequential / green) ---')
w2.url_edit.setText('https://example.com/')
w2.btn_open.click()
for _ in range(40):
    app.processEvents()
g2 = w2.browser.geometry()
print('  browser', g2.width(), 'x', g2.height(), '| container inner',
      w2.browser_container.geometry().width() - 8)
results.append(g2.width() == w2.browser_container.geometry().width() - 8)
w2.close()

print('\nALL PASS' if all(results) else '\nFAILURES PRESENT')
app.quit()
