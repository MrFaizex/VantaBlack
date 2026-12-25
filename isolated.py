"""Isolated tabs (Ctrl+Shift+N): each has its own in-memory profile, so logins are not shared."""
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWebEngineCore import QWebEngineProfile
from PyQt6.QtWidgets import QLabel

RU = {"Isolated tab: separate cookies, nothing written to disk": "Изолированная вкладка: свои cookies, на диск ничего не пишется",
      "Restart to activate": "Перезапустите, чтобы включить"}


class Isolation:
    def __init__(self, win, T):
        self.win, self.T = win, T
        QShortcut(QKeySequence("Ctrl+Shift+N"), win).activated.connect(self.open)

    def make_profile(self):
        main = self.win.profile
        profile = QWebEngineProfile(self.win)  # no name: off the record
        profile.setUrlRequestInterceptor(self.win.interceptor)
        profile.setHttpUserAgent(main.httpUserAgent())
        profile.setHttpAcceptLanguage(main.httpAcceptLanguage())
        profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.NoCache)
        for attribute in main.settings().WebAttribute:
            profile.settings().setAttribute(attribute, main.settings().testAttribute(attribute))
        for script in main.scripts().toList():  # dark mode, language, fingerprint protection ...
            profile.scripts().insert(script)
        profile.downloadRequested.connect(self.win._download)
        profile.downloadRequested.connect(self.win.extras.track)
        return profile

    def open(self):
        profile = self.make_profile()
        view = self.win.open_tab(blank=True, profile=profile)
        view.page().destroyed.connect(lambda *_: profile.deleteLater())
        button = next(t.button for t in self.win.tabs if t.view is view)
        mark = QLabel("\u25cf")
        mark.setObjectName("IsoMark")
        mark.setToolTip(self.T("Isolated tab: separate cookies, nothing written to disk"))
        mark.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        button.layout().insertWidget(0, mark)
        button.isolated = True
        self.win.tabs_changed.emit()
        self.win.focus_omni()
        return view
