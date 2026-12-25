"""The Settings window."""
from __future__ import annotations

import design
from PyQt6.QtCore import QEasingCurve, QPropertyAnimation, QUrl, Qt, pyqtSignal
from PyQt6.QtGui import QDesktopServices, QPixmap
from PyQt6.QtWidgets import QCheckBox, QComboBox, QDialog, QFileDialog, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QLineEdit, QListView, QListWidget, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QSlider, QStackedWidget, QVBoxLayout, QWidget
from pathlib import Path
from boot import APP_NAME, BASE_DIR, DATA_DIR, ROUTE
from config import ANIM, APP_VERSION, Config, ENGINES, dur, resolve_identity
from extensions import EXTENSIONS
from i18n import T, TF, translate_tree
from language import LANGUAGES, language_profile
from network import find_tor
from theme import IconButton
from widgets import DragFilter, EdgeResizer, apply_native_frame


# --------------------------------------------------------------------------- #
# Settings dialog
# --------------------------------------------------------------------------- #
class SettingsDialog(QDialog):
    applied = pyqtSignal()
    checkRequested = pyqtSignal()
    updateRequested = pyqtSignal()
    SECTIONS = ("GENERAL", "APPEARANCE", "SEARCH", "LANGUAGE", "PRIVACY", "EXTENSIONS", "NETWORK", "IDENTITY", "PASSWORDS", "DOWNLOADS", "ABOUT")

    def __init__(self, config: Config, parent=None, net_secrets=None, ext_host=None):
        super().__init__(parent)
        self.net_secrets = net_secrets
        self.ext_host = ext_host
        self.setObjectName("Settings")
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setWindowTitle(f"{APP_NAME} \u2014 {T('Settings')}")
        self._frame_done = False
        self.resize(880, 640)
        self.setMinimumSize(660, 460)
        self.config = config
        self.fields: dict = {}
        self._loading = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(1, 1, 1, 1)
        outer.setSpacing(0)
        bar_top = QWidget()
        bar_top.setObjectName("DialogBar")
        bar_top.setFixedHeight(36)
        bt = QHBoxLayout(bar_top)
        bt.setContentsMargins(14, 0, 0, 0)
        bt.setSpacing(0)
        dialog_title = QLabel(f"{APP_NAME}  \u00b7  {T('Settings')}")
        dialog_title.setObjectName("DialogTitle")
        dialog_close = IconButton("close", T("Close"), 12)
        dialog_close.setObjectName("WinClose")
        dialog_close.setFixedSize(46, 36)
        dialog_close.clicked.connect(self.close)
        bt.addWidget(dialog_title, 1)
        bt.addWidget(dialog_close)
        DragFilter(bar_top, self)
        DragFilter(dialog_title, self)
        outer.addWidget(bar_top)
        title_line = QFrame()
        title_line.setObjectName("HLine")
        outer.addWidget(title_line)
        self._resizer = EdgeResizer(self)
        top = QHBoxLayout()
        top.setSpacing(0)
        self.nav = QListWidget()
        self.nav.setObjectName("Nav")
        self.nav.setFixedWidth(190)
        self.nav.addItems([T(name) for name in self.SECTIONS])
        self.stack = QStackedWidget()
        self.nav.currentRowChanged.connect(self._switch_page)
        top.addWidget(self.nav)
        top.addWidget(self.stack, 1)
        outer.addLayout(top, 1)
        line = QFrame()
        line.setObjectName("HLine")
        outer.addWidget(line)

        bar = QHBoxLayout()
        bar.setContentsMargins(16, 10, 16, 10)
        bar.setSpacing(8)
        reset = QPushButton("RESET DEFAULTS")
        reset.clicked.connect(self._reset)
        cancel = QPushButton("CLOSE")
        cancel.clicked.connect(self.close)
        apply_btn = QPushButton("APPLY")
        apply_btn.clicked.connect(self.apply)
        save = QPushButton("SAVE")
        save.setObjectName("Primary")
        save.clicked.connect(self._save_close)
        bar.addWidget(reset)
        bar.addStretch(1)
        for b in (cancel, apply_btn, save):
            bar.addWidget(b)
        outer.addLayout(bar)

        self._build_general()
        self._build_appearance()
        self._build_search()
        self._build_language()
        self._build_privacy()
        self._build_extensions()
        self._build_network()
        self._build_identity()
        self._build_passwords()
        self._build_downloads()
        self._build_about()
        self.nav.setCurrentRow(0)
        self.load()
        translate_tree(self)

    def showEvent(self, event):
        super().showEvent(event)
        if not self._frame_done:
            self._frame_done = True
            apply_native_frame(self)

    def _switch_page(self, row: int):
        self.stack.setCurrentIndex(row)
        page = self.stack.currentWidget()
        if page is None or not ANIM["on"]:
            return
        effect = QGraphicsOpacityEffect(page)
        page.setGraphicsEffect(effect)
        anim = QPropertyAnimation(effect, b"opacity", page)
        anim.setDuration(dur(260))
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.finished.connect(lambda: page.setGraphicsEffect(None))
        anim.start()
        self._page_anim = anim

    # -- builders -------------------------------------------------------------
    def _page(self, title: str):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        body = QWidget()
        body.setObjectName("Page")
        lay = QVBoxLayout(body)
        lay.setContentsMargins(30, 26, 30, 26)
        lay.setSpacing(8)
        head = QLabel(T(title))
        head.setObjectName("PanelTitle")
        lay.addWidget(head)
        lay.addSpacing(10)
        scroll.setWidget(body)
        self.stack.addWidget(scroll)
        return lay

    @staticmethod
    def _label(lay, text, name="Field"):
        label = QLabel(T(text))
        label.setObjectName(name)
        label.setWordWrap(True)
        lay.addWidget(label)
        return label

    def _section(self, lay, text):
        lay.addSpacing(10)
        self._label(lay, text)

    def _hint(self, lay, text):
        self._label(lay, text, "Hint")

    def _register(self, key, widget, getter, setter):
        self.fields[key] = (getter, setter)
        return widget

    def _check(self, lay, key, text):
        w = QCheckBox(T(text))
        w.setCursor(Qt.CursorShape.PointingHandCursor)
        lay.addWidget(w)
        return self._register(key, w, w.isChecked, w.setChecked)

    def _combo(self, lay, key, label, options):
        self._label(lay, label)
        w = QComboBox()
        w.setView(QListView())
        for value, text in options:
            w.addItem(T(text), value)
        lay.addWidget(w)
        return self._register(
            key, w, w.currentData, lambda v: w.setCurrentIndex(max(0, w.findData(v)))
        )

    def _text(self, lay, key, label, placeholder=""):
        self._label(lay, label)
        w = QLineEdit()
        w.setPlaceholderText(T(placeholder))
        lay.addWidget(w)
        return self._register(key, w, w.text, w.setText)

    def _multiline(self, lay, key, label, placeholder=""):
        self._label(lay, label)
        w = QPlainTextEdit()
        w.setPlaceholderText(placeholder)
        w.setFixedHeight(96)
        lay.addWidget(w)
        return self._register(key, w, w.toPlainText, w.setPlainText)

    def _slider(self, lay, key, label, lo, hi, suffix):
        row = QHBoxLayout()
        name = QLabel(T(label))
        name.setObjectName("Field")
        value = QLabel("")
        value.setObjectName("Field")
        row.addWidget(name, 1)
        row.addWidget(value)
        lay.addLayout(row)
        w = QSlider(Qt.Orientation.Horizontal)
        w.setRange(lo, hi)
        w.valueChanged.connect(lambda v: value.setText(f"{v}{suffix}"))
        lay.addWidget(w)
        return self._register(key, w, w.value, lambda v: w.setValue(int(v)))

    def _build_general(self):
        lay = self._page("GENERAL")
        self._combo(lay, "home_mode", "START PAGE AND NEW TABS",
                    [("start_page", "Vantablack start page"), ("custom", "Custom address")])
        self._text(lay, "home_url", "CUSTOM ADDRESS", "https://example.com")
        self._section(lay, "PAGES")
        self._slider(lay, "default_zoom", "DEFAULT PAGE ZOOM", 50, 200, "%")
        self._hint(lay, "Nothing you visit is ever written to a history list.")
        lay.addStretch(1)

    def _build_appearance(self):
        lay = self._page("APPEARANCE")
        self._slider(lay, "radius", "CORNER ROUNDNESS", 0, 16, " px")
        self._slider(lay, "ui_font_size", "INTERFACE TEXT SIZE", 11, 18, " px")
        self._slider(lay, "tab_max_width", "MAXIMUM TAB WIDTH", 140, 320, " px")
        self._section(lay, "MOTION")
        self._combo(lay, "accent", "ACCENT COLOUR", design.ACCENTS)
        self._check(lay, "vertical_tabs", "Vertical tabs (Alt+V)")
        self._check(lay, "black_search", "Pure black on search pages")
        self._check(lay, "animations", "Enable interface animations")
        self._check(lay, "startup_anim", "Play the start-up animation")
        self._slider(lay, "anim_speed", "ANIMATION DURATION", 25, 300, "%")
        self._hint(lay, "Appearance changes apply instantly.")
        lay.addStretch(1)

    def _build_search(self):
        lay = self._page("SEARCH")
        options = [(name, name) for name in ENGINES] + [("__custom__", "Custom engine")]
        self._combo(lay, "engine", "DEFAULT SEARCH ENGINE", options)
        self._section(lay, "CUSTOM ENGINE")
        self._text(lay, "custom_engine_name", "NAME", "My engine")
        self._text(lay, "custom_engine_url", "ADDRESS TEMPLATE", "https://example.com/search?q={}")
        self._hint(lay, "Put {} where the search words go. Choose \u201cCustom engine\u201d above to use it.")
        lay.addStretch(1)

    def _build_language(self):
        lay = self._page("LANGUAGE")
        self._combo(lay, "ui_language", "INTERFACE LANGUAGE", [
            ("auto", "Same as the language sent to websites"), ("ru", "Русский"), ("en", "English"),
        ])
        options = [(key, item[0]) for key, item in LANGUAGES.items()] + [("custom", "Custom (Accept-Language below)")]
        self._combo(lay, "language", "LANGUAGE SENT TO WEBSITES", options)
        self._text(lay, "accept_language", "CUSTOM ACCEPT-LANGUAGE", "ru-RU,ru;q=0.9,en;q=0.8")
        self._section(lay, "WHERE IT IS PASSED")
        self._check(lay, "lang_spoof_js", "Report it to page scripts (navigator.language and languages)")
        self._check(lay, "lang_search", "Add it to Google, Yandex and DuckDuckGo searches")
        self._section(lay, "RESULT")
        self.lang_preview = self._label(lay, "", "Hint")
        self._hint(lay, "The language also sets the interface language (Russian or English) and the browser's own locale for "
                        "built-in pages and menus. The interface changes after a restart. The Accept-Language header is always sent. "
                        "While the Dutch route is on and \u201cSend Dutch language headers\u201d is ticked (Network), Dutch is sent to websites "
                        "instead, so the language never contradicts the exit country; the interface language is not affected.")
        lay.addStretch(1)

    def _build_extensions(self):
        lay = self._page("EXTENSIONS")
        self._hint(lay, "Downloaded once, on your request, from the Chrome Web Store and unpacked into this app's "
                        "data folder. The download uses the active network route. Updates: press INSTALL again.")
        self._ext_ui = {}
        for ext in EXTENSIONS:
            self._section(lay, ext["name"].upper())
            self._hint(lay, T(ext["about"]))
            status = self._label(lay, "", "Status")
            row = QHBoxLayout()
            install = QPushButton("INSTALL")
            remove = QPushButton("REMOVE")
            if self.ext_host is not None:
                install.clicked.connect(lambda _=False, i=ext["id"]: self.ext_host.install(i))
                remove.clicked.connect(lambda _=False, i=ext["id"]: self.ext_host.remove(i))
            else:
                install.setEnabled(False)
                remove.setEnabled(False)
            row.addWidget(install)
            row.addWidget(remove)
            row.addStretch(1)
            lay.addLayout(row)
            self._ext_ui[ext["id"]] = (status, install, remove)
        self._hint(lay, "Only Manifest V3 extensions can run in this browser engine, and it implements part of the "
                        "extension API, so a given extension may load yet not support every feature. "
                        "The status line shows what happened. Extension settings are kept between sessions; "
                        "all other site data is wiped when the browser closes.")
        lay.addStretch(1)
        if self.ext_host is not None:
            self.ext_host.changed.connect(self._refresh_extensions)
        self._refresh_extensions()

    def _refresh_extensions(self):
        if self.ext_host is None:
            return
        for ext_id, (status, install, remove) in self._ext_ui.items():
            status.setText(self.ext_host.describe(ext_id))
            busy = ext_id in self.ext_host._replies
            installed = self.ext_host.installed(ext_id)
            install.setText("UPDATE" if installed else "INSTALL")
            install.setEnabled(not busy)
            remove.setEnabled(installed and not busy)

    def _build_privacy(self):
        lay = self._page("PRIVACY")
        self._section(lay, "AD AND TRACKER BLOCKING")
        self._check(lay, "adblock", "Block ads and trackers at the network level")
        self._multiline(lay, "custom_block", "EXTRA BLOCKED DOMAINS (ONE PER LINE)", "ads.example.com")
        self._multiline(lay, "block_allowlist", "SITES WHERE BLOCKING IS OFF (ONE PER LINE)", "example.com")
        self._check(lay, "send_gpc", "Send the Global Privacy Control signal")
        self._section(lay, "COOKIES")
        self._check(lay, "persist_cookies", "Keep cookies between sessions (stored encrypted)")
        self._check(lay, "clear_cookies_on_exit", "Delete all cookies when the browser closes")
        self._check(lay, "block_third_party_cookies", "Block third-party cookies")
        self._section(lay, "PAGES")
        self.parent().shields.build(self, lay)
        self._check(lay, "force_dark", "Dark mode on every site")
        self._multiline(lay, "native_dark_sites", "SITES THAT KEEP THEIR OWN DARK THEME (ONE PER LINE)", "bing.com")
        self._hint(lay, "Google and Yandex (all domains) always keep their own dark theme: darkening them a "
                        "second time is what garbles search pages. Other sites are darkened automatically. "
                        "Dark mode applies instantly.")
        self._check(lay, "javascript", "Enable JavaScript")
        self._check(lay, "webrtc_public_only", "Protect against WebRTC IP leaks")
        self._check(lay, "local_storage", "Allow site storage (needed by most web apps)")
        self._check(lay, "plugins", "Enable plugins")
        self._check(lay, "pdf_viewer", "Built-in PDF viewer")
        lay.addStretch(1)

    def _build_network(self):
        lay = self._page("NETWORK")
        self._combo(lay, "route_mode", "WHERE YOUR TRAFFIC EXITS",
                    [("off", "Direct connection (your own IP)"),
                     ("tor_nl", "Dutch IP via Tor (exit nodes in the Netherlands)"),
                     ("proxy", "A Dutch proxy / VPN proxy that you provide")])
        self._hint(lay, "A browser cannot change its IP address by itself: traffic has to leave through a "
                        "server in the Netherlands. If the route is down, pages fail to load \u2014 "
                        "they never fall back to your real IP. Changes need a restart.")
        self._section(lay, "TOR (DUTCH EXIT NODES)")
        self._label(lay, "TOR EXECUTABLE (OPTIONAL \u2014 AUTO-DETECTED)")
        row = QHBoxLayout()
        edit = QLineEdit()
        edit.setPlaceholderText("Leave empty to auto-detect")
        browse = QPushButton("BROWSE")

        def pick():
            path, _ = QFileDialog.getOpenFileName(self, T("Select tor executable"), edit.text() or str(Path.home()))
            if path:
                edit.setText(path)

        browse.clicked.connect(pick)
        row.addWidget(edit, 1)
        row.addWidget(browse)
        lay.addLayout(row)
        self._register("tor_path", edit, edit.text, edit.setText)
        self.tor_status = self._label(lay, "", "Hint")
        self._section(lay, "YOUR OWN PROXY")
        self._combo(lay, "proxy_type", "PROXY TYPE", [("socks5", "SOCKS5"), ("http", "HTTP")])
        self._text(lay, "proxy_host", "HOST", "nl.example.com")
        self._text(lay, "proxy_port", "PORT", "1080")
        self._text(lay, "proxy_user", "USERNAME (HTTP PROXY ONLY)")
        pw = self._text(lay, "proxy_password", "PASSWORD (HTTP PROXY ONLY, STORED ENCRYPTED)")
        pw.setEchoMode(QLineEdit.EchoMode.Password)
        self._hint(lay, "Chromium cannot log in to SOCKS5 proxies. Use the provider\u2019s HTTP proxy, "
                        "or start the VPN app on this PC and keep this set to Direct.")
        self._section(lay, "LOOK DUTCH WHILE ROUTED")
        self._check(lay, "route_match_language", "Send Dutch language headers (nl-NL)")
        self._check(lay, "route_block_webrtc", "Disable WebRTC (stops real-IP leaks)")
        self._check(lay, "route_spoof_timezone", "Report the Amsterdam time zone (experimental, may shift dates)")
        self._check(lay, "route_verify_ip", "Verify the exit country after connecting")
        lay.addSpacing(8)
        check = QPushButton("CHECK MY IP NOW")
        check.clicked.connect(self.checkRequested.emit)
        lay.addWidget(check)
        self._hint(lay, "The check asks ipinfo.io which IP it sees, through the current route.")
        lay.addStretch(1)

    def _update_tor_status(self):
        tor = find_tor((self.fields["tor_path"][0]() or "").strip())
        self.tor_status.setText(TF("Found: {path}", path=tor) if tor else "Tor was not found. See the README for the 2-minute setup.")

    def _build_identity(self):
        lay = self._page("IDENTITY")
        self._combo(lay, "ua_mode", "BROWSER IDENTITY",
                    [("auto", "Latest Chrome on Windows (automatic)"),
                     ("fixed", "Chrome on Windows, fixed version"),
                     ("custom", "Custom User-Agent string")])
        self._text(lay, "ua_fixed_version", "FIXED CHROME VERSION", "e.g. 131 or 131.0.0.0")
        self._text(lay, "ua_custom", "CUSTOM USER-AGENT", "Mozilla/5.0 ...")
        self._check(lay, "spoof_hints", "Also spoof client hints and navigator.platform")
        self._check(lay, "auto_update_ua", "Look up the newest Chrome version online (once a day)")
        self._hint(lay, "The language sent to websites is in the LANGUAGE section.")
        self._section(lay, "RESULT")
        self.ua_preview = self._label(lay, "", "Hint")
        self.ua_preview.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addStretch(1)

    def _build_passwords(self):
        lay = self._page("PASSWORDS")
        self._check(lay, "offer_save_passwords", "Offer to save passwords after signing in")
        self._check(lay, "offer_autofill", "Offer to autofill saved logins")
        self._hint(lay, "Passwords are stored in vault.enc, encrypted with a key unique to this install.")
        lay.addSpacing(12)
        open_btn = QPushButton("OPEN DATA FOLDER")
        open_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(DATA_DIR))))
        lay.addWidget(open_btn)
        lay.addStretch(1)

    def _build_downloads(self):
        lay = self._page("DOWNLOADS")
        self._check(lay, "ask_download_location", "Ask where to save each file")
        self._section(lay, "DOWNLOAD FOLDER")
        row = QHBoxLayout()
        edit = QLineEdit()
        edit.setPlaceholderText(str(Path.home() / "Downloads"))
        browse = QPushButton("BROWSE")

        def pick():
            folder = QFileDialog.getExistingDirectory(self, T("Download folder"), edit.text() or str(Path.home()))
            if folder:
                edit.setText(folder)

        browse.clicked.connect(pick)
        row.addWidget(edit, 1)
        row.addWidget(browse)
        lay.addLayout(row)
        self._register("download_dir", edit, edit.text, edit.setText)
        self._hint(lay, "Used when asking is turned off.")
        lay.addStretch(1)

    def _build_about(self):
        lay = self._page("ABOUT")
        logo = BASE_DIR / "logo.png"
        if logo.exists():
            pic = QLabel()
            pic.setPixmap(QPixmap(str(logo)).scaled(
                120, 120, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            lay.addWidget(pic)
        self._label(lay, f"{APP_NAME.upper()}  {APP_VERSION}", "PanelTitle")
        self._hint(lay, "No history. No cache. No trackers.")
        self._hint(lay, TF("Data folder: {path}", path=DATA_DIR))
        self._check(lay, "check_updates", "Check for updates on start (once a day, asks github.com)")
        button = QPushButton(T("Check for updates"))
        button.setAutoDefault(False)
        button.clicked.connect(self.updateRequested.emit)
        lay.addWidget(button, 0, Qt.AlignmentFlag.AlignLeft)
        self.update_status = QLabel()
        self.update_status.setObjectName("Hint")
        self.update_status.setWordWrap(True)
        lay.addWidget(self.update_status)
        lay.addStretch(1)

    # -- data ----------------------------------------------------------------
    def load(self):
        self._loading = True
        for key, (_getter, setter) in self.fields.items():
            value = self.config.get(key)
            if key == "engine" and value not in ENGINES:
                value = "__custom__"
            if key == "proxy_password":
                value = self.net_secrets.get() if self.net_secrets else ""
            setter(value)
        self._loading = False
        self._hook_preview()
        self._update_preview()

    def _hook_preview(self):
        if getattr(self, "_hooked", False):
            return
        self._hooked = True
        for w in self.findChildren((QComboBox, QLineEdit)):
            sig = w.currentIndexChanged if isinstance(w, QComboBox) else w.textChanged
            sig.connect(lambda *_: self._update_preview())

    def collect(self) -> dict:
        data = {key: getter() for key, (getter, _s) in self.fields.items()}
        if data.get("engine") == "__custom__":
            data["engine"] = (data.get("custom_engine_name") or "").strip() or "Custom"
        for key in ("accept_language", "ua_fixed_version", "ua_custom", "home_url",
                    "custom_engine_name", "custom_engine_url", "download_dir",
                    "tor_path", "proxy_host", "proxy_port", "proxy_user"):
            data[key] = (data.get(key) or "").strip()
        return data

    def _update_preview(self):
        if self._loading:
            return
        cfg = dict(self.config.data)
        cfg.update(self.collect())
        full, ua = resolve_identity(cfg)
        self.ua_preview.setText(f"Chrome {full}\n{ua}")
        lang = language_profile(cfg, ROUTE["mode"])
        self.lang_preview.setText(f"Accept-Language: {lang['accept']}\nnavigator.languages: {', '.join(lang['tags'])}")
        self._update_tor_status()

    def show_section(self, name: str):
        if name in self.SECTIONS:
            self.nav.setCurrentRow(self.SECTIONS.index(name))

    def apply(self):
        data = self.collect()
        password = data.pop("proxy_password", None)
        if password is not None and self.net_secrets is not None:
            self.net_secrets.set(password)
        self.config.update(data)
        self.applied.emit()

    def _save_close(self):
        self.apply()
        self.close()

    def _reset(self):
        answer = QMessageBox.question(self, T("Reset"), T("Restore every setting to its default value?"))
        if answer == QMessageBox.StandardButton.Yes:
            self.config.reset()
            self.load()
            self.applied.emit()
