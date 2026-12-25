"""The main browser window."""
from __future__ import annotations

import features
import json
import re
import sys
import time
from PyQt6 import sip
from PyQt6.QtCore import pyqtSignal, QEasingCurve, QEvent, QProcess, QPropertyAnimation, QTimer, QUrl, Qt
from PyQt6.QtGui import QColor, QDesktopServices, QIcon, QKeySequence, QPixmap, QShortcut
from PyQt6.QtWebEngineCore import QWebEnginePage
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QApplication, QComboBox, QFileDialog, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QLineEdit, QListView, QMainWindow, QMessageBox, QProgressBar, QPushButton, QStackedWidget, QVBoxLayout, QWidget
from pathlib import Path
from boot import APP_NAME, BASE_DIR, ROUTE
from config import ANIM, ENGINES, TAB, dur, engine_map, parse_hosts
from i18n import I18N, T, TF, ui_language
from language import language_profile, localize_search_url
from network import ExitChecker, route_signature
from scripts import FILL_JS, home_html
from settings_dialog import SettingsDialog
from storage import PasswordVault
from theme import BLACK, IconButton, style_app
from vault_panel import VaultPanel
from web import VantaPage, apply_profile_settings
from widgets import DragFilter, EdgeResizer, FadeVeil, StartupOverlay, Tab, TabButton, TabStrip, WindowControls, apply_native_frame


# --------------------------------------------------------------------------- #
# Main window
# --------------------------------------------------------------------------- #
class MainWindow(QMainWindow):
    tabs_changed = pyqtSignal()  # tabs added, removed, renamed, reordered or selected

    def __init__(self, profile, jar, vault, interceptor, config, identity, tor=None, net_secrets=None,
                 ext_host=None):
        super().__init__()
        self.ext_host = ext_host
        self.profile = profile
        self.jar = jar
        self.vault = vault
        self.interceptor = interceptor
        self.config = config
        self.identity = identity
        self.tor = tor
        self.net_secrets = net_secrets
        self._route_sig = route_signature(config)
        self._verify_tries = 0
        self.checker = ExitChecker(profile, self.proxy_credentials, self)
        self.checker.done.connect(self._exit_checked)
        self.settings_dialog = None
        self._startup_dark = bool(config.get("force_dark"))
        self._dark_sig = (self._startup_dark, frozenset(parse_hosts(config.get("native_dark_sites") or "")))
        self.tabs: list = []
        self.current: Tab | None = None
        self._prompt_action = None
        self._prompt_open = False
        self._last_cred = (None, 0.0)
        self._dwm_done = False
        self._shutdown = False

        self.setWindowTitle(APP_NAME)
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
        self.resize(1280, 820)
        self.setMinimumSize(640, 420)
        logo = BASE_DIR / "logo.png"
        if logo.exists():
            self.setWindowIcon(QIcon(str(logo)))

        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        root_lay = QVBoxLayout(root)
        root_lay.setContentsMargins(0, 0, 0, 0)
        root_lay.setSpacing(0)

        # -- chrome (hidden in fullscreen) ----------------------------------
        self.chrome = QWidget()
        self.chrome.setObjectName("Chrome")
        chrome_lay = QVBoxLayout(self.chrome)
        chrome_lay.setContentsMargins(0, 0, 0, 0)
        chrome_lay.setSpacing(0)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        mark = QLabel()
        mark.setObjectName("Mark")
        mark.setFixedSize(34, 34)
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if logo.exists():
            mark.setPixmap(
                QPixmap(str(BASE_DIR / "logo_mark.png")).scaled(
                    28, 28, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
                )
            )
        self.strip = TabStrip()
        self.strip.add_btn.clicked.connect(lambda: self.open_tab())
        self.controls = WindowControls(self)
        DragFilter(mark, self)
        DragFilter(self.strip, self, only_empty=True)
        row.addWidget(mark)
        row.addWidget(self.strip, 1)
        row.addWidget(self.controls)
        chrome_lay.addLayout(row)
        chrome_lay.addWidget(self._hline())

        toolbar = QWidget()
        toolbar.setObjectName("Toolbar")
        tb = QHBoxLayout(toolbar)
        tb.setContentsMargins(8, 6, 8, 6)
        tb.setSpacing(6)
        self.back_btn = IconButton("back", "Back (Alt+Left)")
        self.fwd_btn = IconButton("forward", "Forward (Alt+Right)")
        self.reload_btn = IconButton("reload", "Reload (F5)")
        self.back_btn.clicked.connect(lambda: self.current and self.current.view.back())
        self.fwd_btn.clicked.connect(lambda: self.current and self.current.view.forward())
        self.reload_btn.clicked.connect(lambda: self.current and self.current.view.reload())
        self.omni = QLineEdit()
        self.omni.returnPressed.connect(lambda: self.navigate(self.omni.text()))
        self.engine = QComboBox()
        self.engine.setView(QListView())
        self.engine.setToolTip("Default search engine")
        self.rebuild_engines()
        self.engine.currentTextChanged.connect(self._engine_changed)
        self.route_btn = QPushButton("DIRECT")
        self.route_btn.setObjectName("Route")
        self.route_btn.setProperty("state", "off")
        self.route_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.route_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.route_btn.setToolTip("Network route (click to configure)")
        self.route_btn.clicked.connect(lambda: self.open_settings("NETWORK"))
        self.shield_btn = IconButton("shield", "Blocked requests this session")
        self.shield_btn.clicked.connect(self._show_blocked)
        self.count = QLabel("0")
        self.count.setObjectName("Count")
        self.vault_btn = IconButton("key", "Password vault (Ctrl+Shift+P)")
        self.vault_btn.clicked.connect(self.toggle_panel)
        self.settings_btn = IconButton("gear", "Settings (Ctrl+,)")
        self.settings_btn.clicked.connect(self.open_settings)
        for w in (self.back_btn, self.fwd_btn, self.reload_btn):
            tb.addWidget(w)
        tb.addWidget(self.omni, 1)
        tb.addWidget(self.engine)
        tb.addWidget(self.route_btn)
        tb.addWidget(self.shield_btn)
        tb.addWidget(self.count)
        tb.addWidget(self.vault_btn)
        tb.addWidget(self.settings_btn)
        chrome_lay.addWidget(toolbar)
        chrome_lay.addWidget(self._hline())

        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        chrome_lay.addWidget(self.progress)
        root_lay.addWidget(self.chrome)

        # -- prompt bar -----------------------------------------------------
        self.prompt = QFrame()
        self.prompt.setObjectName("Prompt")
        self.prompt.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.prompt.setMaximumHeight(0)
        pl = QHBoxLayout(self.prompt)
        pl.setContentsMargins(14, 4, 10, 4)
        pl.setSpacing(8)
        self.prompt_label = QLabel("")
        self.prompt_primary = QPushButton("OK")
        self.prompt_dismiss = QPushButton("DISMISS")
        self.prompt_primary.clicked.connect(self._prompt_accept)
        self.prompt_dismiss.clicked.connect(self.hide_prompt)
        pl.addWidget(self.prompt_label, 1)
        pl.addWidget(self.prompt_primary)
        pl.addWidget(self.prompt_dismiss)
        root_lay.addWidget(self.prompt)

        # -- body -----------------------------------------------------------
        body = QWidget()
        body.setObjectName("Body")
        body_lay = QHBoxLayout(body)
        body_lay.setContentsMargins(0, 0, 0, 0)
        body_lay.setSpacing(0)
        self.stack = QStackedWidget()
        self.veil = FadeVeil(self.stack)
        self.panel = VaultPanel(vault, lambda: self.current.view.url().host() if self.current else "")
        self.panel.closeRequested.connect(self.toggle_panel)
        self.panel.autofillRequested.connect(self.autofill)
        self.panel.wipeRequested.connect(self.wipe_cookies)
        body_lay.addWidget(self.stack, 1)
        body_lay.addWidget(self.panel)
        root_lay.addWidget(body, 1)
        self._panel_open = False

        profile.downloadRequested.connect(self._download)

        # -- shortcuts ------------------------------------------------------
        for seq, fn in (
            ("Ctrl+T", lambda: self.open_tab()),
            ("Ctrl+W", lambda: self.current and self.close_tab(self.current)),
            ("Ctrl+L", self.focus_omni),
            ("F6", self.focus_omni),
            ("F5", lambda: self.current and self.current.view.reload()),
            ("Ctrl+R", lambda: self.current and self.current.view.reload()),
            ("Alt+Left", lambda: self.current and self.current.view.back()),
            ("Alt+Right", lambda: self.current and self.current.view.forward()),
            ("Ctrl+Shift+P", self.toggle_panel),
            ("Ctrl+,", self.open_settings),
            ("Ctrl+Tab", lambda: self.cycle(1)),
            ("Ctrl+Shift+Tab", lambda: self.cycle(-1)),
            ("Ctrl+=", lambda: self.zoom(0.1)),
            ("Ctrl++", lambda: self.zoom(0.1)),
            ("Ctrl+-", lambda: self.zoom(-0.1)),
            ("Ctrl+0", lambda: self.zoom(None)),
            ("Escape", self._escape),
        ):
            QShortcut(QKeySequence(seq), self, activated=fn)

        self.counter_timer = QTimer(self)
        self.counter_timer.timeout.connect(lambda: self.count.setText(str(self.interceptor.blocked)))
        self.counter_timer.start(1000)

        self._engine_changed(self.engine.currentText())
        self.open_tab()

    # -- helpers ------------------------------------------------------------
    @staticmethod
    def _hline():
        line = QFrame()
        line.setObjectName("HLine")
        line.setFrameShape(QFrame.Shape.NoFrame)
        return line

    def _anim(self, target, prop: bytes, start, end, ms=220, curve=QEasingCurve.Type.OutCubic):
        anim = QPropertyAnimation(target, prop, self)
        anim.setDuration(dur(ms))
        anim.setStartValue(start)
        anim.setEndValue(end)
        anim.setEasingCurve(curve)
        anim.start()
        return anim

    def focus_omni(self):
        self.omni.setFocus()
        self.omni.selectAll()

    def _escape(self):
        if self._prompt_open:
            self.hide_prompt()
        elif self._panel_open:
            self.toggle_panel()
        elif self.isFullScreen():
            self._set_fullscreen(False)

    def zoom(self, delta):
        if not self.current:
            return
        view = self.current.view
        view.setZoomFactor(self._default_zoom() if delta is None else max(0.25, min(5.0, view.zoomFactor() + delta)))

    def cycle(self, step):
        if not self.tabs or not self.current:
            return
        i = (self.tabs.index(self.current) + step) % len(self.tabs)
        self.select_tab(self.tabs[i])

    @staticmethod
    def _is_home(view: QWebEngineView) -> bool:
        return view.url().scheme() in ("about", "data", "")

    # -- search / navigation -----------------------------------------------
    def _engine_changed(self, name):
        self.config.set("engine", name)
        self.omni.setPlaceholderText(TF("Search with {engine} or enter address", engine=name))

    def resolve(self, text: str):
        t = text.strip()
        if not t:
            return None
        if " " not in t:
            if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", t) or t.startswith(("about:", "data:", "file:", "view-source:")):
                return QUrl(t)
            if re.match(r"^(localhost|\d{1,3}(\.\d{1,3}){3})(:\d+)?(/.*)?$", t):
                return QUrl("http://" + t)
            if re.match(r"^[\w-]+(\.[\w-]+)+(:\d+)?(/.*)?$", t) and not t.endswith("."):
                return QUrl("https://" + t)
        query = bytes(QUrl.toPercentEncoding(t)).decode("ascii")
        name = self.engine.currentText()
        template = engine_map(self.config).get(name) or ENGINES["DuckDuckGo"]
        url = template.replace("{}", query)
        if self.config.get("lang_search") and ENGINES.get(name) == template:
            url = localize_search_url(url, name, language_profile(self.config.data, ROUTE["mode"]),
                                      bool(self.config.get("force_dark")))
        return QUrl(url)

    def navigate(self, text: str):
        url = self.resolve(text)
        if url is None or self.current is None:
            return
        self.current.view.setUrl(url)
        self.current.view.setFocus()

    # -- tabs ----------------------------------------------------------------
    def open_tab(self, url=None, background=False, blank=False, profile=None):
        view = QWebEngineView()
        page = VantaPage(profile or self.profile, self, view)
        page.setBackgroundColor(QColor(BLACK))
        view.setPage(page)
        view.setZoomFactor(self._default_zoom())
        btn = TabButton()
        tab = Tab(btn, view)
        self.tabs.append(tab)
        self.stack.addWidget(view)
        self.strip.add_tab(btn)

        btn.clicked.connect(lambda t=tab: self.select_tab(t))
        btn.closeRequested.connect(lambda t=tab: self.close_tab(t))
        page.titleChanged.connect(lambda title, t=tab: self._title_changed(t, title))
        page.urlChanged.connect(lambda u, t=tab: self._url_changed(t, u))
        page.loadStarted.connect(lambda t=tab: self._load_started(t))
        page.loadProgress.connect(lambda p, t=tab: self._load_progress(t, p))
        page.loadFinished.connect(lambda ok, t=tab: self._load_finished(t, ok))
        page.credentialCaptured.connect(self._cred_captured)
        page.fullScreenRequested.connect(self._fullscreen_requested)

        home = None if (url or blank) else self.home_target()
        if url:
            view.setUrl(QUrl(url))
        elif not blank:
            if home is not None:
                view.setUrl(home)
            else:
                view.setHtml(home_html(), QUrl("about:blank"))
        if not background or self.current is None:
            self.select_tab(tab)
            if not url and not blank and home is None:
                self.focus_omni()
        self.tabs_changed.emit()
        return view

    def select_tab(self, tab: Tab):
        if tab.closing:
            return
        switching = self.current is not None and self.current is not tab
        self.current = tab
        self.stack.setCurrentWidget(tab.view)
        if switching:
            self.veil.flash()
        for t in self.tabs:
            t.button.set_active(t is tab)
        self.strip.move_highlight(tab.button)
        self._sync_toolbar()
        self.tabs_changed.emit()

    def close_tab(self, tab: Tab):
        if tab.closing or tab not in self.tabs or getattr(tab.button, "pinned", False):
            return  # pinned tabs are unpinned first (Alt+P)
        tab.closing = True
        if len(self.tabs) == 1:
            self.open_tab()
        idx = self.tabs.index(tab)
        self.tabs.remove(tab)
        if self.current is tab:
            self.select_tab(self.tabs[min(idx, len(self.tabs) - 1)])
        tab.view.stop()

        def finish():
            self.stack.removeWidget(tab.view)
            tab.view.deleteLater()

        self.strip.remove_tab(tab.button, finish)
        self.tabs_changed.emit()

    def _title_changed(self, tab: Tab, title: str):
        tab.button.set_title(title if title and title != "about:blank" else T("New Tab"))
        if tab is self.current:
            self.setWindowTitle(f"{title} \u2014 {APP_NAME}" if title else APP_NAME)
        self.tabs_changed.emit()

    def _url_changed(self, tab: Tab, url: QUrl):
        if tab is self.current:
            self._sync_toolbar()

    def _sync_toolbar(self):
        if not self.current:
            return
        view = self.current.view
        if not self.omni.hasFocus():
            self.omni.setText("" if self._is_home(view) else view.url().toString())
            self.omni.setCursorPosition(0)
        history = view.page().history()
        self.back_btn.setEnabled(history.canGoBack())
        self.fwd_btn.setEnabled(history.canGoForward())

    def _load_started(self, tab: Tab):
        tab.loading = True
        if tab is self.current:
            self.progress.setValue(0)
            self._sync_toolbar()

    def _load_progress(self, tab: Tab, percent: int):
        if tab is self.current:
            self._progress_anim = self._anim(
                self.progress, b"value", self.progress.value(), max(percent * 10, 40), 180
            )

    def _load_finished(self, tab: Tab, ok: bool):
        tab.loading = False
        if tab is self.current:
            self._progress_anim = self._anim(self.progress, b"value", self.progress.value(), 1000, 160)
            QTimer.singleShot(420, self._reset_progress)
            self._sync_toolbar()
            self._offer_autofill(tab)

    def _reset_progress(self):
        if not (self.current and self.current.loading):
            self.progress.setValue(0)

    # -- prompt bar ---------------------------------------------------------
    def show_prompt(self, text: str, action_label: str, action):
        self._prompt_action = action
        self.prompt_label.setText(text)
        self.prompt_primary.setText(action_label)
        self._prompt_open = True
        self._prompt_anim = self._anim(self.prompt, b"maximumHeight", self.prompt.maximumHeight(), 46, 220)

    def hide_prompt(self):
        self._prompt_open = False
        self._prompt_anim = self._anim(self.prompt, b"maximumHeight", self.prompt.maximumHeight(), 0, 180)

    def _prompt_accept(self):
        action = self._prompt_action
        self.hide_prompt()
        if action:
            action()

    def _show_blocked(self):
        self.show_prompt(TF("{n} ad/tracker requests blocked this session.", n=self.interceptor.blocked), "OK", lambda: None)

    # -- password manager ----------------------------------------------------
    def toggle_panel(self):
        if not self._panel_open and not self.guard.unlock():
            return
        self._panel_open = not self._panel_open
        width = VaultPanel.WIDTH
        if self._panel_open:
            self.panel.show()
            self.panel.prefill_host()
            self._panel_anim = self._anim(self.panel, b"maximumWidth", self.panel.maximumWidth(), width, 260)
        else:
            self._panel_anim = self._anim(self.panel, b"maximumWidth", self.panel.maximumWidth(), 0, 220)

    def _cred_captured(self, host: str, user: str, pwd: str):
        if self.vault.store.locked:
            return  # nothing is offered or written while the vault is locked
        if not host or not pwd or not self.config.get("offer_save_passwords"):
            return
        key = (host, user, pwd)
        now = time.time()
        if key == self._last_cred[0] and now - self._last_cred[1] < 3:
            return
        self._last_cred = (key, now)
        existing = self.vault.find(host, user)
        if existing and existing["password"] == pwd:
            return
        verb = T("Update") if existing else T("Save")
        who = user or T("(no username)")

        def store():
            self.vault.upsert(host, user, pwd, existing["id"] if existing else None)
            self.panel.refresh()

        self.show_prompt(TF("{verb} password for {who} on {host}?", verb=verb, who=who, host=PasswordVault.norm(host)), verb.upper(), store)

    def _offer_autofill(self, tab: Tab):
        if self._prompt_open or self._is_home(tab.view) or not self.config.get("offer_autofill"):
            return
        host = tab.view.url().host()
        entries = self.vault.for_host(host)
        if not entries:
            return

        def check(has_login):
            if has_login and not self._prompt_open and tab is self.current:
                entry = entries[0]
                self.show_prompt(
                    TF("Autofill {who} on {host}?", who=entry["username"] or T("saved login"), host=PasswordVault.norm(host)),
                    "AUTOFILL",
                    lambda: self.autofill(entry),
                )

        tab.view.page().runJavaScript("!!document.querySelector('input[type=password]')", check)

    def autofill(self, entry: dict):
        if not self.current:
            return
        js = FILL_JS % (json.dumps(entry.get("username", "")), json.dumps(entry.get("password", "")))

        def done(ok):
            if not ok:
                self.show_prompt("No login form found on this page.", "OK", lambda: None)

        self.current.view.page().runJavaScript(js, done)

    def wipe_cookies(self):
        answer = QMessageBox.question(self, T("Wipe cookies"), T("Delete all stored cookies and sign out of every site?"))
        if answer == QMessageBox.StandardButton.Yes:
            self.jar.clear()
            self.panel.status.setText("COOKIES WIPED")

    # -- downloads / fullscreen --------------------------------------------
    def _download(self, download):
        folder = Path(self.config.get("download_dir") or (Path.home() / "Downloads"))
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError:
            folder = Path.home()
        if self.config.get("ask_download_location"):
            path, _ = QFileDialog.getSaveFileName(self, T("Save file"), str(folder / download.downloadFileName()))
            if not path:
                download.cancel()
                return
            target = Path(path)
        else:
            target = folder / download.downloadFileName()
            n = 1
            while target.exists():
                target = folder / f"{Path(download.downloadFileName()).stem} ({n}){Path(download.downloadFileName()).suffix}"
                n += 1
        download.setDownloadDirectory(str(target.parent))
        download.setDownloadFileName(target.name)
        download.accept()

        def finished():
            if download.isFinished():
                self.show_prompt(
                    TF("Downloaded {name}", name=target.name),
                    "OPEN FOLDER",
                    lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(target.parent))),
                )

        download.isFinishedChanged.connect(finished)

    def _fullscreen_requested(self, request):
        request.accept()
        self._set_fullscreen(request.toggleOn())

    def _set_fullscreen(self, on: bool):
        self.chrome.setVisible(not on)
        if on and self._panel_open:
            self.toggle_panel()
        if getattr(self, "design", None) is not None:
            self.design.set_fullscreen(on)
        self.showFullScreen() if on else self.showNormal()
        if not on and self.current:
            self.current.view.page().triggerAction(QWebEnginePage.WebAction.ExitFullScreen)

    # -- settings -------------------------------------------------------------
    def _default_zoom(self) -> float:
        return max(0.25, min(5.0, int(self.config.get("default_zoom") or 100) / 100))

    def rebuild_engines(self):
        engines = list(engine_map(self.config).keys())
        wanted = self.config.get("engine")
        if wanted not in engines:
            wanted = "DuckDuckGo"
            self.config.set("engine", wanted)
        self.engine.blockSignals(True)
        self.engine.clear()
        self.engine.addItems(engines)
        self.engine.setCurrentText(wanted)
        self.engine.blockSignals(False)
        self.omni.setPlaceholderText(TF("Search with {engine} or enter address", engine=wanted))

    def home_target(self):
        if self.config.get("home_mode") == "custom":
            url = (self.config.get("home_url") or "").strip()
            if url:
                return self.resolve(url)
        return None

    def offer_extensions(self):
        host = self.ext_host
        if host is None or self.config.get("ext_prompted") or not host.missing():
            return
        self.config.set("ext_prompted", True)
        self.show_prompt("Add YouTube Enhancer, SponsorBlock, Consent-O-Matic and Decentraleyes?", "SET UP",
                         lambda: self.open_settings("EXTENSIONS"))

    def open_settings(self, section=None):
        if self.settings_dialog is None:
            dialog = SettingsDialog(self.config, self, self.net_secrets, self.ext_host)
            dialog.applied.connect(self.apply_settings)
            dialog.checkRequested.connect(self.verify_exit)
            dialog.updateRequested.connect(lambda: self.updates.check())
            self.updates.message.connect(dialog.update_status.setText)
            self.settings_dialog = dialog
        self.settings_dialog.load()
        if section:
            self.settings_dialog.show_section(section)
        self.settings_dialog.show()
        self.settings_dialog.raise_()
        self.settings_dialog.activateWindow()

    def apply_settings(self):
        c = self.config
        ANIM["on"] = bool(c.get("animations"))
        ANIM["scale"] = max(10, int(c.get("anim_speed") or 100))
        TAB["max"] = max(100, int(c.get("tab_max_width") or 220))
        style_app(QApplication.instance(), c)
        for tab in self.tabs:
            if not tab.closing:
                anim = getattr(tab.button, "_open_anim", None)
                if anim is not None:
                    anim.stop()
                tab.button.setMaximumWidth(TAB["max"])
                tab.view.setZoomFactor(self._default_zoom())
        self.interceptor.configure(c)
        self.identity.apply_config(c)
        dark = bool(c.get("force_dark"))
        native_sites = parse_hosts(c.get("native_dark_sites") or "")
        self.shields.apply_fingerprint()
        self.design.apply()
        self.identity.set_dark(dark, native_sites)
        self.identity.set_route_scripts(c)
        apply_profile_settings(self.profile, c)
        self.jar.configure(c)
        try:
            QApplication.instance().styleHints().setColorScheme(
                Qt.ColorScheme.Dark if dark else Qt.ColorScheme.Unknown
            )
        except Exception:
            pass
        self.rebuild_engines()
        self.strip.snap()
        dark_sig = (dark, frozenset(native_sites))
        dark_changed = dark_sig != getattr(self, "_dark_sig", dark_sig)
        self._dark_sig = dark_sig
        for tab in self.tabs:
            if not tab.closing:
                try:
                    tab.view.page().apply_dark_policy()
                except Exception:
                    pass
        if dark_changed and self.current is not None:
            self.current.view.reload()  # dark mode applies instantly; this repaints the open page
        if route_signature(c) != self._route_sig:
            self.show_prompt("Restart Vantablack to switch to the new network route.", "RESTART NOW", self.restart_app)
        elif ui_language(c.data) != I18N["lang"]:
            self.show_prompt("Restart Vantablack to change the interface language.", "RESTART NOW", self.restart_app)

    # -- network route --------------------------------------------------------
    def proxy_credentials(self):
        user = (self.config.get("proxy_user") or "").strip()
        password = self.net_secrets.get() if self.net_secrets else ""
        return user, password

    def set_route_status(self, text: str, state: str, tip: str = ""):
        btn = self.route_btn
        btn.setText(text)
        btn.setProperty("state", state)
        btn.setToolTip(tip or "Network route (click to configure)")
        btn.style().unpolish(btn)
        btn.style().polish(btn)

    def start_route(self):
        mode = ROUTE["mode"]
        if mode == "off":
            self.set_route_status("DIRECT", "off", "Direct connection - your own IP")
            return
        if ROUTE["error"]:
            self.set_route_status("NL \u2715", "error", ROUTE["error"])
            self.show_prompt(TF("{error}. Traffic stays blocked until it is fixed.", error=T(ROUTE["error"])),
                             "SETTINGS", lambda: self.open_settings("NETWORK"))
            return
        self._verify_tries = 0
        if mode == "tor_nl" and self.tor is not None:
            self.set_route_status("NL \u00b7 TOR \u2026", "busy", "Starting Tor...")
            self.tor.progress.connect(self._tor_progress)
            self.tor.ready.connect(self._tor_ready)
            self.tor.failed.connect(self._tor_failed)
            self.show_prompt("Connecting to Tor (Dutch exit). Pages load once the route is ready.",
                             "OK", lambda: None)
            self.tor.start()
        else:
            self.set_route_status("NL \u00b7 PROXY", "busy", "Checking the proxy...")
            if self.config.get("route_verify_ip"):
                self.verify_exit()
            else:
                self.set_route_status("NL \u00b7 PROXY", "on", "Routed through your proxy (not verified)")

    def _tor_progress(self, pct: int, note: str):
        self.set_route_status(f"NL \u00b7 TOR {pct}%", "busy", TF("Tor: {note}", note=note))

    def _tor_ready(self):
        if self.config.get("route_verify_ip"):
            self.set_route_status("NL \u00b7 TOR \u2026", "busy", "Verifying the exit IP...")
            self.verify_exit()
        else:
            self.set_route_status("NL \u00b7 TOR", "on", "Routed through Tor with Dutch exit nodes (not verified)")
            self.show_prompt("Tor is connected through the Netherlands.", "OK", lambda: None)

    def _tor_failed(self, message: str):
        self.set_route_status("NL \u2715", "error", message)
        self.show_prompt(TF("{message} Traffic stays blocked.", message=message), "SETTINGS", lambda: self.open_settings("NETWORK"))

    def verify_exit(self):
        self.checker.start()

    def _exit_checked(self, ip: str, country: str, error: str):
        label = "TOR" if ROUTE["mode"] == "tor_nl" else "PROXY"
        if ROUTE["mode"] == "off":
            if error:
                self.show_prompt(TF("Could not check the IP: {error}.", error=error), "OK", lambda: None)
            else:
                self.show_prompt(TF("Direct connection. Your IP: {ip} ({country}).", ip=ip, country=country or "??"), "OK", lambda: None)
            return
        if error:
            if ROUTE["mode"] == "tor_nl" and self._verify_tries < 2:
                self._verify_tries += 1
                QTimer.singleShot(4000, self.verify_exit)
                return
            self.set_route_status("NL \u2715", "error", TF("Verification failed: {error}", error=error))
            self.show_prompt(TF("Could not verify the exit IP ({error}). If the route is down, pages will not load.", error=error),
                             "SETTINGS", lambda: self.open_settings("NETWORK"))
        elif country == "NL":
            self.set_route_status(f"NL \u00b7 {label}", "on", TF("Exit IP {ip} (Netherlands)", ip=ip))
            self.show_prompt(TF("Dutch IP active: {ip} (NL).", ip=ip), "OK", lambda: None)
        else:
            self.set_route_status(f"{country or '??'} \u2715", "error", TF("Exit IP {ip} is not Dutch", ip=ip))
            self.show_prompt(TF("The exit IP {ip} is in {country}, not the Netherlands.", ip=ip, country=country or T("an unknown country")),
                             "SETTINGS", lambda: self.open_settings("NETWORK"))

    def restart_app(self):
        args = sys.argv[1:] if getattr(sys, "frozen", False) else list(sys.argv)
        self.close()
        QProcess.startDetached(sys.executable, args)
        QApplication.quit()

    # -- window plumbing -----------------------------------------------------
    def showEvent(self, event):
        super().showEvent(event)
        if not self._dwm_done:
            self._dwm_done = True
            self._resizer = EdgeResizer(self)
            apply_native_frame(self)

    def play_intro(self):
        """Start-up animation: overlay, then the interface fades in piece by piece."""
        if not (ANIM["on"] and self.config.get("startup_anim")):
            return
        widgets = [
            self.controls, self.back_btn, self.fwd_btn, self.reload_btn, self.omni, self.engine,
            self.route_btn, self.shield_btn, self.count, self.vault_btn, self.settings_btn,
        ]
        effects = []
        for w in widgets:
            effect = QGraphicsOpacityEffect(w)
            effect.setOpacity(0.0)
            w.setGraphicsEffect(effect)
            effects.append((w, effect))
        overlay = StartupOverlay(self.centralWidget())
        self._intro_anims = []

        def reveal():
            for i, (w, effect) in enumerate(effects):
                anim = QPropertyAnimation(effect, b"opacity", w)
                anim.setDuration(dur(420))
                anim.setStartValue(0.0)
                anim.setEndValue(1.0)
                anim.setEasingCurve(QEasingCurve.Type.OutCubic)
                anim.finished.connect(lambda w=w: w.setGraphicsEffect(None))
                self._intro_anims.append(anim)
                QTimer.singleShot(dur(35 * i), anim.start)

        overlay.fading.connect(reveal)
        overlay.run()
        self._overlay = overlay

    def eventFilter(self, obj, event):
        tools = getattr(self, "tools", None)
        if tools is not None and features.handle_find_key(tools, obj, event):
            return True
        return super().eventFilter(obj, event)

    _filled = False  # maximised by us: a frameless window sized exactly to the work area

    def isMaximized(self):
        return self._filled or super().isMaximized()

    def toggle_maximize(self):
        if self.isFullScreen():
            return
        if self.isMaximized():
            if super().isMaximized():
                self.showNormal()
            if self._filled:
                self._filled = False
                self.setGeometry(self._normal)
        else:
            self._normal = self.geometry()
            self._filled = True
            self.setGeometry(self.screen().availableGeometry())
        self._sync_frame()

    def _sync_frame(self):
        maximized = self.isMaximized()
        root = self.centralWidget()
        if root is not None:
            root.setProperty("max", maximized)
            root.style().unpolish(root)
            root.style().polish(root)
            margin = 0 if maximized else 1
            root.setContentsMargins(0, 0, 0, 0)
            if root.layout() is not None:
                root.layout().setContentsMargins(margin, margin, margin, margin)
        if hasattr(self, "controls"):
            self.controls.sync()
        apply_native_frame(self, maximized)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange:
            self._sync_frame()

    def closeEvent(self, event):
        if not self._shutdown:
            self._shutdown = True
            self.counter_timer.stop()
            if self.tor is not None:
                self.tor.stop()
            self.jar.shutdown()
            if getattr(self, "design", None) is not None:
                self.design.close_split(now=True)
            for tab in list(self.tabs):
                tab.view.stop()
                self.stack.removeWidget(tab.view)
                sip.delete(tab.view)
            self.tabs.clear()
        event.accept()
