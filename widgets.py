"""Window chrome: tabs, title bar and animations."""
from __future__ import annotations

import sys
from PyQt6.QtCore import QEasingCurve, QEvent, QObject, QPropertyAnimation, QRectF, QTimer, Qt, pyqtProperty, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QFont, QPainter, QPixmap, QRadialGradient
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QSizePolicy, QWidget
from boot import BASE_DIR
from config import ANIM, TAB, dur
from i18n import RAW_LABEL_SETTEXT, RAW_SET_TOOLTIP, T
from theme import IconButton, UI, make_icon


# --------------------------------------------------------------------------- #
# Tab strip with sliding highlight
# --------------------------------------------------------------------------- #
class TabButton(QFrame):
    clicked = pyqtSignal()
    closeRequested = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setObjectName("Tab")
        self.setProperty("active", False)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 0, 4, 0)
        lay.setSpacing(6)
        self.label = QLabel(T("New Tab"))
        self.label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.close_btn = IconButton("close", "Close tab", 12)
        self.close_btn.setObjectName("TabClose")
        self.close_btn.setProperty("onWhite", False)
        self.close_btn.clicked.connect(self.closeRequested.emit)
        lay.addWidget(self.label, 1)
        lay.addWidget(self.close_btn)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(0)
        self.setMaximumWidth(0)
        self.setFixedHeight(34)
        self._full_title = T("New Tab")

    def set_title(self, title: str):
        self._full_title = title or T("New Tab")
        RAW_SET_TOOLTIP(self, self._full_title)
        self._elide()

    def _elide(self):
        width = max(8, self.width() - 60)
        RAW_LABEL_SETTEXT(
            self.label,
            self.label.fontMetrics().elidedText(self._full_title, Qt.TextElideMode.ElideRight, width)
        )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._elide()

    def set_active(self, active: bool):
        self.setProperty("active", active)
        self.close_btn.setProperty("onWhite", active)
        self.close_btn.set_inverted(active)  # brighter close glyph on the active tab
        for widget in (self, self.label, self.close_btn):
            widget.style().unpolish(widget)
            widget.style().polish(widget)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        elif event.button() == Qt.MouseButton.MiddleButton:
            self.closeRequested.emit()
        super().mousePressEvent(event)


class DragFilter(QObject):
    """Press-and-drag moves the window; double-click maximises it. Applied to title-bar areas."""

    def __init__(self, widget, window, only_empty=False):
        super().__init__(widget)
        self.window_ref = window
        self.only_empty = only_empty
        widget.installEventFilter(self)

    def eventFilter(self, obj, event):
        t = event.type()
        if t not in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick):
            return False
        if event.button() != Qt.MouseButton.LeftButton:
            return False
        if self.only_empty:
            child = obj.childAt(event.position().toPoint())
            if child is not None and child.objectName() != "Highlight":
                return False
        win = self.window_ref
        if t == QEvent.Type.MouseButtonDblClick:
            if hasattr(win, "toggle_maximize"):
                win.toggle_maximize()
            return True
        handle = win.windowHandle()
        if handle is not None and not win.isMaximized():
            handle.startSystemMove()
            return True
        return False


class EdgeResizer(QObject):
    """Resize a frameless window from its edges (application-wide filter, so child widgets don't block it)."""
    MARGIN = 6
    CURSORS = {
        Qt.Edge.LeftEdge: Qt.CursorShape.SizeHorCursor, Qt.Edge.RightEdge: Qt.CursorShape.SizeHorCursor,
        Qt.Edge.TopEdge: Qt.CursorShape.SizeVerCursor, Qt.Edge.BottomEdge: Qt.CursorShape.SizeVerCursor,
        Qt.Edge.LeftEdge | Qt.Edge.TopEdge: Qt.CursorShape.SizeFDiagCursor,
        Qt.Edge.RightEdge | Qt.Edge.BottomEdge: Qt.CursorShape.SizeFDiagCursor,
        Qt.Edge.RightEdge | Qt.Edge.TopEdge: Qt.CursorShape.SizeBDiagCursor,
        Qt.Edge.LeftEdge | Qt.Edge.BottomEdge: Qt.CursorShape.SizeBDiagCursor,
    }

    def __init__(self, window):
        super().__init__(window)
        self.win = window
        self._shown = None
        QApplication.instance().installEventFilter(self)

    def edges_at(self, gpos):
        w = self.win
        edges = Qt.Edge(0)
        if w.isMaximized() or w.isFullScreen() or not w.isVisible():
            return edges
        g = w.frameGeometry()
        if not g.contains(gpos):
            return edges
        m = self.MARGIN
        if gpos.x() - g.left() < m:
            edges |= Qt.Edge.LeftEdge
        elif g.right() - gpos.x() < m:
            edges |= Qt.Edge.RightEdge
        if gpos.y() - g.top() < m:
            edges |= Qt.Edge.TopEdge
        elif g.bottom() - gpos.y() < m:
            edges |= Qt.Edge.BottomEdge
        return edges

    def _set_cursor(self, edges):
        key = int(edges.value) if edges else 0
        if key == self._shown:
            return
        if self._shown:
            QApplication.restoreOverrideCursor()
        self._shown = key or None
        if key:
            QApplication.setOverrideCursor(self.CURSORS.get(edges, Qt.CursorShape.ArrowCursor))

    def eventFilter(self, obj, event):
        t = event.type()
        if t not in (QEvent.Type.MouseMove, QEvent.Type.MouseButtonPress):
            return False
        if not isinstance(obj, QWidget) or obj.window() is not self.win:
            return False
        if t == QEvent.Type.MouseMove:
            if event.buttons() == Qt.MouseButton.NoButton:
                self._set_cursor(self.edges_at(event.globalPosition().toPoint()))
            return False
        if event.button() == Qt.MouseButton.LeftButton:
            edges = self.edges_at(event.globalPosition().toPoint())
            handle = self.win.windowHandle()
            if edges and handle is not None:
                self._set_cursor(Qt.Edge(0))
                handle.startSystemResize(edges)
                return True
        return False


class WindowControls(QWidget):
    """Minimise / maximise-restore / close for the custom title bar."""

    def __init__(self, window):
        super().__init__()
        self.win = window
        self.setObjectName("WinControls")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.min_btn = IconButton("win_min", T("Minimize"), 12)
        self.max_btn = IconButton("win_max", T("Maximize"), 12)
        self.close_btn = IconButton("close", T("Close"), 12)
        for btn, name in ((self.min_btn, "WinBtn"), (self.max_btn, "WinBtn"), (self.close_btn, "WinClose")):
            btn.setObjectName(name)
            btn.setFixedSize(46, 34)
            lay.addWidget(btn)
        self.min_btn.clicked.connect(window.showMinimized)
        self.max_btn.clicked.connect(window.toggle_maximize)
        self.close_btn.clicked.connect(window.close)

    def sync(self):
        maximized = self.win.isMaximized()
        self.max_btn.kind = "win_restore" if maximized else "win_max"
        self.max_btn._white = make_icon(self.max_btn.kind, UI["text"])
        self.max_btn._black = make_icon(self.max_btn.kind, UI["muted"])
        self.max_btn._apply(False)
        RAW_SET_TOOLTIP(self.max_btn, T("Restore") if maximized else T("Maximize"))


def apply_native_frame(window, maximized=False):
    """Windows only: rounded corners and a drop shadow for the frameless window (best effort)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import byref, c_int, windll, wintypes
        hwnd = wintypes.HWND(int(window.winId()))
        windll.dwmapi.DwmSetWindowAttribute(hwnd, 33, byref(c_int(1 if maximized else 2)), 4)  # square when maximised

        class MARGINS(ctypes.Structure):
            _fields_ = [("l", c_int), ("r", c_int), ("t", c_int), ("b", c_int)]

        windll.dwmapi.DwmExtendFrameIntoClientArea(hwnd, byref(MARGINS(*([0 if maximized else 1] * 4))))  # shadow
    except Exception:
        pass


class StartupOverlay(QWidget):
    """Black intro screen: logo grows in with a soft glow, then dissolves into the interface."""
    fading = pyqtSignal()
    finished = pyqtSignal()

    def __init__(self, parent):
        super().__init__(parent)
        self._p = 0.0
        self._fade = 1.0
        self._skipping = False
        self._logo = QPixmap(str(BASE_DIR / "logo_mark.png"))
        self._anims = []
        parent.installEventFilter(self)
        self.setGeometry(parent.rect())
        self.raise_()
        self.show()

    def eventFilter(self, obj, event):
        if obj is self.parent() and event.type() == QEvent.Type.Resize:
            self.setGeometry(self.parent().rect())
        return False

    def _get_p(self):
        return self._p

    def _set_p(self, value):
        self._p = value
        self.update()

    def _get_f(self):
        return self._fade

    def _set_f(self, value):
        self._fade = value
        self.update()

    progress = pyqtProperty(float, _get_p, _set_p)
    fade = pyqtProperty(float, _get_f, _set_f)

    def run(self):
        anim = QPropertyAnimation(self, b"progress", self)
        anim.setDuration(dur(1150))
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.Linear)
        anim.finished.connect(lambda: QTimer.singleShot(dur(120), self._fade_out))
        anim.start()
        self._anims.append(anim)

    def _fade_out(self):
        if self._fade < 1.0:
            return
        self.fading.emit()
        anim = QPropertyAnimation(self, b"fade", self)
        anim.setDuration(dur(260 if self._skipping else 520))
        anim.setStartValue(1.0)
        anim.setEndValue(0.0)
        anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
        anim.finished.connect(self._done)
        anim.start()
        self._anims.append(anim)

    def _done(self):
        self.hide()
        self.finished.emit()
        self.deleteLater()

    def mousePressEvent(self, event):  # a click skips the intro
        if self._fade >= 1.0 and not self._skipping:
            self._skipping = True
            for a in self._anims:
                a.stop()
            self._p = 1.0
            self._fade_out()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setOpacity(self._fade)
        p.fillRect(self.rect(), QColor("#000000"))

        def ease(x):
            x = max(0.0, min(1.0, x))
            return 1 - (1 - x) ** 3

        t = self._p
        cx, cy = self.width() / 2, self.height() / 2 - 24
        a_logo = ease(t * 1.7)
        scale = 0.78 + 0.22 * ease(t * 1.4)
        glow = QRadialGradient(cx, cy, 330 * (0.8 + 0.2 * a_logo))
        glow.setColorAt(0.0, QColor(255, 255, 255, int(40 * a_logo)))
        glow.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillRect(self.rect(), QBrush(glow))
        size = 150 * scale
        if not self._logo.isNull():
            p.setOpacity(self._fade * a_logo)
            p.drawPixmap(
                QRectF(cx - size / 2, cy - size / 2, size, size).toRect(),
                self._logo,
            )
        a_text = ease((t - 0.30) / 0.45)
        font = QFont(self.font())
        font.setPixelSize(20)
        font.setWeight(QFont.Weight.Light)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 11)
        p.setFont(font)
        p.setPen(QColor(UI["text"]))
        p.setOpacity(self._fade * a_text)
        top = cy + size / 2 + 22 + (1 - a_text) * 10
        p.drawText(QRectF(5.5, top, self.width(), 34), Qt.AlignmentFlag.AlignHCenter, "VANTABLACK")
        # progress hairline
        line_w = 160
        y = top + 54
        p.setOpacity(self._fade * ease((t - 0.2) / 0.3))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 28))
        p.drawRoundedRect(QRectF(cx - line_w / 2, y, line_w, 2), 1, 1)
        p.setBrush(QColor(255, 255, 255, 220))
        p.drawRoundedRect(QRectF(cx - line_w / 2, y, line_w * ease(t), 2), 1, 1)
        p.end()


class FadeVeil(QWidget):
    """A black sheet that dissolves over the page area: a soft cross-fade when switching tabs."""

    def __init__(self, parent):
        super().__init__(parent)
        self._a = 0.0
        self._anim = None
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        parent.installEventFilter(self)
        self.hide()

    def eventFilter(self, obj, event):
        if obj is self.parent() and event.type() == QEvent.Type.Resize:
            self.setGeometry(self.parent().rect())
        return False

    def _get(self):
        return self._a

    def _set(self, value):
        self._a = value
        self.update()

    alpha = pyqtProperty(float, _get, _set)

    def flash(self, ms=220, start=0.9):
        if not ANIM["on"]:
            return
        self.setGeometry(self.parent().rect())
        self.raise_()
        self.show()
        if self._anim is not None:
            self._anim.stop()
        anim = QPropertyAnimation(self, b"alpha", self)
        anim.setDuration(dur(ms))
        anim.setStartValue(start)
        anim.setEndValue(0.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.finished.connect(self.hide)
        anim.start()
        self._anim = anim

    def paintEvent(self, _event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(0, 0, 0, int(255 * self._a)))
        p.end()


class TabStrip(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("TabStrip")
        self.setFixedHeight(34)
        self.lay = QHBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(0)
        self.highlight = QFrame(self)
        self.highlight.setObjectName("Highlight")
        self.highlight.lower()
        self.highlight.hide()
        self.add_btn = IconButton("plus", "New tab (Ctrl+T)", 16)
        self.add_btn.setFixedSize(34, 34)
        self.lay.addWidget(self.add_btn)
        self.lay.addStretch(1)
        self.active_button = None
        self._anim = None

    def add_tab(self, btn: TabButton):
        btn.setParent(self)
        self.lay.insertWidget(self.lay.count() - 2, btn, 100)
        btn.show()
        anim = QPropertyAnimation(btn, b"maximumWidth", self)
        anim.setDuration(dur(240))
        anim.setStartValue(0)
        anim.setEndValue(TAB["max"])
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.valueChanged.connect(lambda _v: self.snap())
        anim.start()
        btn._open_anim = anim

    def remove_tab(self, btn: TabButton, done):
        anim = QPropertyAnimation(btn, b"maximumWidth", self)
        anim.setDuration(dur(200))
        anim.setStartValue(max(btn.width(), 1))
        anim.setEndValue(0)
        anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
        anim.valueChanged.connect(lambda _v: self.snap())

        def finished():
            self.lay.removeWidget(btn)
            btn.hide()
            btn.deleteLater()
            self.snap()
            done()

        anim.finished.connect(finished)
        anim.start()
        btn._close_anim = anim

    def move_highlight(self, btn: TabButton):
        self.active_button = btn
        self.lay.activate()
        target = btn.geometry().adjusted(2, 3, -2, -3)
        if not self.highlight.isVisible():
            self.highlight.setGeometry(target)
            self.highlight.show()
            self.highlight.lower()
            return
        if self._anim is not None:
            self._anim.stop()
        anim = QPropertyAnimation(self.highlight, b"geometry", self)
        anim.setDuration(dur(240))
        anim.setStartValue(self.highlight.geometry())
        anim.setEndValue(target)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.start()
        self._anim = anim

    def snap(self):
        if self.active_button is None:
            return
        if self._anim is not None and self._anim.state() == QPropertyAnimation.State.Running:
            self._anim.stop()
        self.lay.activate()
        self.highlight.setGeometry(self.active_button.geometry().adjusted(2, 3, -2, -3))
        self.highlight.lower()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.snap()


class Tab:
    def __init__(self, button: TabButton, view: QWebEngineView):
        self.button = button
        self.view = view
        self.closing = False
        self.loading = False
