"""Password manager panel."""
from __future__ import annotations

import csv
import hashlib
import re
import secrets
import string
import zlib
from PyQt6.QtCore import QEasingCurve, QObject, QParallelAnimationGroup, QPoint, QPropertyAnimation, QRectF, QSize, QTimer, QUrl, QVariantAnimation, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PyQt6.QtWidgets import QApplication, QCheckBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QSlider, QStyle, QStyledItemDelegate, QVBoxLayout, QWidget
from config import ANIM, dur
from i18n import T, TF
from network import route_proxy
from storage import PasswordVault, password_strength
from theme import IconButton, UI, make_icon


STRENGTH_COLORS = ("#FF453A", "#FF9F0A", "#A3D977", "#30D158")
STRENGTH_LABELS = ("WEAK", "FAIR", "GOOD", "STRONG")


class StrengthBar(QWidget):
    def __init__(self):
        super().__init__()
        self.level = -1
        self.setFixedHeight(5)

    def set_level(self, level: int):
        self.level = level
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        gap = 4
        w = (self.width() - gap * 3) / 4
        for i in range(4):
            p.setBrush(QColor(STRENGTH_COLORS[self.level] if i <= self.level else UI["line"]))
            p.drawRoundedRect(QRectF(i * (w + gap), 0, w, self.height()), 2.5, 2.5)
        p.end()


class EntryDelegate(QStyledItemDelegate):
    SITE, USER, HERE, LEVEL = (Qt.ItemDataRole.UserRole + n for n in (1, 2, 3, 4))

    def sizeHint(self, option, index):
        return QSize(option.rect.width(), 58)

    def paint(self, painter, option, index):
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(option.rect).adjusted(2, 2, -2, -2)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        if hovered or selected:
            painter.setBrush(QColor(UI["raised"]))
            painter.setPen(QPen(QColor(UI["line"])))
            painter.drawRoundedRect(r, 10, 10)
        site = index.data(self.SITE) or ""
        user = index.data(self.USER) or ""
        hue = zlib.crc32(site.encode("utf-8")) % 360
        circle = QRectF(r.left() + 10, r.center().y() - 17, 34, 34)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor.fromHslF(hue / 360.0, 0.5, 0.68))
        painter.drawEllipse(circle)
        font = QFont(option.font)
        font.setPixelSize(15)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor("#0B0B0C"))
        painter.drawText(circle, Qt.AlignmentFlag.AlignCenter, (site[:1] or "?").upper())
        left = int(circle.right() + 12)
        right = int(r.right() - 34)
        font.setPixelSize(13)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor(UI["text"]))
        fm = painter.fontMetrics()
        painter.drawText(left, int(r.top() + 22), fm.elidedText(site, Qt.TextElideMode.ElideRight, right - left))
        font.setPixelSize(11)
        font.setWeight(QFont.Weight.Normal)
        painter.setFont(font)
        painter.setPen(QColor(UI["muted"]))
        fm = painter.fontMetrics()
        painter.drawText(left, int(r.top() + 40),
                         fm.elidedText(user or T("(no username)"), Qt.TextElideMode.ElideRight, right - left))
        level = index.data(self.LEVEL)
        if level is not None and level >= 0:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(STRENGTH_COLORS[level]))
            painter.drawEllipse(QRectF(r.right() - 22, r.center().y() - 4, 8, 8))
        if index.data(self.HERE):
            font.setPixelSize(9)
            font.setWeight(QFont.Weight.DemiBold)
            font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1)
            painter.setFont(font)
            tag = T("THIS SITE")
            tw = painter.fontMetrics().horizontalAdvance(tag) + 12
            tag_rect = QRectF(r.right() - 34 - tw, r.top() + 8, tw, 14)
            painter.setPen(QPen(QColor(UI["line2"])))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(tag_rect, 7, 7)
            painter.setPen(QColor(UI["text"]))
            painter.drawText(tag_rect, Qt.AlignmentFlag.AlignCenter, tag)
        painter.restore()


class SlideStack(QWidget):
    """Pages that slide horizontally (list <-> edit)."""

    def __init__(self):
        super().__init__()
        self.pages: list = []
        self.index = 0
        self._group = None

    def add(self, page: QWidget):
        page.setParent(self)
        self.pages.append(page)
        page.setVisible(len(self.pages) == 1)
        self._layout()

    def _layout(self):
        for i, page in enumerate(self.pages):
            if self._group is None:
                page.setGeometry((i - self.index) * self.width(), 0, self.width(), self.height())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._layout()

    def go(self, new_index: int):
        if new_index == self.index or not (0 <= new_index < len(self.pages)):
            return
        old, new = self.pages[self.index], self.pages[new_index]
        width = self.width()
        direction = 1 if new_index > self.index else -1
        self.index = new_index
        if not ANIM["on"]:
            old.hide()
            new.setGeometry(0, 0, width, self.height())
            new.show()
            return
        new.setGeometry(direction * width, 0, width, self.height())
        new.show()
        new.raise_()
        group = QParallelAnimationGroup(self)
        for page, start, end in ((old, 0, -direction * width), (new, direction * width, 0)):
            anim = QPropertyAnimation(page, b"pos", self)
            anim.setDuration(dur(300))
            anim.setStartValue(QPoint(start, 0))
            anim.setEndValue(QPoint(end, 0))
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            group.addAnimation(anim)

        def finished():
            old.hide()
            self._group = None
            self._layout()

        group.finished.connect(finished)
        self._group = group
        group.start()


class LeakChecker(QObject):
    """Have-I-Been-Pwned range lookup: only the first 5 hex chars of the SHA-1 leave the device."""
    done = pyqtSignal(int, str)  # leak count (0 = none known), error text

    def __init__(self, parent=None):
        super().__init__(parent)
        self.net = QNetworkAccessManager(self)
        self._reply = None

    def check(self, password: str):
        sha = hashlib.sha1(password.encode("utf-8")).hexdigest().upper()
        prefix, suffix = sha[:5], sha[5:]
        request = QNetworkRequest(QUrl(f"https://api.pwnedpasswords.com/range/{prefix}"))
        request.setRawHeader(b"Add-Padding", b"true")
        request.setTransferTimeout(20000)
        self.net.setProxy(route_proxy())
        reply = self.net.get(request)
        self._reply = reply

        def finished():
            try:
                if reply.error() != QNetworkReply.NetworkError.NoError:
                    self.done.emit(0, reply.errorString())
                    return
                count = 0
                for line in bytes(reply.readAll()).decode("utf-8", "replace").splitlines():
                    tail, _, number = line.partition(":")
                    if tail.strip().upper() == suffix:
                        count = int(number.strip() or 0)
                        break
                self.done.emit(count, "")
            finally:
                reply.deleteLater()

        reply.finished.connect(finished)


class VaultPanel(QFrame):
    autofillRequested = pyqtSignal(dict)
    wipeRequested = pyqtSignal()
    closeRequested = pyqtSignal()
    WIDTH = 380

    def __init__(self, vault: PasswordVault, current_host):
        super().__init__()
        self.setObjectName("Panel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.vault = vault
        self.current_host = current_host
        self.selected_id = None
        self._status_anims: dict = {}
        self.leaks = LeakChecker(self)
        self.leaks.done.connect(self._leak_result)
        self.setMinimumWidth(0)
        self.setMaximumWidth(0)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.slides = SlideStack()
        self.slides.setFixedWidth(self.WIDTH)
        outer.addWidget(self.slides, 0, Qt.AlignmentFlag.AlignLeft)
        self.slides.add(self._build_list_page())
        self.slides.add(self._build_edit_page())
        self.refresh()

    # -- list page -------------------------------------------------------------
    def _build_list_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)
        head = QHBoxLayout()
        title = QLabel("VAULT")
        title.setObjectName("PanelTitle")
        self.count_label = QLabel("")
        self.count_label.setObjectName("Count")
        close = IconButton("close", "Close", 14)
        close.clicked.connect(self.closeRequested.emit)
        head.addWidget(title)
        head.addWidget(self.count_label)
        head.addStretch(1)
        head.addWidget(close)
        lay.addLayout(head)

        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Search logins")
        self.filter.textChanged.connect(self.refresh)
        lay.addWidget(self.filter)

        self.list = QListWidget()
        self.list.setObjectName("VaultList")
        self.list.setMouseTracking(True)
        self.list.setItemDelegate(EntryDelegate(self.list))
        self.list.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.list.itemClicked.connect(self._open_item)
        lay.addWidget(self.list, 1)

        self.empty = QLabel("No saved logins yet")
        self.empty.setObjectName("EmptyState")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setWordWrap(True)
        lay.addWidget(self.empty, 1)

        row = QHBoxLayout()
        row.setSpacing(6)
        new = QPushButton("NEW")
        new.setObjectName("Primary")
        new.clicked.connect(self.new_entry)
        imp = QPushButton("IMPORT")
        imp.setToolTip("Import logins from a CSV file (Chrome, Firefox, Edge, Bitwarden ...)")
        imp.clicked.connect(self.import_csv)
        exp = QPushButton("EXPORT")
        exp.clicked.connect(self.export_csv)
        row.addWidget(new, 1)
        row.addWidget(imp, 1)
        row.addWidget(exp, 1)
        lay.addLayout(row)
        wipe = QPushButton("WIPE COOKIES")
        wipe.clicked.connect(self.wipeRequested.emit)
        lay.addWidget(wipe)
        self.status = QLabel("")
        self.status.setObjectName("Status")
        lay.addWidget(self.status)
        return page

    # -- edit page -----------------------------------------------------------------
    def _field(self, lay, text, widget):
        label = QLabel(text)
        label.setObjectName("Field")
        lay.addWidget(label)
        lay.addWidget(widget)

    def _build_edit_page(self) -> QWidget:
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        head = QHBoxLayout()
        head.setContentsMargins(12, 14, 12, 6)
        back = IconButton("back", "Back to the list", 16)
        back.clicked.connect(self.show_list)
        self.edit_title = QLabel("NEW LOGIN")
        self.edit_title.setObjectName("PanelTitle")
        self.trash = IconButton("trash", "Delete login", 16)
        self.trash.clicked.connect(self.delete_entry)
        head.addWidget(back)
        head.addWidget(self.edit_title, 1)
        head.addWidget(self.trash)
        outer.addLayout(head)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        body.setObjectName("Page")
        lay = QVBoxLayout(body)
        lay.setContentsMargins(16, 4, 16, 16)
        lay.setSpacing(6)

        self.site = QLineEdit()
        self._field(lay, "SITE", self.site)

        self.user = QLineEdit()
        user_row = QHBoxLayout()
        user_row.setSpacing(6)
        copy_user = IconButton("copy", "Copy username", 16)
        copy_user.clicked.connect(lambda: self._copy(self.user.text(), clear=False))
        user_row.addWidget(self.user, 1)
        user_row.addWidget(copy_user)
        label = QLabel("USERNAME")
        label.setObjectName("Field")
        lay.addWidget(label)
        lay.addLayout(user_row)

        self.pwd = QLineEdit()
        self.pwd.setEchoMode(QLineEdit.EchoMode.Password)
        self.pwd.textChanged.connect(self._password_changed)
        self.eye = IconButton("eye", "Show password", 16)
        self.eye.setCheckable(True)
        self.eye.toggled.connect(self._toggle_show)
        copy_pwd = IconButton("copy", "Copy password", 16)
        copy_pwd.clicked.connect(lambda: self._copy(self.pwd.text(), clear=True))
        pwd_row = QHBoxLayout()
        pwd_row.setSpacing(6)
        pwd_row.addWidget(self.pwd, 1)
        pwd_row.addWidget(self.eye)
        pwd_row.addWidget(copy_pwd)
        label = QLabel("PASSWORD")
        label.setObjectName("Field")
        lay.addWidget(label)
        lay.addLayout(pwd_row)

        self.meter = StrengthBar()
        lay.addWidget(self.meter)
        meter_row = QHBoxLayout()
        self.strength_label = QLabel("")
        self.strength_label.setObjectName("Hint")
        self.reuse_label = QLabel("")
        self.reuse_label.setObjectName("Hint")
        self.reuse_label.setStyleSheet(f"color: {STRENGTH_COLORS[1]};")
        meter_row.addWidget(self.strength_label)
        meter_row.addStretch(1)
        meter_row.addWidget(self.reuse_label)
        lay.addLayout(meter_row)

        gen_box = QFrame()
        gen_box.setObjectName("Card")
        gen_box.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        gl = QVBoxLayout(gen_box)
        gl.setContentsMargins(12, 10, 12, 10)
        gl.setSpacing(6)
        top = QHBoxLayout()
        len_label = QLabel("LENGTH")
        len_label.setObjectName("Field")
        self.len_value = QLabel("20")
        self.len_value.setObjectName("Hint")
        top.addWidget(len_label)
        top.addStretch(1)
        top.addWidget(self.len_value)
        gl.addLayout(top)
        self.len_slider = QSlider(Qt.Orientation.Horizontal)
        self.len_slider.setRange(8, 48)
        self.len_slider.setValue(20)
        self.len_slider.valueChanged.connect(lambda v: self.len_value.setText(str(v)))
        gl.addWidget(self.len_slider)
        self.symbols = QCheckBox("Symbols")
        self.symbols.setChecked(True)
        gl.addWidget(self.symbols)
        gen = QPushButton("GENERATE")
        gen.setToolTip("Generate a strong password")
        gen.clicked.connect(self.generate)
        gl.addWidget(gen)
        lay.addSpacing(4)
        lay.addWidget(gen_box)

        self.notes = QPlainTextEdit()
        self.notes.setFixedHeight(64)
        self._field(lay, "NOTES", self.notes)

        row = QHBoxLayout()
        row.setSpacing(6)
        save = QPushButton("SAVE")
        save.setObjectName("Primary")
        save.clicked.connect(self.save_entry)
        auto = QPushButton("AUTOFILL")
        auto.clicked.connect(self.autofill)
        row.addWidget(save, 1)
        row.addWidget(auto, 1)
        lay.addSpacing(4)
        lay.addLayout(row)
        self.leak_btn = QPushButton("CHECK LEAKS")
        self.leak_btn.setToolTip("Only the first 5 characters of the password's SHA-1 hash are sent (k-anonymity).")
        self.leak_btn.clicked.connect(self.check_leaks)
        lay.addWidget(self.leak_btn)
        self.edit_status = QLabel("")
        self.edit_status.setObjectName("Status")
        self.edit_status.setWordWrap(True)
        lay.addWidget(self.edit_status)
        lay.addStretch(1)
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)
        return page

    # -- helpers ----------------------------------------------------------------------
    def _say(self, label: QLabel, text: str, kind: str = "ok"):
        """Set a status line and let it fade from a highlight colour to the muted tone."""
        label.setText(T(text))
        colour = {"ok": UI["text"], "err": UI["danger"], "good": STRENGTH_COLORS[3]}.get(kind, UI["muted"])
        old = self._status_anims.get(id(label))
        if old is not None:
            old.stop()
        if not ANIM["on"]:
            label.setStyleSheet("")
            return
        anim = QVariantAnimation(self)
        anim.setStartValue(QColor(colour))
        anim.setEndValue(QColor(UI["muted"]))
        anim.setDuration(dur(2200))
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.valueChanged.connect(lambda c: label.setStyleSheet(f"color: {c.name()};"))
        anim.start()
        self._status_anims[id(label)] = anim

    def _toggle_show(self, on):
        self.pwd.setEchoMode(QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password)
        self.eye._white = make_icon("eye_off" if on else "eye", UI["text"])
        self.eye._black = make_icon("eye_off" if on else "eye", UI["muted"])
        self.eye._apply(False)

    def _copy(self, text: str, clear: bool):
        if not text:
            return
        clipboard = QApplication.clipboard()
        clipboard.setText(text)
        if clear:
            def wipe(expected=text):
                if QApplication.clipboard().text() == expected:
                    QApplication.clipboard().clear()
            QTimer.singleShot(20000, wipe)
            self._say(self.edit_status, "COPIED \u2014 CLEARS IN 20 S", "ok")
        else:
            self._say(self.edit_status, "COPIED", "ok")

    def _password_changed(self, text=""):
        level, _bits = password_strength(self.pwd.text())
        self.meter.set_level(level)
        self.strength_label.setText(T(STRENGTH_LABELS[level]) if level >= 0 else "")
        self.strength_label.setStyleSheet(f"color: {STRENGTH_COLORS[level]};" if level >= 0 else "")
        uses = self.vault.reuse_count(self.pwd.text(), self.selected_id)
        self.reuse_label.setText(TF("Used for {n} other logins", n=uses) if uses else "")

    # -- list -----------------------------------------------------------------------------
    def refresh(self, *_):
        needle = self.filter.text().strip().lower() if hasattr(self, "filter") else ""
        host = PasswordVault.norm(self.current_host() or "")
        here = {e["id"] for e in self.vault.for_host(host)} if host else set()
        self.list.clear()
        entries = sorted(self.vault.all(), key=lambda e: (e["id"] not in here, e["site"], e["username"].lower()))
        shown = 0
        for entry in entries:
            if needle and needle not in f"{entry['site']} {entry['username']}".lower():
                continue
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, entry["id"])
            item.setData(EntryDelegate.SITE, entry["site"])
            item.setData(EntryDelegate.USER, entry["username"])
            item.setData(EntryDelegate.HERE, entry["id"] in here)
            item.setData(EntryDelegate.LEVEL, password_strength(entry["password"])[0])
            item.setSizeHint(QSize(100, 58))
            self.list.addItem(item)
            shown += 1
        total = len(self.vault.entries)
        self.count_label.setText(str(total) if total else "")
        self.list.setVisible(shown > 0)
        self.empty.setVisible(shown == 0)
        self.empty.setText(T("No saved logins yet") if total == 0 else T("Nothing matches your search"))

    def show_list(self):
        self.refresh()
        self.slides.go(0)

    def _open_item(self, item):
        entry = self.vault.get(item.data(Qt.ItemDataRole.UserRole))
        if entry:
            self._load_entry(entry)

    def _load_entry(self, entry):
        self.selected_id = entry["id"]
        self.site.setText(entry["site"])
        self.user.setText(entry["username"])
        self.pwd.setText(entry["password"])
        self.notes.setPlainText(entry.get("notes", ""))
        self.edit_title.setText(entry["site"])
        self.trash.setEnabled(True)
        self.eye.setChecked(False)
        self.edit_status.setText("")
        self._password_changed()
        self.slides.go(1)

    def prefill_host(self):
        self.refresh()

    def new_entry(self):
        self.selected_id = None
        self.site.setText(PasswordVault.norm(self.current_host()))
        self.user.clear()
        self.pwd.clear()
        self.notes.clear()
        self.edit_title.setText(T("NEW LOGIN"))
        self.trash.setEnabled(False)
        self.eye.setChecked(False)
        self.edit_status.setText("")
        self._password_changed()
        self.slides.go(1)
        (self.user if self.site.text() else self.site).setFocus()

    # -- actions ------------------------------------------------------------------------------
    def save_entry(self):
        site = self.site.text().strip()
        if not site or not self.pwd.text():
            self._say(self.edit_status, "SITE AND PASSWORD REQUIRED", "err")
            return
        entry = self.vault.upsert(site, self.user.text().strip(), self.pwd.text(), self.selected_id,
                                  self.notes.toPlainText().strip())
        self.selected_id = entry["id"]
        self.edit_title.setText(entry["site"])
        self.trash.setEnabled(True)
        self.refresh()
        self._password_changed()
        self._say(self.edit_status, "SAVED \u2014 ENCRYPTED", "good")

    def delete_entry(self):
        if not self.selected_id:
            return
        answer = QMessageBox.question(self, T("Delete"), T("Delete this saved login?"))
        if answer == QMessageBox.StandardButton.Yes:
            self.vault.delete(self.selected_id)
            self.selected_id = None
            self.show_list()
            self._say(self.status, "DELETED", "ok")

    def generate(self):
        alphabet = string.ascii_letters + string.digits + ("!@#$%^&*-_" if self.symbols.isChecked() else "")
        length = self.len_slider.value()
        while True:  # make sure every selected class is really present
            pwd = "".join(secrets.choice(alphabet) for _ in range(length))
            if (re.search(r"[a-z]", pwd) and re.search(r"[A-Z]", pwd) and re.search(r"\d", pwd)
                    and (not self.symbols.isChecked() or re.search(r"[^A-Za-z0-9]", pwd))):
                break
        self.pwd.setText(pwd)
        self.eye.setChecked(True)
        self._say(self.edit_status, "GENERATED \u2014 PRESS SAVE", "ok")

    def autofill(self):
        if not self.pwd.text():
            self._say(self.edit_status, "NOTHING TO FILL", "err")
            return
        self.autofillRequested.emit({"username": self.user.text(), "password": self.pwd.text()})

    def check_leaks(self):
        if not self.pwd.text():
            self._say(self.edit_status, "NOTHING TO FILL", "err")
            return
        self.leak_btn.setEnabled(False)
        self._say(self.edit_status, "Checking\u2026", "info")
        self.leaks.check(self.pwd.text())

    def _leak_result(self, count: int, error: str):
        self.leak_btn.setEnabled(True)
        if error:
            self._say(self.edit_status, TF("LEAK CHECK FAILED: {error}", error=error), "err")
        elif count > 0:
            self._say(self.edit_status, TF("FOUND IN {n} LEAKS \u2014 CHANGE IT", n=f"{count:,}"), "err")
        else:
            self._say(self.edit_status, "NOT FOUND IN KNOWN LEAKS", "good")

    def import_csv(self):
        path, _ = QFileDialog.getOpenFileName(self, T("Import logins"), "", T("CSV files (*.csv)"))
        if not path:
            return
        try:
            added, updated, skipped = self.vault.import_csv(path)
        except (OSError, csv.Error, UnicodeDecodeError):
            self._say(self.status, "NOTHING TO IMPORT", "err")
            return
        self.refresh()
        if added or updated:
            self._say(self.status, TF("IMPORTED {added} NEW, {updated} UPDATED", added=added, updated=updated), "good")
        else:
            self._say(self.status, "NOTHING TO IMPORT", "err")

    def export_csv(self):
        if not self.vault.entries:
            return
        warn = QMessageBox.warning(
            self, T("Export logins"),
            T("The file will contain your passwords in plain text. Anyone who gets it can read them. Continue?"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
        )
        if warn != QMessageBox.StandardButton.Yes:
            return
        path, _ = QFileDialog.getSaveFileName(self, T("Export logins"), "vantablack-logins.csv", T("CSV files (*.csv)"))
        if path:
            try:
                count = self.vault.export_csv(path)
                self._say(self.status, TF("EXPORTED {n}", n=count), "good")
            except OSError:
                self._say(self.status, "NOTHING TO IMPORT", "err")
