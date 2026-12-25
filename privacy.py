"""Certificate error page and a new Tor identity (Ctrl+Shift+U)."""
from html import escape

from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QKeySequence, QShortcut

from theme import UI

RU = {
    "Connection is not secure": "Соединение не защищено",
    "Vantablack blocked {host}: its certificate could not be verified. Someone may be intercepting the connection, or the site is set up incorrectly.":
        "Vantablack заблокировал {host}: не удалось проверить сертификат. Кто-то может перехватывать соединение, или сайт настроен неправильно.",
    "Get a new Tor identity? Tor restarts and cookies are erased.": "Получить новую личность Tor? Tor перезапустится, cookies будут стёрты.",
    "NEW IDENTITY": "НОВАЯ ЛИЧНОСТЬ",
    "A new identity is available only with the Tor route.": "Новая личность доступна только при маршруте через Tor.",
}
PAGE = """<!doctype html><meta charset="utf-8"><meta name="color-scheme" content="dark">
<body style="background:#000;color:#f2f2f4;font:15px 'Segoe UI',sans-serif;max-width:560px;margin:18vh auto;padding:0 24px">
<div style="width:36px;height:4px;background:{accent};border-radius:2px"></div>
<h2>{title}</h2><p style="color:#8d8d95;line-height:1.6">{text}</p><p style="color:#5c5c63;font-size:12px">{detail}</p>"""


class Privacy:
    def __init__(self, win, T, route):
        self.win, self.T, self.route, self.seen = win, T, route, set()
        win.stack.currentChanged.connect(lambda _: self.hook())
        self.hook()
        QShortcut(QKeySequence("Ctrl+Shift+U"), win).activated.connect(self.ask_identity)

    def hook(self):
        for tab in self.win.tabs:
            try:
                page = tab.view.page()
            except RuntimeError:  # the window is being torn down
                return
            if page not in self.seen:
                self.seen.add(page)
                page.certificateError.connect(lambda error, p=page: self.certificate(p, error))

    def certificate(self, page, error):
        main, host, detail = error.isMainFrame(), error.url().host(), error.description()
        error.rejectCertificate()  # there is deliberately no "continue anyway"
        if main:
            text = self.T("Vantablack blocked {host}: its certificate could not be verified. Someone may be "
                          "intercepting the connection, or the site is set up incorrectly.").format(host=host)
            html = PAGE.format(title=escape(self.T("Connection is not secure")), text=escape(text),
                               detail=escape(detail), accent=UI["accent"])
            QTimer.singleShot(150, lambda: page.setHtml(html))

    def ask_identity(self):
        if self.route["mode"] != "tor_nl" or self.win.tor is None:
            self.win.show_prompt(self.T("A new identity is available only with the Tor route."), self.T("OK"), lambda: None)
            return
        self.win.show_prompt(self.T("Get a new Tor identity? Tor restarts and cookies are erased."),
                             self.T("NEW IDENTITY"), self.new_identity)

    def new_identity(self):
        tor = self.win.tor
        self.win.jar.clear()
        self.win.profile.clearAllVisitedLinks()
        tor.stop()  # traffic stays blocked until the new Tor is ready
        tor.stopping = tor.is_ready = False
        tor.start()
