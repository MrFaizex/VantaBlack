"""Web profile, request interceptor, browser identity and the page class."""
from __future__ import annotations

import atexit
import json
import os
import re
import shutil
import threading
import urllib.parse
from PyQt6.QtCore import QObject, Qt, pyqtSignal
from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineScript, QWebEngineSettings, QWebEngineUrlRequestInfo, QWebEngineUrlRequestInterceptor
from PyQt6.QtWidgets import QApplication
from boot import DATA_DIR, ROUTE
from config import CRED_MARK, FALLBACK_CHROME_VERSION, VERSION_URL, parse_hosts, resolve_identity
from language import lang_js, language_profile, uses_native_dark, suffix_in
from network import attach_proxy_auth
from scripts import ADSTUB_JS, CAPTURE_JS, IDENTITY_JS, TZ_JS, WEBRTC_JS, dark_js


def native_dark_active() -> bool:
    """True when Qt really reports a dark colour scheme to the web engine, i.e. when sites that
    have their own dark theme will actually receive prefers-color-scheme: dark. If not, inversion
    stays on everywhere so a page can never come out light."""
    try:
        return QApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
    except Exception:
        return False


# --------------------------------------------------------------------------- #
# Network interceptor: stealth ad blocking + identity headers
# --------------------------------------------------------------------------- #
class StealthInterceptor(QWebEngineUrlRequestInterceptor):
    def __init__(self, domains, parent=None):
        super().__init__(parent)
        self.base = frozenset(domains)
        self.domains = self.base
        self.allow = frozenset()
        self.enabled = True
        self.gpc = True
        self.hints = True
        self.blocked = 0
        self.listed = None  # set by shields: EasyList / EasyPrivacy
        self._cache: dict = {}
        self.major = FALLBACK_CHROME_VERSION.split(".")[0]

    def configure(self, config):
        extra = parse_hosts(config.get("custom_block") or "")
        self.domains = frozenset(self.base | extra)
        self.allow = frozenset(parse_hosts(config.get("block_allowlist") or ""))
        self.gpc = bool(config.get("send_gpc"))
        self.hints = bool(config.get("spoof_hints"))
        self.enabled = bool(config.get("adblock"))
        self._cache = {}

    def set_version(self, full_version: str):
        self.major = full_version.split(".")[0]

    def _is_blocked(self, host: str) -> bool:
        cache = self._cache
        hit = cache.get(host)
        if hit is not None:
            return hit
        parts = host.split(".")
        domains = self.domains
        result = any(".".join(parts[i:]) in domains for i in range(len(parts) - 1))
        if len(cache) > 20000:
            cache.clear()
        cache[host] = result
        return result

    def interceptRequest(self, info: QWebEngineUrlRequestInfo):
        try:
            url = info.requestUrl()
            if url.scheme() not in ("http", "https"):
                return
            main_frame = (
                info.resourceType() == QWebEngineUrlRequestInfo.ResourceType.ResourceTypeMainFrame
            )
            host, first = url.host().lower(), info.firstPartyUrl().host().lower()
            if self.enabled and not main_frame and (
                    self._is_blocked(host) or (self.listed is not None and self.listed(host, first))):
                if not (self.allow and first and suffix_in(first, self.allow)):
                    info.block(True)
                    self.blocked += 1
                    return
            if self.hints:
                major = self.major
                info.setHttpHeader(
                    b"sec-ch-ua",
                    f'"Chromium";v="{major}", "Google Chrome";v="{major}", "Not_A Brand";v="24"'.encode(),
                )
                info.setHttpHeader(b"sec-ch-ua-mobile", b"?0")
                info.setHttpHeader(b"sec-ch-ua-platform", b'"Windows"')
            if self.gpc:
                info.setHttpHeader(b"Sec-GPC", b"1")
        except Exception:
            pass


# --------------------------------------------------------------------------- #
# Chrome identity (UA) - best-effort latest stable version lookup
# --------------------------------------------------------------------------- #
class VersionFetcher(QObject):
    found = pyqtSignal(str)

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        try:
            req = urllib.request.Request(VERSION_URL, headers={"Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=6) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            version = payload["versions"][0]["version"]
            if re.fullmatch(r"\d+\.\d+\.\d+\.\d+", version):
                self.found.emit(version)
        except Exception:
            pass


class Identity:
    """Applies the browser identity and the dark-mode script to the profile."""

    def __init__(self, profile, interceptor):
        self.profile = profile
        self.interceptor = interceptor
        self.script = None
        self.managed: dict = {}
        self.current_ua = ""

    def apply(self, full_version: str, ua: str, spoof_js: bool = True):
        self.profile.setHttpUserAgent(ua)
        self.current_ua = ua
        self.interceptor.set_version(full_version)
        scripts = self.profile.scripts()
        if self.script is not None:
            scripts.remove(self.script)
            self.script = None
        if spoof_js:
            source = IDENTITY_JS.replace("__MAJOR__", full_version.split(".")[0]).replace(
                "__FULL__", full_version
            )
            self.script = make_script(
                "vb-identity", source, QWebEngineScript.InjectionPoint.DocumentCreation, True
            )
            scripts.insert(self.script)

    def apply_config(self, config):
        full, ua = resolve_identity(config)
        self.apply(full, ua, bool(config.get("spoof_hints")))
        self.set_language(config)

    def _set_managed(self, name: str, source):
        scripts = self.profile.scripts()
        old = self.managed.pop(name, None)
        if old is not None:
            scripts.remove(old)
        if source:
            script = make_script(name, source, QWebEngineScript.InjectionPoint.DocumentCreation, True)
            scripts.insert(script)
            self.managed[name] = script

    def set_dark(self, enabled: bool, extra_hosts=()):
        self._set_managed("vb-dark", dark_js(extra_hosts) if enabled else None)

    def set_language(self, config):
        lang = language_profile(config.data, ROUTE["mode"])
        self._set_managed("vb-lang", lang_js(lang) if config.get("lang_spoof_js") else None)

    def set_route_scripts(self, config):
        routed = ROUTE["mode"] != "off"
        self._set_managed("vb-webrtc", WEBRTC_JS if routed and config.get("route_block_webrtc") else None)
        self._set_managed("vb-tz", TZ_JS if routed and config.get("route_spoof_timezone") else None)


def make_script(name, source, point, subframes, world=None):
    script = QWebEngineScript()
    script.setName(name)
    script.setSourceCode(source)
    script.setInjectionPoint(point)
    script.setRunsOnSubFrames(subframes)
    script.setWorldId(world if world is not None else QWebEngineScript.ScriptWorldId.MainWorld)
    return script


def set_attr(settings, name, value):
    attr = getattr(QWebEngineSettings.WebAttribute, name, None)
    if attr is not None:
        settings.setAttribute(attr, value)


def apply_profile_settings(profile, config):
    settings = profile.settings()
    for name, key in (
        ("JavascriptEnabled", "javascript"),
        ("WebRTCPublicInterfacesOnly", "webrtc_public_only"),
        ("PluginsEnabled", "plugins"),
        ("PdfViewerEnabled", "pdf_viewer"),
        ("LocalStorageEnabled", "local_storage"),
        ("ForceDarkMode", "force_dark"),
    ):
        set_attr(settings, name, bool(config.get(key)))
    profile.setHttpAcceptLanguage(language_profile(config.data, ROUTE["mode"])["accept"])


PROFILE_KEEP = ("local extension settings", "extensions")


def sweep_profile(path):
    """Delete the web profile's data except what the installed extensions need to keep their settings."""
    try:
        names = os.listdir(path)
    except (OSError, TypeError):
        return
    for name in names:
        if name.lower() in PROFILE_KEEP:
            continue
        full = os.path.join(path, name)
        try:
            if os.path.isdir(full) and not os.path.islink(full):
                shutil.rmtree(full, ignore_errors=True)
            else:
                os.remove(full)
        except OSError:
            pass


def build_profile(app, interceptor):
    # A NAMED profile is required: Qt refuses to load extensions into an off-the-record one.
    # Because it writes to disk, everything except the extensions' own settings is wiped
    # at start-up and on exit (see sweep_profile), so no history/cookies/site data survives.
    # Off the record (nothing on disk) unless an extension is installed: Qt loads extensions only into a named profile.
    if any((DATA_DIR / "extensions").glob("*/manifest.json")):
        profile = QWebEngineProfile("vantablack", app)
    else:
        profile = QWebEngineProfile(app)
    sweep_profile(profile.persistentStoragePath())
    sweep_profile(profile.cachePath())
    atexit.register(sweep_profile, profile.persistentStoragePath())
    atexit.register(sweep_profile, profile.cachePath())
    profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.NoCache)
    profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.NoPersistentCookies)
    profile.setSpellCheckEnabled(False)
    profile.setUrlRequestInterceptor(interceptor)

    settings = profile.settings()
    for name, value in {
        "JavascriptCanOpenWindows": True,
        "FullScreenSupportEnabled": True,
        "ScrollAnimatorEnabled": True,
        "AutoLoadIconsForPage": False,
        "TouchIconsEnabled": False,
        "DnsPrefetchEnabled": False,
        "HyperlinkAuditingEnabled": False,
        "ScreenCaptureEnabled": False,
        "AllowRunningInsecureContent": False,
        "ErrorPageEnabled": True,
    }.items():
        set_attr(settings, name, value)

    scripts = profile.scripts()
    point = QWebEngineScript.InjectionPoint
    scripts.insert(make_script("vb-adstub", ADSTUB_JS, point.DocumentCreation, True))
    scripts.insert(
        make_script(
            "vb-capture", CAPTURE_JS, point.DocumentReady, False,
            QWebEngineScript.ScriptWorldId.ApplicationWorld,
        )
    )
    return profile


# --------------------------------------------------------------------------- #
# Web page / view
# --------------------------------------------------------------------------- #
class VantaPage(QWebEnginePage):
    credentialCaptured = pyqtSignal(str, str, str)

    def __init__(self, profile, window, parent=None):
        super().__init__(profile, parent)
        self.window_ref = window
        attach_proxy_auth(self, window.proxy_credentials)

    def apply_dark_policy(self, url=None):
        """Algorithmic inversion only where the site has no dark theme of its own."""
        cfg = self.window_ref.config
        on = bool(cfg.get("force_dark"))
        if on:
            host = (url if url is not None else self.url()).host()
            if native_dark_active() and uses_native_dark(host, parse_hosts(cfg.get("native_dark_sites") or "")):
                on = False
        set_attr(self.settings(), "ForceDarkMode", on)

    def acceptNavigationRequest(self, url, nav_type, is_main_frame):
        if is_main_frame:
            try:
                self.apply_dark_policy(url)
            except Exception:
                pass
        return super().acceptNavigationRequest(url, nav_type, is_main_frame)

    def javaScriptConsoleMessage(self, level, message, line, source):
        if message.startswith(CRED_MARK):
            try:
                data = json.loads(message[len(CRED_MARK):])
                self.credentialCaptured.emit(
                    self.url().host(), str(data.get("u", "")), str(data.get("p", ""))
                )
            except (ValueError, AttributeError):
                pass
            return
        # Page console output is deliberately discarded.

    def createWindow(self, window_type):
        background = window_type == QWebEnginePage.WebWindowType.WebBrowserBackgroundTab
        view = self.window_ref.open_tab(None, background=background, blank=True)
        return view.page()
