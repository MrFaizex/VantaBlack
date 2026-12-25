"""Split view (Alt+S), vertical tabs (Alt+V) and pure black on dark search pages."""
from PyQt6 import sip
from PyQt6.QtCore import QSize, Qt, QUrl
from PyQt6.QtGui import QColor, QKeySequence, QShortcut
from PyQt6.QtWebEngineCore import QWebEngineScript
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton, QSizePolicy, QSplitter,
    QVBoxLayout, QWidget,
)

from i18n import RAW_LABEL_SETTEXT, RAW_SET_TOOLTIP
from scripts import home_html
from theme import IconButton

# Red first: it is the default. Error messages have their own fixed red (UI["danger"]).
ACCENTS = [("#FF3B30", "Red"), ("#0A84FF", "Blue"), ("#30D158", "Green"), ("#BF5AF2", "Purple"),
           ("#FF9F0A", "Orange"), ("#F2F2F4", "White")]
RU = {
    "ACCENT COLOUR": "АКЦЕНТНЫЙ ЦВЕТ", "Red": "Красный", "Blue": "Синий", "Green": "Зелёный",
    "Purple": "Фиолетовый", "Orange": "Оранжевый", "White": "Белый", "Vertical tabs (Alt+V)": "Вертикальные вкладки (Alt+V)",
    "Pure black on search pages": "Чистый чёрный в поисковиках", "Address or search": "Адрес или запрос",
    "New tab": "Новая вкладка", "Close split view (Alt+S)": "Закрыть вторую половину (Alt+S)",
}
# Only repaints backgrounds that are ALREADY dark grey, so a light page is never touched.
BLACK_JS = r"""(()=>{
if(!/(^|\.)(google\.(com?\.)?[a-z]{2,3}|yandex\.(com\.)?[a-z]{2,3}|ya\.ru|duckduckgo\.com|bing\.com)$/.test(location.hostname))return;
const paint=e=>{const m=getComputedStyle(e).backgroundColor.match(/[\d.]+/g);
if(!m||(m[3]!==undefined&&+m[3]<0.9))return;const top=Math.max(+m[0],+m[1],+m[2]);
if(top>8&&top<=48)e.style.setProperty('background-color','#000','important')};
const tree=r=>{if(!r.isConnected)return;paint(r);r.querySelectorAll('*').forEach(paint)};
const queue=new Set();let waiting=false;
const later=n=>{queue.add(n);if(waiting)return;waiting=true;
setTimeout(()=>{waiting=false;const nodes=[...queue];queue.clear();nodes.forEach(tree)},120)};
const root=document.documentElement;
new MutationObserver(list=>{for(const m of list){
if(m.type==='attributes'){if(m.target===root||m.target===document.body)later(root)}
else m.addedNodes.forEach(n=>{if(n.nodeType===1)later(n)})}
}).observe(root,{childList:true,subtree:true,attributes:true,attributeFilter:['class','data-theme','dark']});
tree(root)})();"""


class TabRow(QWidget):
    """One line of the vertical tab list."""

    def __init__(self, win, tab):
        super().__init__()
        self.win, self.tab = win, tab
        button = tab.button
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 0, 4, 0)
        lay.setSpacing(6)
        if getattr(button, "isolated", False):
            mark = QLabel("\u25cf")
            mark.setObjectName("IsoMark")
            lay.addWidget(mark)
        pinned = getattr(button, "pinned", False)
        self.title = QLabel()
        self.title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.text = ("\u25c6  " if pinned else "") + button._full_title
        RAW_LABEL_SETTEXT(self.title, self.text)  # page titles must never be translated
        RAW_SET_TOOLTIP(self, button._full_title)
        lay.addWidget(self.title, 1)
        self.close_btn = IconButton("close", "Close tab", 12)
        self.close_btn.setObjectName("TabClose")
        self.close_btn.setVisible(not pinned)
        self.close_btn.clicked.connect(lambda: win.close_tab(tab))
        lay.addWidget(self.close_btn)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        width = max(8, self.title.width())
        RAW_LABEL_SETTEXT(self.title, self.title.fontMetrics().elidedText(
            self.text, Qt.TextElideMode.ElideRight, width))

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.MiddleButton:
            self.win.close_tab(self.tab)
        else:
            super().mousePressEvent(event)  # the list selects the row


class Design:
    SIDE_WIDTH = 220

    def __init__(self, win, T, page_class):
        self.win, self.T, self.page_class, self.side = win, T, page_class, None
        self.fullscreen = False
        self.black = None
        layout = win.stack.parentWidget().layout()

        self.sidebar = QFrame()
        self.sidebar.setObjectName("SideTabs")
        self.sidebar.setFixedWidth(self.SIDE_WIDTH)
        column = QVBoxLayout(self.sidebar)
        column.setContentsMargins(6, 6, 6, 6)
        column.setSpacing(6)
        new_tab = QPushButton("+  " + T("New tab"))
        new_tab.setObjectName("SideNew")
        new_tab.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        new_tab.clicked.connect(lambda: win.open_tab())
        column.addWidget(new_tab)
        self.list = QListWidget()
        self.list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.currentRowChanged.connect(self.pick)
        column.addWidget(self.list, 1)
        layout.insertWidget(0, self.sidebar)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(3)
        layout.insertWidget(layout.indexOf(win.stack), self.splitter, 1)
        self.splitter.addWidget(win.stack)

        win.tabs_changed.connect(self.sync)
        QShortcut(QKeySequence("Alt+S"), win).activated.connect(self.split)
        QShortcut(QKeySequence("Alt+V"), win).activated.connect(self.toggle_vertical)
        self.apply()

    # -- settings ----------------------------------------------------------------
    @property
    def vertical(self):
        return bool(self.win.config.get("vertical_tabs"))

    def apply(self):
        self.apply_black()
        self.sidebar.setVisible(self.vertical and not self.fullscreen)
        if self.vertical:
            self.sync()
        else:
            for tab in self.win.tabs:
                tab.button.show()
            if self.win.current:
                self.win.strip.move_highlight(self.win.current.button)
        if self.side is not None:
            self.side.view.page().apply_dark_policy()

    def apply_black(self):
        on = bool(self.win.config.get("black_search") and self.win.config.get("force_dark"))
        scripts = self.win.profile.scripts()
        for old in scripts.find("vb-black"):
            scripts.remove(old)
        if on:
            script = QWebEngineScript()
            script.setName("vb-black")
            script.setSourceCode(BLACK_JS)
            script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentReady)
            script.setWorldId(QWebEngineScript.ScriptWorldId.ApplicationWorld)
            scripts.insert(script)
        if self.black is not None and self.black != on and self.win.current:
            self.win.current.view.reload()
        self.black = on

    def set_fullscreen(self, on):
        self.fullscreen = on
        self.sidebar.setVisible(self.vertical and not on)
        if self.side is not None:
            self.side.setVisible(not on)

    # -- vertical tabs -------------------------------------------------------------
    def toggle_vertical(self):
        self.win.config.set("vertical_tabs", not self.vertical)
        self.apply()

    def sync(self):
        """Mirror the tabs into the side list; the top strip stays as the window's drag area."""
        if not self.vertical:
            return
        self.win.strip.highlight.hide()
        self.list.blockSignals(True)
        self.list.clear()
        for tab in self.win.tabs:
            tab.button.hide()
            row = TabRow(self.win, tab)
            item = QListWidgetItem()
            item.setSizeHint(QSize(0, 34))
            self.list.addItem(item)
            self.list.setItemWidget(item, row)
        if self.win.current in self.win.tabs:
            self.list.setCurrentRow(self.win.tabs.index(self.win.current))
        self.list.blockSignals(False)

    def pick(self, row):
        if 0 <= row < len(self.win.tabs):
            self.win.select_tab(self.win.tabs[row])

    # -- split view ------------------------------------------------------------------
    def split(self):
        if self.side is not None:
            self.close_split()
        else:
            self.open_split()

    def open_split(self):
        win = self.win
        side = QWidget()
        lay = QVBoxLayout(side)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        bar = QHBoxLayout()
        bar.setContentsMargins(6, 4, 6, 4)
        bar.setSpacing(4)
        view = QWebEngineView()
        # An isolated tab's address must not be opened with the everyday cookies.
        current = win.current.view.page().profile()
        profile = win.profile if current == win.profile else win.isolation.make_profile()
        page = self.page_class(profile, win, view)
        page.setBackgroundColor(QColor("#000000"))
        view.setPage(page)
        view.setZoomFactor(win._default_zoom())
        if profile is not win.profile:
            page.destroyed.connect(lambda *_, p=profile: p.deleteLater())
        page.credentialCaptured.connect(win._cred_captured)
        page.permissionRequested.connect(win.tools.ask)
        page.certificateError.connect(lambda error, p=page: win.privacy.certificate(p, error))
        page.fullScreenRequested.connect(lambda request: request.reject())

        for kind, tip, slot in (("back", "Back (Alt+Left)", view.back), ("forward", "Forward (Alt+Right)", view.forward),
                                ("reload", "Reload (F5)", view.reload)):
            button = IconButton(kind, tip)
            button.clicked.connect(lambda _=False, f=slot: f())
            bar.addWidget(button)
        address = QLineEdit()
        address.setPlaceholderText(self.T("Address or search"))
        bar.addWidget(address, 1)
        close = IconButton("close", "Close split view (Alt+S)", 14)
        close.clicked.connect(self.close_split)
        bar.addWidget(close)
        lay.addLayout(bar)
        lay.addWidget(view, 1)

        def go():
            url = win.resolve(address.text())
            if url is not None:
                view.setUrl(url)
                view.setFocus()

        address.returnPressed.connect(go)
        view.urlChanged.connect(
            lambda u: address.setText("" if u.scheme() in ("about", "data") else u.toString()))
        url = win.current.view.url()
        if url.scheme() in ("http", "https"):
            view.setUrl(url)
        else:
            view.setHtml(home_html(), QUrl("about:blank"))
        side.view, side.address = view, address
        self.side = side
        self.splitter.addWidget(side)
        half = max(1, self.splitter.width() // 2)
        self.splitter.setSizes([half, half])

    def close_split(self, *_, now=False):
        side, self.side = self.side, None
        if side is None:
            return
        side.hide()
        side.view.stop()
        if now:  # window teardown: pages must go before their profiles
            sip.delete(side)
        else:
            side.setParent(None)
            side.deleteLater()
