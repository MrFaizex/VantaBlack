"""EasyList / EasyPrivacy domain rules and anti-fingerprinting."""
import re
import secrets

from PyQt6.QtCore import QObject, QUrl, pyqtSignal
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PyQt6.QtWebEngineCore import QWebEngineScript
from PyQt6.QtWidgets import QLabel, QPushButton

LISTS = {
    "easylist.txt": "https://easylist.to/easylist/easylist.txt",
    "easyprivacy.txt": "https://easylist.to/easylist/easyprivacy.txt",
}
RULE = re.compile(r"^(@@)?\|\|([a-z0-9.-]+\.[a-z0-9-]+)\^(\$third-party)?$")
RU = {
    "Protect against fingerprinting (canvas, WebGL, hardware)": "Защита от отпечатка браузера (Canvas, WebGL, железо)",
    "UPDATE EASYLIST / EASYPRIVACY": "ОБНОВИТЬ EASYLIST / EASYPRIVACY",
    "List rules loaded: {n}": "Правил из списков загружено: {n}", "Downloading…": "Загрузка…",
    "Download failed: {error}": "Не удалось скачать: {error}",
}
# Noise is fixed for one session, so pages see a stable but different value after each start.
FINGERPRINT = """(()=>{const seed=__SEED__;
const def=(o,k,v)=>{try{Object.defineProperty(o,k,{get:()=>v,configurable:true})}catch(e){}};
def(Navigator.prototype,'hardwareConcurrency',8);def(Navigator.prototype,'deviceMemory',8);
const read=CanvasRenderingContext2D.prototype.getImageData;
const noise=d=>{for(let i=seed%97*4;i<d.data.length;i+=388)d.data[i]^=1;return d};
CanvasRenderingContext2D.prototype.getImageData=function(...a){return noise(read.apply(this,a))};
const copy=c=>{if(!c.width||!c.height)return c;const t=document.createElement('canvas');t.width=c.width;t.height=c.height;
const x=t.getContext('2d');x.drawImage(c,0,0);x.putImageData(noise(read.call(x,0,0,t.width,t.height)),0,0);return t};
for(const n of ['toDataURL','toBlob']){const f=HTMLCanvasElement.prototype[n];
HTMLCanvasElement.prototype[n]=function(...a){return f.apply(copy(this),a)}}
for(const G of [window.WebGLRenderingContext,window.WebGL2RenderingContext]){if(!G)continue;const f=G.prototype.getParameter;
G.prototype.getParameter=function(p){return p===37445?'Google Inc. (Intel)':p===37446?'ANGLE (Intel, Intel(R) UHD Graphics Direct3D11)':f.call(this,p)}}
})();"""


def parse(text):
    """Only whole-domain rules are used: (block, block when third-party, exceptions)."""
    block, third, allow = set(), set(), set()
    for line in text.splitlines():
        match = RULE.match(line.strip())
        if match:
            exception, domain, party = match.groups()
            (allow if exception else third if party else block).add(domain)
    return block, third, allow


def within(host, domains):
    parts = host.split(".")
    return any(".".join(parts[i:]) in domains for i in range(len(parts) - 1))


class Shields(QObject):
    changed = pyqtSignal(str)

    def __init__(self, win, T, folder, proxy):
        super().__init__(win)
        self.win, self.T, self.folder, self.proxy = win, T, folder / "lists", proxy
        self.net = QNetworkAccessManager(self)
        self.block, self.third, self.allow = set(), set(), set()
        self.load()
        win.interceptor.listed = self.listed
        self.apply_fingerprint()

    def load(self):
        texts = []
        for name in LISTS:
            try:
                texts.append((self.folder / name).read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError):
                pass
        self.block, self.third, self.allow = parse("\n".join(texts))

    def count(self):
        return len(self.block) + len(self.third)

    def listed(self, host, first):
        if within(host, self.allow):
            return False
        third = first.split(".")[-2:] != host.split(".")[-2:]
        return within(host, self.block) or (third and within(host, self.third))

    def update(self):
        self.net.setProxy(self.proxy())
        for name, url in LISTS.items():
            request = QNetworkRequest(QUrl(url))
            request.setTransferTimeout(45000)
            reply = self.net.get(request)
            reply.finished.connect(lambda r=reply, n=name: self.received(r, n))
        self.changed.emit(self.T("Downloading\u2026"))

    def received(self, reply, name):
        reply.deleteLater()
        if reply.error() != QNetworkReply.NetworkError.NoError:
            self.changed.emit(self.T("Download failed: {error}").format(error=reply.errorString()))
            return
        data = bytes(reply.readAll())
        if data.startswith(b"[Adblock"):  # never replace a good list with an error page
            self.folder.mkdir(parents=True, exist_ok=True)
            (self.folder / name).write_bytes(data)
            self.load()
        self.changed.emit(self.T("List rules loaded: {n}").format(n=self.count()))

    def apply_fingerprint(self):
        scripts = self.win.profile.scripts()
        for old in scripts.find("vb-antifp"):
            scripts.remove(old)
        if self.win.config.get("antifp"):
            script = QWebEngineScript()
            script.setName("vb-antifp")
            script.setSourceCode(FINGERPRINT.replace("__SEED__", str(secrets.randbelow(10 ** 6))))
            script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
            script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
            script.setRunsOnSubFrames(True)
            scripts.insert(script)

    def build(self, dialog, lay):
        """Controls for the Privacy page of the settings window."""
        dialog._check(lay, "antifp", "Protect against fingerprinting (canvas, WebGL, hardware)")
        status = QLabel(self.T("List rules loaded: {n}").format(n=self.count()))
        status.setObjectName("Hint")
        button = QPushButton(self.T("UPDATE EASYLIST / EASYPRIVACY"))
        button.clicked.connect(self.update)
        self.changed.connect(status.setText)
        lay.addWidget(button)
        lay.addWidget(status)
