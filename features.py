"""Page tools added on top of the main window: find, developer tools, PDF, mute, permissions, panic."""
from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWebEngineCore import QWebEnginePage
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QApplication, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton

RU = {
    "Find on page": "Найти на странице", "Previous": "Назад", "Next": "Далее", "Close": "Закрыть",
    "Save page as PDF": "Сохранить страницу в PDF", "PDF saved": "PDF сохранён",
    "Could not save the PDF": "Не удалось сохранить PDF", "Tab muted": "Звук вкладки выключен",
    "Tab sound on": "Звук вкладки включён", "ALLOW": "РАЗРЕШИТЬ", "OK": "ОК",
    "{site} asks for permission: {what}": "{site} запрашивает доступ: {what}",
    "microphone": "микрофон", "camera": "камера", "camera and microphone": "камера и микрофон",
    "location": "местоположение", "notifications": "уведомления", "screen capture": "запись экрана",
    "a device feature": "функция устройства",
    "Erase cookies and clipboard, then close the browser?": "Стереть cookies и буфер обмена и закрыть браузер?",
    "ERASE AND CLOSE": "СТЕРЕТЬ И ЗАКРЫТЬ",
}
NAMES = {
    "MediaAudioCapture": "microphone", "MediaVideoCapture": "camera",
    "MediaAudioVideoCapture": "camera and microphone", "Geolocation": "location",
    "Notifications": "notifications", "DesktopVideoCapture": "screen capture",
    "DesktopAudioVideoCapture": "screen capture",
}


class Tools:
    def __init__(self, win, T):
        self.win, self.T, self.devtools, self.seen = win, T, {}, set()
        self.bar = QFrame()
        self.bar.setObjectName("Prompt")
        lay = QHBoxLayout(self.bar)
        lay.setContentsMargins(14, 4, 10, 4)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText(T("Find on page"))
        self.result = QLabel()
        lay.addWidget(self.edit, 1)
        lay.addWidget(self.result)
        for text, slot in (("Previous", lambda: self.find(back=True)), ("Next", self.find), ("Close", self.close_find)):
            button = QPushButton(T(text))
            button.clicked.connect(slot)
            lay.addWidget(button)
        self.edit.textChanged.connect(lambda _: self.find())
        self.edit.returnPressed.connect(self.find)
        self.edit.installEventFilter(win)
        self.bar.hide()
        win.centralWidget().layout().insertWidget(2, self.bar)
        for keys, slot in (("Ctrl+F", self.open_find), ("F12", self.toggle_devtools), ("Ctrl+P", self.save_pdf),
                           ("Ctrl+M", self.toggle_mute), ("Ctrl+Shift+Delete", self.panic)):
            QShortcut(QKeySequence(keys), win).activated.connect(slot)
        win.stack.currentChanged.connect(lambda _: self.tab_changed())
        self.tab_changed()

    def page(self):
        return self.win.current.view.page() if self.win.current else None

    # permissions are asked per page, so hook every page the first time it is shown
    def tab_changed(self):
        try:
            self.close_find()
        except RuntimeError:
            return
        for tab in self.win.tabs:
            try:
                page = tab.view.page()
            except RuntimeError:  # the window is being torn down
                return
            if page not in self.seen:
                self.seen.add(page)
                page.permissionRequested.connect(self.ask)

    def ask(self, permission):
        what = self.T(NAMES.get(permission.permissionType().name, "a device feature"))
        text = self.T("{site} asks for permission: {what}").format(site=permission.origin().host(), what=what)
        self.win.show_prompt(text, self.T("ALLOW"), permission.grant)

    def open_find(self):
        self.bar.show()
        self.edit.setFocus()
        self.edit.selectAll()
        self.find()

    def close_find(self):
        if self.bar.isVisible():
            self.bar.hide()
            for tab in self.win.tabs:
                tab.view.page().findText("")

    def find(self, *_, back=False):
        page = self.page()
        if page is None or not self.bar.isVisible():
            return
        flags = QWebEnginePage.FindFlag.FindBackward if back else QWebEnginePage.FindFlag(0)
        page.findText(self.edit.text(), flags, lambda r: self.result.setText(
            f"{r.activeMatch()}/{r.numberOfMatches()}" if self.edit.text() else ""))

    def toggle_devtools(self):
        page = self.page()
        if page is None:
            return
        view = self.devtools.get(page)
        if view is not None and view.isVisible():
            view.close()
            return
        if view is None:
            view = self.devtools[page] = QWebEngineView()
            view.setWindowTitle("DevTools")
            view.resize(900, 600)
            page.setDevToolsPage(view.page())
            page.destroyed.connect(lambda *_: view.close())
        view.show()

    def save_pdf(self):
        page = self.page()
        if page is None:
            return
        path, _ = QFileDialog.getSaveFileName(self.win, self.T("Save page as PDF"), "page.pdf", "PDF (*.pdf)")
        if not path:
            return

        def done(_data):
            ok = bool(_data) and self._write(path, bytes(_data))
            self.win.show_prompt(self.T("PDF saved" if ok else "Could not save the PDF"), self.T("OK"), lambda: None)

        page.printToPdf(done)

    @staticmethod
    def _write(path, data):
        try:
            with open(path, "wb") as handle:
                handle.write(data)
            return True
        except OSError:
            return False

    def toggle_mute(self):
        page = self.page()
        if page is not None:
            page.setAudioMuted(not page.isAudioMuted())
            self.win.show_prompt(self.T("Tab muted" if page.isAudioMuted() else "Tab sound on"), self.T("OK"), lambda: None)

    def panic(self):
        def wipe():
            self.win.jar.clear()
            QApplication.clipboard().clear()
            self.win.close()

        self.win.show_prompt(self.T("Erase cookies and clipboard, then close the browser?"), self.T("ERASE AND CLOSE"), wipe)


def handle_find_key(tools, obj, event) -> bool:
    """Esc / Shift+Enter inside the find box (Esc is also a window shortcut, so claim it first)."""
    if obj is not tools.edit or event.type() not in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress):
        return False
    escape = event.key() == Qt.Key.Key_Escape
    back = event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and event.modifiers() & Qt.KeyboardModifier.ShiftModifier
    if event.type() == QEvent.Type.ShortcutOverride:
        if escape:
            event.accept()
        return escape
    if escape:
        tools.close_find()
    elif back:
        tools.find(back=True)
    return bool(escape or back)
