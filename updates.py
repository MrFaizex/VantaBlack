"""Update check against the GitHub releases of this project. It only reports and opens the
release page; nothing is downloaded or run automatically."""
from __future__ import annotations

import json
import re
import time

from PyQt6.QtCore import QObject, QUrl, pyqtSignal
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from build_info import UPDATE_REPO
from config import APP_VERSION

DAY = 86400
RU = {
    "Check for updates": "Проверить обновления",
    "Check for updates on start (once a day, asks github.com)": "Проверять обновления при запуске (раз в день, запрос к github.com)",
    "Version {version} is available.": "Доступна версия {version}.",
    "OPEN PAGE": "ОТКРЫТЬ СТРАНИЦУ",
    "You have the latest version.": "У вас последняя версия.",
    "Could not check for updates: {error}.": "Не удалось проверить обновления: {error}.",
    "This build has no release repository set, so updates cannot be checked.":
        "В этой сборке не указан репозиторий с релизами, поэтому проверить обновления нельзя.",
    "no published releases found": "опубликованных релизов нет",
    "GitHub is limiting requests from this address, try again later":
        "GitHub ограничил запросы с этого адреса, попробуйте позже",
    "unexpected answer from GitHub": "неожиданный ответ GitHub",
    "the network route is not set up": "сетевой маршрут не настроен",
}


def parse_version(text) -> tuple | None:
    """'v1.14.0' -> (1, 14, 0). None for anything that is not a plain version number."""
    match = re.fullmatch(r"v?(\d+(?:\.\d+){0,3})", str(text).strip())
    if not match:
        return None
    parts = [int(p) for p in match.group(1).split(".")]
    return tuple(parts + [0] * (4 - len(parts)))


def read_release(body: bytes, repo: str, current: str):
    """(version, page URL) when the release is newer, None when it is not.
    Raises ValueError for an answer that cannot be trusted."""
    data = json.loads(body)
    if not isinstance(data, dict):
        raise ValueError("not a release")
    found = parse_version(data.get("tag_name", ""))
    url = str(data.get("html_url", ""))
    if found is None or not url.startswith(f"https://github.com/{repo}/releases/"):
        raise ValueError("not a release")
    if found <= parse_version(current):
        return None
    return str(data["tag_name"]).strip().lstrip("v"), url


class Updates(QObject):
    finished = pyqtSignal()
    message = pyqtSignal(str)  # shown inside Settings, which covers the prompt bar

    def __init__(self, win, T, route, proxy_factory, repo=UPDATE_REPO):
        super().__init__(win)
        self.win, self.T, self.route, self.proxy_factory, self.repo = win, T, route, proxy_factory, repo
        self.net = QNetworkAccessManager(self)
        self.reply = None

    def start_if_due(self):
        """The automatic check: opt-in, once a day, and never while a route is on."""
        config = self.win.config
        if (self.repo and config.get("check_updates") and self.route["mode"] == "off"
                and time.time() - float(config.get("update_checked") or 0) > DAY):
            self.check(quiet=True)

    def check(self, quiet=False):
        if not self.repo:
            self._say(quiet, "This build has no release repository set, so updates cannot be checked.")
            return
        if self.route.get("error"):
            self._failed(quiet, "the network route is not set up")
            return
        if self.reply is not None:
            return
        proxy = self.proxy_factory()
        if self.route["mode"] == "proxy":
            user, password = self.win.proxy_credentials()
            proxy.setUser(user)
            proxy.setPassword(password)
        self.net.setProxy(proxy)
        request = QNetworkRequest(QUrl(f"https://api.github.com/repos/{self.repo}/releases/latest"))
        request.setRawHeader(b"User-Agent", b"Vantablack")
        request.setRawHeader(b"Accept", b"application/vnd.github+json")
        request.setTransferTimeout(20000)
        self.reply = self.net.get(request)
        self.reply.finished.connect(lambda: self._received(quiet))

    def _received(self, quiet):
        reply, self.reply = self.reply, None
        reply.deleteLater()
        status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        if status == 404:
            self._failed(quiet, "no published releases found")
        elif status in (403, 429):
            self._failed(quiet, "GitHub is limiting requests from this address, try again later")
        elif reply.error() != QNetworkReply.NetworkError.NoError:
            self._failed(quiet, reply.errorString())
        else:
            self.handle(bytes(reply.readAll()), quiet)
        self.finished.emit()

    def handle(self, body: bytes, quiet: bool):
        try:
            found = read_release(body, self.repo, APP_VERSION)
        except ValueError:
            self._failed(quiet, "unexpected answer from GitHub")
            return
        self.win.config.set("update_checked", time.time())
        if found is None:
            self._say(quiet, "You have the latest version.")
            return
        version, url = found
        text = self.T("Version {version} is available.").format(version=version)
        self.message.emit(text)
        self.win.show_prompt(text, self.T("OPEN PAGE"), lambda: self.win.open_tab(url))

    def _say(self, quiet, text):
        if not quiet:
            self._tell(self.T(text))

    def _failed(self, quiet, error):
        if not quiet:
            self._tell(self.T("Could not check for updates: {error}.").format(error=self.T(error)))

    def _tell(self, text):
        self.message.emit(text)
        self.win.show_prompt(text, "OK", lambda: None)
