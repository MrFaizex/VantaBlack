#!/usr/bin/env python3
"""
Vantablack - a minimalist, privacy-first desktop browser (PyQt6 + QtWebEngine).

Features
  * Chrome-on-Windows identity (User-Agent, client hints, navigator.platform)
  * Google / Yandex / DuckDuckGo search selector
  * Dark mode on every site; sites with their own dark theme (Google, Yandex, DuckDuckGo ...) keep it
  * One language setting passed to sites (Accept-Language, navigator.languages, search engines)
  * Network-level stealth ad/tracker blocker (QWebEngineUrlRequestInterceptor)
  * No history, no disk cache, off-the-record profile
  * Cookies kept across launches but stored ONLY as Fernet-encrypted data
  * Locally encrypted password manager with autofill and save prompts
  * Optional Dutch exit route (Tor with NL exit nodes, or your own proxy) that fails closed
  * Layered dark QSS interface (near-black shell, hairline borders, red accent) with animated tabs and panels
"""
from __future__ import annotations

import boot  # noqa: F401  (must stay first: sets the Chromium flags)

import bookmarks
import boost
import design
import features
import isolated
import privacy
import shields
import sys
import tabs_downloads
import updates
import time
import vault_lock
from PyQt6.QtCore import QCoreApplication, QLibraryInfo, QLocale, QTimer, QTranslator, Qt
from PyQt6.QtGui import QColor, QIcon, QPalette
from PyQt6.QtWidgets import QApplication
from boot import APP_NAME, BASE_DIR, DATA_DIR, ROUTE
from config import ANIM, ASSETS, Config, TAB, parse_hosts
from extensions import ExtensionHost
from i18n import RU_STRINGS, I18N, T, install_ui_translation, translate_tree
from network import NetSecrets, TorManager, route_proxy
from scripts import AD_DOMAINS
from storage import EncryptedCookieJar, KeyStore, PasswordVault, SecureStore
from theme import UI, make_arrow_png, make_check_png, style_app
from web import Identity, StealthInterceptor, VantaPage, VersionFetcher, apply_profile_settings, build_profile
from window import MainWindow


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #
for module in (features, design, isolated, shields, boost, privacy, tabs_downloads, bookmarks, vault_lock, updates):
    RU_STRINGS.update(module.RU)


def create_app(argv: list) -> QApplication:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Vantablack.Browser")
        except Exception:
            pass
    try:
        QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    except Exception:
        pass
    if I18N["lang"] == "ru":
        QLocale.setDefault(QLocale(QLocale.Language.Russian, QLocale.Country.Russia))
    app = QApplication(argv)
    if I18N["lang"] == "ru":
        qt_tr = QTranslator(app)  # standard buttons and file dialogs
        if qt_tr.load("qtbase_ru", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
            app.installTranslator(qt_tr)
        install_ui_translation()
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(APP_NAME)
    app.setStyle("Fusion")
    logo = BASE_DIR / "logo.png"
    if logo.exists():
        app.setWindowIcon(QIcon(str(logo)))

    return app


def build_window(app: QApplication) -> MainWindow:
    """Create the profile, the stores, the window and its add-ons. Also used by the GUI tests."""
    config = Config(DATA_DIR / "settings.json")
    ANIM["on"] = bool(config.get("animations"))
    ANIM["scale"] = max(10, int(config.get("anim_speed") or 100))
    TAB["max"] = max(100, int(config.get("tab_max_width") or 220))
    try:
        app.styleHints().setColorScheme(
            Qt.ColorScheme.Dark if config.get("force_dark") else Qt.ColorScheme.Unknown
        )
    except Exception:
        pass
    palette = QPalette()
    for role in (
        QPalette.ColorRole.Window, QPalette.ColorRole.Base, QPalette.ColorRole.Button,
        QPalette.ColorRole.AlternateBase, QPalette.ColorRole.ToolTipBase,
    ):
        palette.setColor(role, QColor(UI["bg"]))
    for role in (
        QPalette.ColorRole.WindowText, QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText,
        QPalette.ColorRole.ToolTipText,
    ):
        palette.setColor(role, QColor(UI["text"]))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(UI["text"]))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor(UI["bg"]))
    app.setPalette(palette)

    ASSETS["arrow"] = (DATA_DIR / "arrow.png").as_posix()
    ASSETS["check"] = (DATA_DIR / "check.png").as_posix()
    make_arrow_png(DATA_DIR / "arrow.png")
    make_check_png(DATA_DIR / "check.png")
    style_app(app, config)

    keys = KeyStore(DATA_DIR)
    interceptor = StealthInterceptor(AD_DOMAINS, app)
    interceptor.configure(config)
    profile = build_profile(app, interceptor)
    identity = Identity(profile, interceptor)
    identity.apply_config(config)
    identity.set_dark(bool(config.get("force_dark")), parse_hosts(config.get("native_dark_sites") or ""))
    identity.set_route_scripts(config)
    apply_profile_settings(profile, config)

    jar = EncryptedCookieJar(profile, SecureStore(DATA_DIR / "cookies.enc", keys.get("cookies")), config, app)
    vault = PasswordVault(vault_lock.MasterStore(SecureStore(DATA_DIR / "vault.enc", keys.get("vault"))))

    fetcher = VersionFetcher()
    if (
        ROUTE["mode"] == "off"
        and config.get("ua_mode") == "auto"
        and config.get("auto_update_ua")
        and time.time() - float(config.get("version_checked") or 0) > 86400
    ):
        def got(version):
            config.set("chrome_version", version)
            config.set("version_checked", time.time())
            identity.apply_config(config)
        fetcher.found.connect(got)
        fetcher.start()

    net_secrets = NetSecrets(SecureStore(DATA_DIR / "network.enc", keys.get("network")))
    tor = TorManager(ROUTE["tor_port"], config.get("tor_path") or "", app) if ROUTE["mode"] == "tor_nl" else None
    if tor is not None:
        app.aboutToQuit.connect(tor.stop)

    ext_host = ExtensionHost(profile, config, app)
    ext_host.load_all()
    window = MainWindow(profile, jar, vault, interceptor, config, identity, tor, net_secrets, ext_host)
    boost.install_error_log(DATA_DIR)
    window.shields = shields.Shields(window, T, DATA_DIR, route_proxy)
    window.tools = features.Tools(window, T)
    window.design = design.Design(window, T, VantaPage)
    window.isolation = isolated.Isolation(window, T)
    window.turbo = boost.Turbo(window, T)
    window.guard = vault_lock.Guard(window, T)
    window.privacy = privacy.Privacy(window, T, ROUTE)
    window.extras = tabs_downloads.Extras(window, T, TAB)
    window.bookmarks = bookmarks.Bookmarks(window, T)
    window.updates = updates.Updates(window, T, ROUTE, route_proxy)
    translate_tree(window)
    return window


def main():
    app = create_app(sys.argv)
    window = build_window(app)
    window.play_intro()
    window.show()
    QTimer.singleShot(0, window.start_route)
    QTimer.singleShot(1200, window.offer_extensions)
    QTimer.singleShot(5000, window.updates.start_if_due)
    code = app.exec()
    window.jar.shutdown()
    sys.exit(code)


if __name__ == "__main__":
    main()
