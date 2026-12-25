"""Turbo mode (Ctrl+E, toggle Ctrl+Shift+B): built-in extensions that work offline, plus an error log."""
import sys
import time
import traceback

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWebEngineCore import QWebEngineScript
from PyQt6.QtWidgets import QCheckBox, QDialog, QFileDialog, QPushButton, QVBoxLayout

SCRIPTS = {
    "video": ("Video speed: Shift+S slower, Shift+D faster", """
addEventListener('keydown',e=>{if(!e.shiftKey||e.ctrlKey||e.altKey||/INPUT|TEXTAREA/.test(e.target.tagName)||e.target.isContentEditable)return;
const d=e.code==='KeyD'?0.25:e.code==='KeyS'?-0.25:0;if(!d)return;
document.querySelectorAll('video').forEach(v=>v.playbackRate=Math.min(4,Math.max(0.25,v.playbackRate+d)));},true);"""),
    "copy": ("Allow copying and right click everywhere", """
['copy','cut','contextmenu','selectstart','dragstart'].forEach(n=>addEventListener(n,e=>e.stopImmediatePropagation(),true));
css('*{user-select:text!important}');"""),
    "cookies": ("Hide cookie banners", """
css('#onetrust-consent-sdk,#CybotCookiebotDialog,#didomi-host,.fc-consent-root,.qc-cmp2-container,.cc-window,#cookie-banner,.cookie-banner{display:none!important}html,body{overflow:auto!important}');"""),
    "youtube": ("YouTube focus: no Shorts, recommendations or comments", """
if(/(^|\\.)youtube\\.com$/.test(location.hostname))css('ytd-reel-shelf-renderer,ytd-rich-shelf-renderer[is-shorts],a[title="Shorts"],#related,ytd-comments{display:none!important}');"""),
    "night": ("Warm night light", """
const n=document.createElement('div');n.style.cssText='position:fixed;inset:0;pointer-events:none;z-index:2147483647;background:rgba(255,140,20,.18);mix-blend-mode:multiply';
document.documentElement.appendChild(n);"""),
}
READER = """(()=>{const score=e=>[...e.querySelectorAll(':scope>p')].reduce((n,p)=>n+p.innerText.length,0);
const best=document.querySelector('article')||[...document.querySelectorAll('main,section,div')].sort((a,b)=>score(b)-score(a))[0];
if(!best||best.innerText.length<200)return false;const c=best.cloneNode(true);
c.querySelectorAll('script,style,iframe,nav,aside,form,button').forEach(x=>x.remove());
document.head.querySelectorAll('style,link[rel=stylesheet]').forEach(x=>x.remove());
const s=document.createElement('style');s.textContent='body{background:#000!important;color:#d8d8dc;font:19px/1.7 Georgia,serif;max-width:700px;margin:40px auto;padding:0 20px}a{color:#8ab4f8}img,video{max-width:100%;height:auto}';
document.head.appendChild(s);document.body.replaceChildren(c);scrollTo(0,0);return true;})()"""
RU = {
    "Turbo mode": "Режим «Турбо»", "Turbo mode (Ctrl+E)": "Режим «Турбо» (Ctrl+E)",
    "Turn Turbo mode on": "Включить режим «Турбо»", "Reader mode": "Режим чтения", "Screenshot": "Снимок страницы",
    "Video speed: Shift+S slower, Shift+D faster": "Скорость видео: Shift+S медленнее, Shift+D быстрее",
    "Allow copying and right click everywhere": "Разрешить копирование и правый клик везде",
    "Hide cookie banners": "Скрывать окна о cookies",
    "YouTube focus: no Shorts, recommendations or comments": "Фокус на YouTube: без Shorts, рекомендаций и комментариев",
    "Warm night light": "Тёплый ночной свет", "Turbo mode on": "Режим «Турбо» включён",
    "Turbo mode off": "Режим «Турбо» выключен", "No article found on this page": "На этой странице не найдена статья",
}


def install_error_log(folder):
    def hook(kind, value, tb):
        try:
            with open(folder / "error.log", "a", encoding="utf-8") as log:
                log.write(time.strftime("\n%Y-%m-%d %H:%M:%S\n") + "".join(traceback.format_exception(kind, value, tb)))
        except OSError:
            pass
        sys.__excepthook__(kind, value, tb)

    sys.excepthook = hook


def bundle(keys):
    parts = ["const css=t=>{const s=document.createElement('style');s.textContent=t;document.documentElement.appendChild(s)};"]
    parts += ["try{" + SCRIPTS[k][1] + "}catch(e){}" for k in keys if k in SCRIPTS]
    return "(()=>{" + "\n".join(parts) + "})();"


class Turbo:
    def __init__(self, win, T):
        self.win, self.T = win, T
        button = QPushButton("\u26a1")
        button.setToolTip(T("Turbo mode (Ctrl+E)"))
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.clicked.connect(self.show)
        layout = win.omni.parentWidget().layout()
        layout.insertWidget(layout.indexOf(win.omni) + 1, button)
        QShortcut(QKeySequence("Ctrl+E"), win).activated.connect(self.show)
        QShortcut(QKeySequence("Ctrl+Shift+B"), win).activated.connect(self.toggle)
        self.apply(reload=False)

    def keys(self):
        return list(self.win.config.get("boost") or [])

    def apply(self, reload=True):
        scripts = self.win.profile.scripts()
        for old in scripts.find("vb-turbo"):
            scripts.remove(old)
        if self.win.config.get("boost_on") and self.keys():
            script = QWebEngineScript()
            script.setName("vb-turbo")
            script.setSourceCode(bundle(self.keys()))
            script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentReady)
            script.setWorldId(QWebEngineScript.ScriptWorldId.ApplicationWorld)
            scripts.insert(script)
        if reload and self.win.current:
            self.win.current.view.reload()

    def toggle(self):
        on = not self.win.config.get("boost_on")
        self.win.config.set("boost_on", on)
        self.apply()
        self.win.show_prompt(self.T("Turbo mode on" if on else "Turbo mode off"), self.T("OK"), lambda: None)

    def set_key(self, key, on):
        keys = [k for k in self.keys() if k != key] + ([key] if on else [])
        self.win.config.set("boost", keys)
        self.apply()

    def reader(self):
        if self.win.current:
            self.win.current.view.page().runJavaScript(
                READER, QWebEngineScript.ScriptWorldId.ApplicationWorld.value,
                lambda ok: ok or self.win.show_prompt(self.T("No article found on this page"), self.T("OK"), lambda: None))

    def screenshot(self):
        if not self.win.current:
            return
        picture = self.win.current.view.grab()
        path, _ = QFileDialog.getSaveFileName(self.win, self.T("Screenshot"), "page.png", "PNG (*.png)")
        if path:
            picture.save(path, "PNG")

    def show(self):
        dialog = QDialog(self.win)
        dialog.setWindowTitle(self.T("Turbo mode"))
        lay = QVBoxLayout(dialog)
        master = QCheckBox(self.T("Turn Turbo mode on"))
        master.setChecked(bool(self.win.config.get("boost_on")))
        master.toggled.connect(lambda on: (self.win.config.set("boost_on", on), self.apply()))
        lay.addWidget(master)
        for key, (label, _code) in SCRIPTS.items():
            box = QCheckBox("      " + self.T(label))
            box.setChecked(key in self.keys())
            box.toggled.connect(lambda on, k=key: self.set_key(k, on))
            lay.addWidget(box)
        for text, slot in (("Reader mode", self.reader), ("Screenshot", self.screenshot)):
            button = QPushButton(self.T(text))
            button.clicked.connect(lambda _=False, f=slot: (dialog.accept(), f()))
            lay.addWidget(button)
        dialog.exec()
