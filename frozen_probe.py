"""Frozen-build probe: verifies the trimmed PyInstaller payload can create and use
the embedded WebEngine view (catches missing DLLs caused by --exclude-binary)."""
import sys
from PyQt6.QtWidgets import QApplication
import archiver

app = QApplication(sys.argv)
w = archiver.ArchiverWindow()
w.resize(1200, 800)
w.show()
w.url_edit.setText('https://example.com/')
w.btn_open.click()
for _ in range(40):
    app.processEvents()
g = w.browser.geometry()
print('PROBE_BROWSER_GEOMETRY', g.width(), 'x', g.height())
print('PROBE_STATUS', w.status_label.text()[:60])
print('PROBE_OK')
w.close()
app.quit()
