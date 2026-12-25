"""Palette, icons and the Qt style sheet."""
from __future__ import annotations

import re
from PyQt6.QtCore import QPointF, QRectF, QSize, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF
from PyQt6.QtWidgets import QToolButton
from pathlib import Path
from config import ASSETS


# --------------------------------------------------------------------------- #
# Constants
# --------------------------------------------------------------------------- #
BLACK = "#000000"
WHITE = "#FFFFFF"
# Layered dark palette (from the design references): near-black shell, lifted surfaces, hairlines.
UI = {
    "bg": "#0B0B0C", "surface": "#131315", "raised": "#1B1B1E", "hover": "#222226",
    "line": "#26262A", "line2": "#34343A", "text": "#F2F2F4", "muted": "#8D8D95",
    "dim": "#5C5C63", "accent": "#FF3B30", "danger": "#FF453A",
}


def make_icon(kind: str, color: str) -> QIcon:
    size = 64
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(color), 5)
    pen.setCapStyle(Qt.PenCapStyle.SquareCap)
    pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    P = QPointF
    if kind == "back":
        p.drawLine(P(50, 32), P(16, 32))
        p.drawPolyline(QPolygonF([P(30, 18), P(16, 32), P(30, 46)]))
    elif kind == "forward":
        p.drawLine(P(14, 32), P(48, 32))
        p.drawPolyline(QPolygonF([P(34, 18), P(48, 32), P(34, 46)]))
    elif kind == "reload":
        p.drawArc(QRectF(14, 14, 36, 36), 40 * 16, 280 * 16)
        p.drawPolyline(QPolygonF([P(46, 8), P(46, 22), P(60, 22)]))
    elif kind == "plus":
        p.drawLine(P(32, 14), P(32, 50))
        p.drawLine(P(14, 32), P(50, 32))
    elif kind == "close":
        p.drawLine(P(16, 16), P(48, 48))
        p.drawLine(P(48, 16), P(16, 48))
    elif kind == "win_min":
        p.drawLine(P(14, 34), P(50, 34))
    elif kind == "win_max":
        p.drawRect(QRectF(16, 16, 32, 32))
    elif kind == "win_restore":
        p.drawRect(QRectF(13, 25, 26, 26))
        p.drawPolyline(QPolygonF([P(25, 25), P(25, 13), P(51, 13), P(51, 39), P(39, 39)]))
    elif kind == "copy":
        p.drawRect(QRectF(20, 20, 28, 30))
        p.drawPolyline(QPolygonF([P(14, 40), P(14, 14), P(38, 14)]))
    elif kind == "eye":
        p.drawArc(QRectF(8, 18, 48, 28), 0, 180 * 16)
        p.drawArc(QRectF(8, 18, 48, 28), 180 * 16, 180 * 16)
        p.drawEllipse(QRectF(25, 25, 14, 14))
    elif kind == "eye_off":
        p.drawArc(QRectF(8, 18, 48, 28), 0, 180 * 16)
        p.drawArc(QRectF(8, 18, 48, 28), 180 * 16, 180 * 16)
        p.drawLine(P(12, 52), P(52, 12))
    elif kind == "trash":
        p.drawLine(P(14, 18), P(50, 18))
        p.drawPolyline(QPolygonF([P(24, 18), P(24, 10), P(40, 10), P(40, 18)]))
        p.drawPolyline(QPolygonF([P(18, 18), P(21, 54), P(43, 54), P(46, 18)]))
    elif kind == "dice":
        p.drawRoundedRect(QRectF(12, 12, 40, 40), 8, 8)
        p.setBrush(QColor(color))
        for cx, cy in ((24, 24), (40, 24), (32, 32), (24, 40), (40, 40)):
            p.drawEllipse(QRectF(cx - 2.5, cy - 2.5, 5, 5))
    elif kind == "upload":
        p.drawLine(P(32, 44), P(32, 12))
        p.drawPolyline(QPolygonF([P(20, 24), P(32, 12), P(44, 24)]))
        p.drawPolyline(QPolygonF([P(12, 40), P(12, 54), P(52, 54), P(52, 40)]))
    elif kind == "download":
        p.drawLine(P(32, 10), P(32, 42))
        p.drawPolyline(QPolygonF([P(20, 30), P(32, 42), P(44, 30)]))
        p.drawPolyline(QPolygonF([P(12, 40), P(12, 54), P(52, 54), P(52, 40)]))
    elif kind == "search":
        p.drawEllipse(QRectF(10, 10, 30, 30))
        p.drawLine(P(36, 36), P(54, 54))
    elif kind == "check":
        p.drawPolyline(QPolygonF([P(12, 34), P(26, 48), P(52, 16)]))
    elif kind == "key":
        p.drawEllipse(QRectF(10, 22, 20, 20))
        p.drawLine(P(30, 32), P(54, 32))
        p.drawLine(P(46, 32), P(46, 44))
        p.drawLine(P(54, 32), P(54, 40))
    elif kind == "shield":
        p.drawPolygon(QPolygonF([P(32, 8), P(52, 16), P(52, 34), P(32, 56), P(12, 34), P(12, 16)]))
    elif kind == "gear":
        import math
        p.drawEllipse(QRectF(21, 21, 22, 22))
        for k in range(8):
            a = math.radians(k * 45)
            p.drawLine(
                P(32 + 15 * math.cos(a), 32 + 15 * math.sin(a)),
                P(32 + 24 * math.cos(a), 32 + 24 * math.sin(a)),
            )
    p.end()
    return QIcon(pm)


class IconButton(QToolButton):
    def __init__(self, kind: str, tip: str = "", size: int = 18, inverted: bool = False):
        super().__init__()
        self.kind = kind
        self._white = make_icon(kind, UI["text"])
        self._black = make_icon(kind, UI["muted"])
        self._inverted = inverted
        self._apply(False)
        self.setIconSize(QSize(size, size))
        self.setToolTip(tip)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def _apply(self, hover: bool):
        # bright glyph on hover, softly dimmed at rest
        self.setIcon(self._white if (hover or self._inverted) else self._black)

    def set_inverted(self, inverted: bool):
        self._inverted = inverted
        self._apply(False)

    def enterEvent(self, event):
        if self.isEnabled():
            self._apply(True)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._apply(False)
        super().leaveEvent(event)

    def changeEvent(self, event):
        super().changeEvent(event)
        if not self.isEnabled():
            self._apply(False)


def make_arrow_png(path: Path):
    pm = QPixmap(12, 12)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QColor(UI["muted"]))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawPolygon(QPolygonF([QPointF(1.5, 3.5), QPointF(10.5, 3.5), QPointF(6, 8.5)]))
    p.end()
    pm.save(str(path))


def make_check_png(path: Path):
    pm = QPixmap(16, 16)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(BLACK), 2.2)
    pen.setCapStyle(Qt.PenCapStyle.SquareCap)
    pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
    p.setPen(pen)
    p.drawPolyline(QPolygonF([QPointF(3.5, 8.5), QPointF(6.8, 11.8), QPointF(12.5, 4.5)]))
    p.end()
    pm.save(str(path))


def style_app(app, config):
    accent = str(config.get("accent") or "")
    UI["accent"] = accent if re.fullmatch(r"#[0-9A-Fa-f]{6}", accent) else "#FF3B30"
    r = max(0, min(16, int(config.get("radius") or 0)))
    fs = max(10, min(20, int(config.get("ui_font_size") or 13)))
    app.setStyleSheet(build_qss(ASSETS["arrow"], ASSETS["check"], r, fs))


def build_qss(arrow_path: str, check_path: str, r: int, fs: int) -> str:
    return """
* { font-family: "Inter","Segoe UI Variable","Segoe UI","Helvetica Neue",Arial,sans-serif; font-size: %(fs)dpx;
    color: %(text)s; outline: 0; }
QMainWindow, QWidget#Root, QWidget#Chrome, QWidget#TabStrip, QWidget#Toolbar, QWidget#Body,
QDialog#Settings, QWidget#Page, QScrollArea { background: %(bg)s; }
QScrollArea { border: none; }
QToolTip { background: %(raised)s; color: %(text)s; border: 1px solid %(line2)s; padding: 5px 9px;
    border-radius: %(rs)dpx; }
QFrame#HLine { background: %(line)s; min-height: 1px; max-height: 1px; border: none; }
QFrame#Highlight { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 %(hover)s, stop:1 %(raised)s);
    border: 1px solid %(line2)s; border-radius: %(r)dpx; }
QLabel#Mark { background: %(bg)s; }
QDialog#Settings { border: 1px solid %(line2)s; }
QWidget#DialogBar { background: %(bg)s; }
QLabel#DialogTitle { color: %(muted)s; font-size: 12px; letter-spacing: 1px; background: transparent; }
QWidget#Root { border: 1px solid %(line)s; }
QWidget#Root[max="true"] { border: none; }
QToolButton#WinBtn, QToolButton#WinClose { background: transparent; border: none; border-radius: 0; padding: 0; }
QToolButton#WinBtn:hover { background: %(raised)s; border: none; }
QToolButton#WinBtn:pressed { background: %(hover)s; }
QToolButton#WinClose:hover { background: #E81123; border: none; }
QToolButton#WinClose:pressed { background: #B50D1B; border: none; }
QFrame#Tab { background: transparent; border: 1px solid transparent; border-radius: %(r)dpx; margin: 3px 2px; }
QFrame#Tab:hover { background: %(surface)s; border: 1px solid %(line)s; }
QFrame#Tab QLabel { background: transparent; color: %(muted)s; }
QFrame#Tab[active="true"] { background: transparent; border: 1px solid transparent; }
QFrame#Tab[active="true"] QLabel { color: %(text)s; }
QToolButton { background: transparent; border: 1px solid transparent; padding: 6px; border-radius: %(r)dpx; }
QToolButton:hover { background: %(raised)s; border: 1px solid %(line)s; }
QToolButton:pressed { background: %(hover)s; }
QToolButton:disabled { background: transparent; }
QToolButton#TabClose { background: transparent; border: none; padding: 3px; border-radius: %(rs)dpx; }
QToolButton#TabClose:hover { background: %(line2)s; }
QLabel#Count { color: %(muted)s; min-width: 28px; }
QLineEdit, QPlainTextEdit { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 %(surface)s, stop:1 #101012);
    border: 1px solid %(line)s; padding: 8px 12px; border-radius: %(r)dpx;
    selection-background-color: %(text)s; selection-color: %(bg)s; }
QLineEdit:hover, QPlainTextEdit:hover { border: 1px solid %(line2)s; }
QLineEdit:focus, QPlainTextEdit:focus { border: 1px solid %(accent)s; background: %(surface)s; }
QComboBox { background: %(surface)s; border: 1px solid %(line)s; padding: 8px 12px; min-width: 96px;
    border-radius: %(r)dpx; }
QComboBox:hover { background: %(raised)s; border: 1px solid %(line2)s; }
QComboBox::drop-down { border: none; width: 22px; }
QComboBox::down-arrow { image: url(%(arrow)s); width: 10px; height: 10px; }
QComboBox QAbstractItemView { background: %(raised)s; border: 1px solid %(line2)s; border-radius: %(rs)dpx;
    selection-background-color: %(hover)s; selection-color: %(text)s; padding: 4px; }
QPushButton { background: %(raised)s; border: 1px solid %(line)s; padding: 9px 16px; border-radius: %(r)dpx;
    font-weight: 500; }
QPushButton:hover { background: %(hover)s; border: 1px solid %(line2)s; }
QPushButton:pressed { background: %(surface)s; }
QPushButton:checked { background: %(text)s; color: %(bg)s; }
QPushButton:disabled { color: %(dim)s; }
QPushButton#Primary { background: %(text)s; color: %(bg)s; border: 1px solid %(text)s; }
QPushButton#Primary:hover { background: #FFFFFF; }
QPushButton#Route { padding: 6px 12px; font-size: 11px; min-width: 76px; border-radius: %(r)dpx; }
QPushButton#Route[state="on"] { background: %(text)s; color: %(bg)s; border: 1px solid %(text)s; }
QPushButton#Route[state="busy"] { border: 1px dashed %(muted)s; }
QPushButton#Route[state="error"] { color: %(danger)s; border: 1px solid %(danger)s; }
QProgressBar { background: transparent; border: none; min-height: 2px; max-height: 2px; }
QProgressBar::chunk { background: %(accent)s; }
QFrame#Prompt { background: %(raised)s; border: none; border-bottom: 1px solid %(line2)s; }
QFrame#Prompt QLabel { color: %(text)s; background: transparent; }
QFrame#Prompt QPushButton { background: %(text)s; color: %(bg)s; border: 1px solid %(text)s; padding: 6px 14px; }
QFrame#Prompt QPushButton:hover { background: #FFFFFF; }
QFrame#Panel { background: %(surface)s; border: none; border-left: 1px solid %(line)s; }
QFrame#Card { background: %(bg)s; border: 1px solid %(line)s; border-radius: %(r)dpx; }
QListWidget#VaultList { background: transparent; border: none; padding: 0; }
QListWidget#VaultList::item { padding: 0; margin: 0; border: none; background: transparent; }
QLabel#EmptyState { color: %(muted)s; font-size: 13px; }
QFrame#Panel QWidget#Page { background: %(surface)s; }
QFrame#Panel QScrollArea { background: %(surface)s; }
QLabel#PanelTitle { font-size: %(fl)dpx; font-weight: 600; }
QLabel#Field { color: %(muted)s; font-size: 11px; letter-spacing: 1px; }
QLabel#Status, QLabel#Hint { color: %(muted)s; font-size: 12px; }
QListWidget { background: %(surface)s; border: 1px solid %(line)s; border-radius: %(r)dpx; padding: 4px; }
QListWidget::item { padding: 9px 10px; border-radius: %(rs)dpx; }
QListWidget::item:hover { background: %(raised)s; }
QListWidget::item:selected { background: %(hover)s; color: %(text)s; }
QListWidget#Nav { background: %(bg)s; border: none; border-right: 1px solid %(line)s; border-radius: 0;
    padding: 14px 10px; }
QListWidget#Nav::item { padding: 11px 14px; margin: 1px 0; border-left: 3px solid transparent;
    color: %(muted)s; font-size: 12px; letter-spacing: 1px; }
QListWidget#Nav::item:hover { background: %(surface)s; color: %(text)s; }
QListWidget#Nav::item:selected { background: %(raised)s; color: %(text)s; border-left: 3px solid %(accent)s; }
QCheckBox { spacing: 10px; padding: 5px 0; }
QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid %(line2)s; background: %(surface)s;
    border-radius: %(rs)dpx; }
QCheckBox::indicator:hover { border: 1px solid %(muted)s; }
QCheckBox::indicator:checked { background: %(text)s; border: 1px solid %(text)s; image: url(%(check)s); }
QSlider { min-height: 22px; }
QSlider::groove:horizontal { height: 4px; background: %(line)s; border-radius: 2px; }
QSlider::sub-page:horizontal { background: %(accent)s; border-radius: 2px; }
QSlider::handle:horizontal { background: %(text)s; width: 14px; height: 14px; margin: -5px 0;
    border-radius: %(rh)dpx; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: %(line2)s; min-height: 28px; border-radius: 3px; }
QScrollBar::handle:vertical:hover { background: %(dim)s; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QScrollBar::handle:horizontal { background: %(line2)s; min-width: 28px; border-radius: 3px; }
QScrollBar::handle:horizontal:hover { background: %(dim)s; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QMessageBox, QFileDialog, QDialog { background: %(bg)s; }
QFrame#SideTabs { background: %(surface)s; border: none; border-right: 1px solid %(line)s; }
QFrame#SideTabs QListWidget { background: transparent; border: none; padding: 0; }
QFrame#SideTabs QListWidget::item { padding: 0; margin: 1px 0; min-height: 32px;
    border-left: 3px solid transparent; }
QFrame#SideTabs QListWidget::item:selected { background: %(hover)s; border-left: 3px solid %(accent)s; }
QFrame#SideTabs QListWidget QWidget, QFrame#SideTabs QListWidget QLabel { background: transparent; }
QPushButton#SideNew { text-align: left; padding: 7px 12px; }
QLabel#IsoMark { color: %(accent)s; background: transparent; font-size: 9px; }
QSplitter::handle { background: %(line2)s; }
QSplitter::handle:hover { background: %(accent)s; }
""" % {"arrow": arrow_path, "check": check_path, "r": r, "rs": min(r, 6), "rh": min(r, 7), "fs": fs,
       "fl": fs + 3, **UI}
