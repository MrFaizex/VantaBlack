"""Downloads panel (Ctrl+J) and pinned tabs (Alt+P)."""
from PyQt6.QtCore import Qt, QTimer, QUrl
from PyQt6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PyQt6.QtWebEngineCore import QWebEngineDownloadRequest as Download
from PyQt6.QtWidgets import QDialog, QHBoxLayout, QLabel, QListWidget, QPushButton, QVBoxLayout

RU = {
    "Downloads": "Загрузки", "Downloads (Ctrl+J)": "Загрузки (Ctrl+J)", "Pause / resume": "Пауза / дальше",
    "Cancel download": "Отменить", "Show in folder": "Показать в папке", "Clear finished": "Убрать завершённые",
    "Done": "Готово", "Paused": "Пауза", "Cancelled": "Отменено", "Failed": "Ошибка",
}
PINNED_WIDTH = 46


def size(n):
    for unit in ("B", "KB", "MB"):
        if n < 1024:
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


def describe(d, T):
    state = d.state()
    if state == Download.DownloadState.DownloadCompleted:
        status = T("Done")
    elif state == Download.DownloadState.DownloadCancelled:
        status = T("Cancelled")
    elif state == Download.DownloadState.DownloadInterrupted:
        status = T("Failed")
    else:
        total, got = d.totalBytes(), d.receivedBytes()
        status = f"{got * 100 // total}%  ·  {size(got)} / {size(total)}" if total > 0 else size(got)
        if d.isPaused():
            status = f"{T('Paused')}  ·  {status}"
    return f"{d.downloadFileName()}\n{status}"


class Extras:
    def __init__(self, win, T, tab_sizes):
        self.tab_sizes = tab_sizes
        self.win, self.T, self.items, self.dialog = win, T, [], None
        win.profile.downloadRequested.connect(self.track)  # runs after the window's own handler
        button = QPushButton("\u2193")
        button.setToolTip(T("Downloads (Ctrl+J)"))
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.clicked.connect(self.show)
        layout = win.omni.parentWidget().layout()
        layout.insertWidget(layout.indexOf(win.omni) + 1, button)
        QShortcut(QKeySequence("Ctrl+J"), win).activated.connect(self.show)
        QShortcut(QKeySequence("Alt+P"), win).activated.connect(self.toggle_pin)

    def track(self, download):
        if download.state() != Download.DownloadState.DownloadCancelled:
            self.items.insert(0, download)

    def build(self):
        dialog = QDialog(self.win)
        dialog.setWindowTitle(self.T("Downloads"))
        dialog.resize(560, 380)
        lay = QVBoxLayout(dialog)
        rows = QListWidget()
        lay.addWidget(rows)

        def refresh():
            current = rows.currentRow()
            rows.clear()
            rows.addItems([describe(d, self.T) for d in self.items])
            rows.setCurrentRow(current if current >= 0 else 0)

        def selected():
            i = rows.currentRow()
            return self.items[i] if 0 <= i < len(self.items) else None

        def pause():
            d = selected()
            if d and d.state() == Download.DownloadState.DownloadInProgress:
                d.resume() if d.isPaused() else d.pause()
                refresh()

        def cancel():
            d = selected()
            if d and not d.isFinished():
                d.cancel()
                refresh()

        def folder():
            d = selected()
            if d:
                QDesktopServices.openUrl(QUrl.fromLocalFile(d.downloadDirectory()))

        def clear():
            self.items = [d for d in self.items if not d.isFinished()]
            refresh()

        bar = QHBoxLayout()
        for text, slot in (("Pause / resume", pause), ("Cancel download", cancel),
                           ("Show in folder", folder), ("Clear finished", clear)):
            button = QPushButton(self.T(text))
            button.setAutoDefault(False)
            button.clicked.connect(slot)
            bar.addWidget(button)
        lay.addLayout(bar)
        timer = QTimer(dialog)
        timer.timeout.connect(refresh)
        timer.start(700)
        refresh()
        return dialog

    def show(self):
        if self.dialog is not None:
            self.dialog.close()
            self.dialog.deleteLater()
        self.dialog = self.build()
        self.dialog.show()

    def toggle_pin(self):
        tab = self.win.current
        if tab is None:
            return
        button, pin = tab.button, not getattr(tab.button, "pinned", False)
        if pin:
            letter = QLabel()
            letter.setAlignment(Qt.AlignmentFlag.AlignCenter)
            letter.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            button.layout().addWidget(letter, 1)
            button.letter = letter

            def update(*_):
                if getattr(button, "pinned", False):
                    host = tab.view.url().host().removeprefix("www.")
                    button.letter.setText((host[:1] or "\u2022").upper())

            button.update_letter = update
            tab.view.urlChanged.connect(update)
        else:
            tab.view.urlChanged.disconnect(button.update_letter)
            button.layout().removeWidget(button.letter)
            button.letter.deleteLater()
        button.pinned = pin
        if pin:
            button.update_letter()
        button.label.setVisible(not pin)
        button.close_btn.setVisible(not pin)
        button.layout().setContentsMargins(*((4, 0, 4, 0) if pin else (12, 0, 4, 0)))
        button.setMinimumWidth(PINNED_WIDTH if pin else 0)
        button.setMaximumWidth(PINNED_WIDTH if pin else self.tab_sizes["max"])
        # pinned tabs stay together on the left
        self.win.tabs.remove(tab)
        index = sum(getattr(t.button, "pinned", False) for t in self.win.tabs if t is not tab)
        self.win.tabs.insert(index, tab)
        self.win.strip.lay.removeWidget(button)
        self.win.strip.lay.insertWidget(index, button, 100)
        QTimer.singleShot(0, self.win.strip.snap)
        self.win.tabs_changed.emit()
