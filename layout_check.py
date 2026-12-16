"""Objective layout probe: exercises the real button path and prints widget geometry."""
import sys
from PyQt6.QtWidgets import QApplication
import archiver

app = QApplication(sys.argv)
w = archiver.ArchiverWindow()
w.resize(1200, 800)
w.show()

w.url_edit.setText('https://example.com/')
w.btn_open.click()          # real code path -> on_open -> _create_browser

for _ in range(40):
    app.processEvents()

win = w.geometry()
cont = w.browser_container.geometry()
br = w.browser.geometry()
print('WINDOW        ', win.width(), 'x', win.height())
print('CONTAINER     ', cont.x(), cont.y(), cont.width(), 'x', cont.height())
print('BROWSER       ', br.x(), br.y(), br.width(), 'x', br.height())
inner_w = cont.width() - 8
print('BROWSER_W == CONTAINER_INNER_W:', br.width() == inner_w,
      '(browser', br.width(), 'vs inner', inner_w, ')')
print('RIGHT_GAP_PX  :', cont.width() - (br.x() + br.width()))
print('LEFT_GAP_PX   :', br.x())
print('STATUS        :', w.status_label.text()[:90])
w.close()
app.quit()
