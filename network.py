"""Proxy, Tor and exit-country check."""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
from PyQt6.QtCore import QObject, QProcess, QTimer, QUrl, pyqtSignal
from PyQt6.QtNetwork import QNetworkProxy
from PyQt6.QtWebEngineCore import QWebEnginePage
from pathlib import Path
from boot import BASE_DIR, DATA_DIR, ROUTE
from config import IP_CHECK_URLS
from i18n import T, TF
from storage import SecureStore


def route_proxy():
    """QNetworkProxy that matches the browser's network route (never direct while a route is on)."""
    if ROUTE["mode"] == "off":
        return QNetworkProxy(QNetworkProxy.ProxyType.NoProxy)
    url = QUrl(ROUTE["proxy_url"])
    kind = QNetworkProxy.ProxyType.Socks5Proxy if url.scheme().startswith("socks") else QNetworkProxy.ProxyType.HttpProxy
    return QNetworkProxy(kind, url.host(), url.port())


# --------------------------------------------------------------------------- #
# Network route: Tor (Dutch exits) or a user-supplied proxy
# --------------------------------------------------------------------------- #
def route_signature(config) -> tuple:
    mode = config.get("route_mode")
    if mode == "tor_nl":
        return (mode, config.get("tor_path") or "")
    if mode == "proxy":
        return (mode, config.get("proxy_type"), str(config.get("proxy_host") or "").strip(),
                str(config.get("proxy_port") or "").strip())
    return ("off",)


class NetSecrets:
    """Proxy password, kept in its own Fernet-encrypted file."""

    def __init__(self, store: SecureStore):
        self.store = store
        self.data = store.load({})

    def get(self) -> str:
        return str(self.data.get("proxy_password", ""))

    def set(self, value: str):
        self.data["proxy_password"] = value
        self.store.save(self.data)


def attach_proxy_auth(page, credentials):
    def handler(_url, authenticator, _host):
        user, password = credentials()
        if user:
            authenticator.setUser(user)
            authenticator.setPassword(password)

    page.proxyAuthenticationRequired.connect(handler)


def find_tor(custom: str = ""):
    exe = "tor.exe" if sys.platform == "win32" else "tor"
    candidates = []
    if custom:
        c = Path(custom)
        candidates += [c] if c.suffix or c.is_file() else [c / exe, c / "tor" / exe]
    roots = [BASE_DIR, Path(sys.executable).parent, DATA_DIR, Path(__file__).resolve().parent]
    for root in roots:
        candidates += [root / "tor" / exe, root / exe]
    home = Path.home()
    if sys.platform == "win32":
        for base in (
            home / "Desktop", home / "Downloads",
            Path(os.environ.get("LOCALAPPDATA", "")), Path(os.environ.get("PROGRAMFILES", "")),
            Path(os.environ.get("PROGRAMFILES(X86)", "")),
        ):
            candidates.append(base / "Tor Browser" / "Browser" / "TorBrowser" / "Tor" / exe)
    elif sys.platform == "darwin":
        candidates.append(Path("/Applications/Tor Browser.app/Contents/MacOS/Tor/tor"))
    for candidate in candidates:
        try:
            if candidate.is_file():
                return candidate
        except OSError:
            pass
    found = shutil.which("tor")
    return Path(found) if found else None


def find_geoip(tor: Path):
    here, up = tor.parent, tor.parent.parent
    v4 = [here / "geoip", here / "data" / "geoip", up / "data" / "geoip",
          up / "Data" / "Tor" / "geoip", Path("/usr/share/tor/geoip"), Path("/usr/local/share/tor/geoip")]
    for first in v4:
        if first.is_file():
            second = first.parent / "geoip6"
            return first, (second if second.is_file() else None)
    return None


class TorManager(QObject):
    """Runs a private tor client whose exit nodes are restricted to the Netherlands."""

    progress = pyqtSignal(int, str)
    ready = pyqtSignal()
    failed = pyqtSignal(str)

    def __init__(self, port: int, custom_path: str = "", parent=None):
        super().__init__(parent)
        self.port = port
        self.custom_path = custom_path
        self.proc = None
        self.is_ready = False
        self.stopping = False
        self.last_args: list = []

    def start(self):
        tor = find_tor(self.custom_path)
        if tor is None:
            self.failed.emit(T(
                "Tor was not found. Put the Tor Expert Bundle in the 'tor' folder next to "
                "Vantablack, or set its path in Settings > Network."
            ))
            return
        data_dir = DATA_DIR / "tor-data"
        data_dir.mkdir(parents=True, exist_ok=True)
        args = [
            "--SocksPort", f"127.0.0.1:{self.port}",
            "--DataDirectory", str(data_dir),
            "--ExitNodes", "{nl}", "--StrictNodes", "1",
            "--ClientOnly", "1", "--AvoidDiskWrites", "1",
            "--Log", "notice stdout",
        ]
        geo = find_geoip(tor)
        if geo:
            args += ["--GeoIPFile", str(geo[0])]
            if geo[1]:
                args += ["--GeoIPv6File", str(geo[1])]
        self.last_args = args
        self.proc = QProcess(self)
        self.proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.proc.setWorkingDirectory(str(tor.parent))
        self.proc.readyReadStandardOutput.connect(self._read)
        self.proc.finished.connect(self._finished)
        self.proc.errorOccurred.connect(self._error)
        if sys.platform == "win32":
            try:
                def no_window(arguments):
                    arguments.flags |= 0x08000000  # CREATE_NO_WINDOW
                self.proc.setCreateProcessArgumentsModifier(no_window)
            except Exception:
                pass
        self.proc.start(str(tor), args)

    def _read(self):
        text = bytes(self.proc.readAllStandardOutput()).decode("utf-8", "replace")
        for line in text.splitlines():
            match = re.search(r"Bootstrapped (\d+)%[^:]*:?\s*(.*)", line)
            if match:
                pct = int(match.group(1))
                self.progress.emit(pct, match.group(2).strip())
                if pct >= 100 and not self.is_ready:
                    self.is_ready = True
                    self.ready.emit()
            elif "[err]" in line:
                self.failed.emit(line.split("]", 1)[-1].strip()[:180])

    def _finished(self, code, _status):
        if not self.stopping and not self.is_ready:
            self.failed.emit(TF("Tor stopped unexpectedly (exit code {code}).", code=code))

    def _error(self, _error):
        if not self.stopping and not self.is_ready:
            self.failed.emit(T("Tor could not be started."))

    def stop(self):
        self.stopping = True
        if self.proc is not None and self.proc.state() != QProcess.ProcessState.NotRunning:
            self.proc.terminate()
            if not self.proc.waitForFinished(2500):
                self.proc.kill()
                self.proc.waitForFinished(1000)


class ExitChecker(QObject):
    """Asks an IP-info service which IP/country the browser engine really exits from."""

    done = pyqtSignal(str, str, str)  # ip, country, error

    def __init__(self, profile, credentials, parent=None):
        super().__init__(parent)
        self.profile = profile
        self.credentials = credentials
        self.page = None
        self.index = 0
        self.busy = False
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(25000)
        self.timer.timeout.connect(self._timeout)

    def start(self):
        if self.busy:
            return
        self.busy = True
        self.index = 0
        self._try()

    def _dispose(self):
        if self.page is not None:
            self.page.deleteLater()
            self.page = None

    def _try(self):
        if self.index >= len(IP_CHECK_URLS):
            self._finish("", "", "the IP check service did not answer")
            return
        self._dispose()
        page = QWebEnginePage(self.profile, self)
        attach_proxy_auth(page, self.credentials)
        page.loadFinished.connect(self._loaded)
        self.page = page
        self.timer.start()
        page.load(QUrl(IP_CHECK_URLS[self.index]))

    def _next(self):
        self.index += 1
        QTimer.singleShot(0, self._try)

    def _timeout(self):
        self._next()

    def _loaded(self, ok):
        if not ok:
            self.timer.stop()
            self._next()
            return
        self.page.toPlainText(self._text)

    def _text(self, text):
        try:
            data = json.loads((text or "").strip())
            ip = str(data.get("ip", ""))
            country = str(data.get("country") or data.get("country_code") or "").upper()
            if ip:
                self._finish(ip, country, "")
                return
        except (ValueError, AttributeError):
            pass
        self.timer.stop()
        self._next()

    def _finish(self, ip, country, error):
        self.timer.stop()
        self._dispose()
        self.busy = False
        self.done.emit(ip, country, error)
