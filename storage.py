"""Encrypted storage: keys, cookies and the password vault."""
from __future__ import annotations

import csv
import json
import os
import re
import time
import urllib.parse
import uuid
from PyQt6.QtCore import QByteArray, QObject, QTimer, QUrl
from PyQt6.QtNetwork import QNetworkCookie
from PyQt6.QtWebEngineCore import QWebEngineProfile
from cryptography.fernet import Fernet, InvalidToken
from pathlib import Path


class KeyStore:
    """Unique Fernet keys per purpose. OS keyring first, 0600 key file as fallback."""

    SERVICE = "Vantablack"

    def __init__(self, directory: Path):
        self.dir = directory

    def _kr_get(self, name):
        try:
            import keyring
            value = keyring.get_password(self.SERVICE, name)
            return value.encode() if value else None
        except Exception:
            return None

    def _kr_set(self, name, key):
        try:
            import keyring
            keyring.set_password(self.SERVICE, name, key.decode())
            return keyring.get_password(self.SERVICE, name) == key.decode()
        except Exception:
            return False

    def _file(self, name):
        return self.dir / f"{name}.key"

    def _file_get(self, name):
        try:
            data = self._file(name).read_bytes().strip()
            return data or None
        except OSError:
            return None

    def _file_set(self, name, key):
        path = self._file(name)
        path.write_bytes(key)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass

    def get(self, name: str) -> bytes:
        key = self._kr_get(name) or self._file_get(name)
        if key:
            return key
        key = Fernet.generate_key()
        if not self._kr_set(name, key):
            self._file_set(name, key)
        return key


class SecureStore:
    """JSON document encrypted with Fernet and written atomically."""

    def __init__(self, path: Path, key: bytes):
        self.path = path
        self.fernet = Fernet(key)

    def load(self, default):
        if not self.path.exists():
            return default
        try:
            return json.loads(self.fernet.decrypt(self.path.read_bytes()).decode("utf-8"))
        except (InvalidToken, ValueError, OSError):
            try:
                self.path.replace(self.path.with_suffix(".corrupt"))
            except OSError:
                pass
            return default

    def save(self, obj):
        tmp = self.path.with_suffix(".tmp")
        tmp.write_bytes(self.fernet.encrypt(json.dumps(obj).encode("utf-8")))
        os.replace(tmp, self.path)


# --------------------------------------------------------------------------- #
# Encrypted cookie jar (profile is off-the-record; this is the ONLY persistence)
# --------------------------------------------------------------------------- #
class CookiePolicy:
    """Cookie filter callable (runs on the IO thread)."""

    def __init__(self):
        self.block_third_party = False

    def __call__(self, request) -> bool:
        try:
            return not (self.block_third_party and request.thirdParty)
        except Exception:
            return True


class EncryptedCookieJar(QObject):
    def __init__(self, profile: QWebEngineProfile, store: SecureStore, config, parent=None):
        super().__init__(parent)
        self.store = store
        self.store_api = profile.cookieStore()
        self.cookies: dict = {}
        self.closing = False
        self.persist = True
        self.clear_on_exit = False
        self.policy = CookiePolicy()
        self.configure(config)
        self.store_api.setCookieFilter(self.policy)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(1500)
        self.timer.timeout.connect(self.flush)
        if self.persist:
            self._restore()
        else:
            self.flush()
        self.store_api.cookieAdded.connect(self._added)
        self.store_api.cookieRemoved.connect(self._removed)

    def configure(self, config):
        self.persist = bool(config.get("persist_cookies"))
        self.clear_on_exit = bool(config.get("clear_cookies_on_exit"))
        self.policy.block_third_party = bool(config.get("block_third_party_cookies"))
        if hasattr(self, "timer"):
            self.timer.start()

    @staticmethod
    def _key(cookie: QNetworkCookie) -> str:
        name = bytes(cookie.name()).decode("latin-1")
        return f"{cookie.domain()}|{cookie.path()}|{name}"

    @staticmethod
    def _origin(domain: str) -> str:
        return "https://" + domain.lstrip(".")

    def _restore(self):
        saved = self.store.load({})
        now = time.time()
        for key, item in saved.items():
            parsed = QNetworkCookie.parseCookies(QByteArray(item["raw"].encode("utf-8")))
            if not parsed:
                continue
            cookie = parsed[0]
            if not cookie.isSessionCookie() and cookie.expirationDate().toSecsSinceEpoch() < now:
                continue
            self.cookies[key] = item
            self.store_api.setCookie(cookie, QUrl(item["origin"]))

    def _added(self, cookie: QNetworkCookie):
        if self.closing:
            return
        raw = bytes(cookie.toRawForm()).decode("utf-8", "replace")
        self.cookies[self._key(cookie)] = {"origin": self._origin(cookie.domain()), "raw": raw}
        self.timer.start()

    def _removed(self, cookie: QNetworkCookie):
        if self.closing:
            return
        self.cookies.pop(self._key(cookie), None)
        self.timer.start()

    def flush(self):
        try:
            self.store.save(self.cookies if self.persist else {})
        except OSError:
            pass

    def clear(self):
        self.store_api.deleteAllCookies()
        self.cookies.clear()
        self.flush()

    def shutdown(self):
        self.closing = True
        if self.clear_on_exit:
            self.cookies.clear()
        self.flush()


# --------------------------------------------------------------------------- #
# Password vault
# --------------------------------------------------------------------------- #
class PasswordVault:
    def __init__(self, store: SecureStore):
        self.store = store
        self.entries: list = self.store.load([])

    @staticmethod
    def norm(host: str) -> str:
        host = (host or "").lower().strip()
        return host[4:] if host.startswith("www.") else host

    def all(self):
        return sorted(self.entries, key=lambda e: (e["site"], e["username"].lower()))

    def get(self, entry_id):
        for entry in self.entries:
            if entry["id"] == entry_id:
                return entry
        return None

    def upsert(self, site, username, password, entry_id=None, notes=None):
        site = self.norm(site)
        entry = self.get(entry_id) if entry_id else None
        if entry is None:
            entry = {"id": uuid.uuid4().hex}
            self.entries.append(entry)
        entry.update({"site": site, "username": username, "password": password, "updated": time.time()})
        if notes is not None:
            entry["notes"] = notes
        self._save()
        return entry

    def reuse_count(self, password, entry_id=None):
        """How many OTHER logins use exactly this password."""
        if not password:
            return 0
        return sum(1 for e in self.entries if e.get("password") == password and e["id"] != entry_id)

    CSV_FIELDS = {
        "site": ("url", "origin", "hostname", "login_uri", "website", "web site", "name", "title"),
        "username": ("username", "login_username", "login", "user", "user name", "email", "e-mail"),
        "password": ("password", "login_password", "pass"),
        "notes": ("note", "notes", "extra", "comments"),
    }

    @classmethod
    def _site_from(cls, raw: str) -> str:
        raw = (raw or "").strip()
        if not raw:
            return ""
        parsed = urllib.parse.urlparse(raw if "://" in raw else "//" + raw)
        return cls.norm(parsed.hostname or raw)

    def import_csv(self, path):
        """Import a CSV exported by Chrome, Firefox, Edge, Bitwarden ... Returns (added, updated, skipped)."""
        added = updated = skipped = 0
        with open(path, newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            names = {(n or "").strip().lower(): n for n in (reader.fieldnames or [])}

            def pick(row, key):
                for candidate in self.CSV_FIELDS[key]:
                    if candidate in names and (row.get(names[candidate]) or "").strip():
                        return row[names[candidate]].strip(), candidate
                return "", ""

            for row in reader:
                site_raw, used = pick(row, "site")
                if used == "name" and "url" in names and (row.get(names["url"]) or "").strip():
                    site_raw = row[names["url"]].strip()
                site = self._site_from(site_raw)
                user, _ = pick(row, "username")
                password, _ = pick(row, "password")
                notes, _ = pick(row, "notes")
                if not site or not password:
                    skipped += 1
                    continue
                existing = self.find(site, user)
                if existing is not None and existing["site"] == site:
                    if existing.get("password") == password:
                        skipped += 1
                        continue
                    existing.update({"password": password, "updated": time.time()})
                    updated += 1
                else:
                    self.entries.append({"id": uuid.uuid4().hex, "site": site, "username": user,
                                         "password": password, "notes": notes, "updated": time.time()})
                    added += 1
        if added or updated:
            self._save()
        return added, updated, skipped

    def export_csv(self, path) -> int:
        entries = self.all()
        with open(path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["name", "url", "username", "password", "note"])
            for e in entries:
                writer.writerow([e["site"], f"https://{e['site']}", e["username"], e["password"], e.get("notes", "")])
        return len(entries)

    def delete(self, entry_id):
        self.entries = [e for e in self.entries if e["id"] != entry_id]
        self._save()

    def for_host(self, host):
        host = self.norm(host)
        out = []
        for entry in self.entries:
            site = entry["site"]
            if host == site or host.endswith("." + site):
                out.append(entry)
        return out

    def find(self, host, username):
        for entry in self.for_host(host):
            if entry["username"] == username:
                return entry
        return None

    def _save(self):
        self.store.save(self.entries)


# --------------------------------------------------------------------------- #
# Vault panel
# --------------------------------------------------------------------------- #
def password_strength(password: str):
    """(level, bits): level -1 empty, 0 weak, 1 fair, 2 good, 3 strong. A rough entropy estimate."""
    if not password:
        return -1, 0.0
    import math
    pool = 0
    pool += 26 if re.search(r"[a-z]", password) else 0
    pool += 26 if re.search(r"[A-Z]", password) else 0
    pool += 10 if re.search(r"\d", password) else 0
    pool += 33 if re.search(r"[^A-Za-z0-9]", password) else 0
    bits = len(password) * math.log2(max(pool, 2))
    if len(set(password)) <= len(password) / 2:
        bits *= 0.6
    if re.search(r"(.)\1{2,}|0123|1234|2345|3456|4567|5678|6789|abcd|qwer|asdf|password|парол", password.lower()):
        bits *= 0.6
    level = 0 if bits < 40 else 1 if bits < 60 else 2 if bits < 80 else 3
    return level, bits
