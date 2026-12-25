"""Installing and loading browser extensions."""
from __future__ import annotations

import io
import json
import os
import shutil
import zipfile
from PyQt6.QtCore import QObject, QUrl, pyqtSignal
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from pathlib import Path
from boot import DATA_DIR, ROUTE
from config import resolve_identity
from i18n import T, TF
from network import route_proxy


# --------------------------------------------------------------------------- #
# Built-in extensions (fetched once, on request, from the Chrome Web Store)
# --------------------------------------------------------------------------- #
EXTENSIONS = (
    {"id": "ponfpcnoihfmfllpaingbgckeeldkhle", "name": "Enhancer for YouTube",
     "about": "Playback speed, volume, cinema mode, repeat and other YouTube controls."},
    {"id": "mnjggcdmjocbbbhaepdhchncahnbgone", "name": "SponsorBlock for YouTube",
     "about": "Skips sponsors, intros, outros and other segments in YouTube videos."},
    {"id": "mdjildafknihdffpkfmmpnpoiajfjnjd", "name": "Consent-O-Matic",
     "about": "Answers cookie consent pop-ups for you, refusing what is not needed."},
    {"id": "ldpochfccmkkmhdbclfhpagapcfdljkj", "name": "Decentraleyes",
     "about": "Serves common libraries from the browser instead of third-party CDNs."},
)
CRX_URL = (
    "https://clients2.google.com/service/update2/crx?response=redirect&prodversion={ver}"
    "&acceptformat=crx2,crx3&x=id%3D{id}%26installsource%3Dondemand%26uc"
)


def crx_to_zip(data: bytes) -> bytes:
    if data[:4] != b"Cr24":
        raise ValueError(T("The download is not an extension package"))
    version = int.from_bytes(data[4:8], "little")
    if version == 3:
        start = 12 + int.from_bytes(data[8:12], "little")
    elif version == 2:
        start = 16 + int.from_bytes(data[8:12], "little") + int.from_bytes(data[12:16], "little")
    else:
        raise ValueError(TF("Unsupported package format {version}", version=version))
    return data[start:]


def unpack_extension(zip_bytes: bytes, target: Path) -> dict:
    """Unpack into `target` (atomically) and return the manifest. Raises ValueError with a reason."""
    tmp = target.with_name(target.name + ".part")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    try:
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as archive:
            root = tmp.resolve()
            for member in archive.infolist():
                name = member.filename.replace("\\", "/")
                if name.startswith("_metadata/") or name.endswith("/"):
                    continue  # _metadata is reserved and refused when loading an unpacked extension
                dest = (tmp / name).resolve()
                if root not in dest.parents:
                    raise ValueError(T("The package contains an unsafe path"))
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(archive.read(member))
        manifest = json.loads((tmp / "manifest.json").read_text(encoding="utf-8-sig"))
        if int(manifest.get("manifest_version", 0)) != 3:
            raise ValueError(
                T("This extension still uses Manifest V2, which the browser engine cannot load")
            )
        shutil.rmtree(target, ignore_errors=True)
        os.replace(tmp, target)
        return manifest
    except (zipfile.BadZipFile, KeyError, OSError, json.JSONDecodeError) as exc:
        raise ValueError(TF("The package is damaged ({kind})", kind=exc.__class__.__name__)) from None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


class ExtensionHost(QObject):
    """Loads the unpacked extensions from the data folder into the web profile, and installs them on request."""
    changed = pyqtSignal()

    def __init__(self, profile, config, parent=None):
        super().__init__(parent)
        self.profile = profile
        self.config = config
        self.dir = DATA_DIR / "extensions"
        self.mgr = profile.extensionManager()
        self.status = {}
        self._replies = {}
        self.net = QNetworkAccessManager(self)
        self.mgr.loadFinished.connect(self._on_loaded)

    # -- state -------------------------------------------------------------
    def installed(self, ext_id: str) -> bool:
        return (self.dir / ext_id / "manifest.json").exists()

    def version(self, ext_id: str) -> str:
        try:
            return str(json.loads((self.dir / ext_id / "manifest.json").read_text(encoding="utf-8-sig")).get("version", ""))
        except (OSError, ValueError):
            return ""

    def describe(self, ext_id: str) -> str:
        if ext_id in self._replies:
            return T("Downloading\u2026")
        if self.status.get(ext_id):
            return self.status[ext_id]
        return TF("Installed {version}", version=self.version(ext_id)) if self.installed(ext_id) else T("Not installed")

    def missing(self):
        return [e for e in EXTENSIONS if not self.installed(e["id"])]

    # -- loading -----------------------------------------------------------
    def load_all(self):
        for ext in EXTENSIONS:
            if self.installed(ext["id"]):
                self.load(ext["id"])

    def load(self, ext_id: str):
        if self.profile.isOffTheRecord():
            self.status[ext_id] = T("Restart to activate")
            self.changed.emit()
            return
        self.status[ext_id] = T("Loading\u2026")
        self.mgr.loadExtension(str(self.dir / ext_id))

    def _on_loaded(self, info):
        try:
            ext_id = Path(info.path()).name
            if info.isLoaded():
                self.mgr.setExtensionEnabled(info, True)
                self.status[ext_id] = TF("Active {version}", version=self.version(ext_id)).strip()
            else:
                self.status[ext_id] = TF("Could not load: {error}", error=info.error() or T("unknown error"))
        except Exception as exc:  # never let a bad extension take the browser down
            self.status["?"] = str(exc)
        self.changed.emit()

    # -- installing --------------------------------------------------------
    def _proxy(self):
        return route_proxy()

    def install(self, ext_id: str):
        if ext_id in self._replies:
            return
        if ROUTE["mode"] != "off" and ROUTE.get("error"):
            self.status[ext_id] = T("Fix the network route first")
            self.changed.emit()
            return
        full, _ua = resolve_identity(self.config)
        request = QNetworkRequest(QUrl(CRX_URL.format(ver=full, id=ext_id)))
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                             QNetworkRequest.RedirectPolicy.NoLessSafeRedirectPolicy)
        request.setTransferTimeout(45000)
        self.net.setProxy(self._proxy())  # same route as all other traffic; never direct when a route is on
        reply = self.net.get(request)
        self._replies[ext_id] = reply
        self.status.pop(ext_id, None)
        reply.finished.connect(lambda: self._downloaded(ext_id, reply))
        self.changed.emit()

    def _downloaded(self, ext_id: str, reply):
        self._replies.pop(ext_id, None)
        try:
            if reply.error() != QNetworkReply.NetworkError.NoError:
                raise ValueError(TF("Download failed: {error}", error=reply.errorString()))
            data = bytes(reply.readAll())
            if not data:
                raise ValueError(T("The store returned nothing (the extension may not be available for this browser version)"))
            self.dir.mkdir(parents=True, exist_ok=True)
            unpack_extension(crx_to_zip(data), self.dir / ext_id)
            self.load(ext_id)
        except ValueError as exc:
            self.status[ext_id] = str(exc)
        finally:
            reply.deleteLater()
        self.changed.emit()

    def remove(self, ext_id: str):
        shutil.rmtree(self.dir / ext_id, ignore_errors=True)
        self.status[ext_id] = T("Removed. Restart to unload it.")
        self.changed.emit()
