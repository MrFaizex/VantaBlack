"""Master password for the vault: a second encryption layer keyed by scrypt, plus auto-lock."""
import base64
import hashlib
import json
import os

from cryptography.fernet import Fernet, InvalidToken
from PyQt6.QtCore import QEvent, QObject, QTimer
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import QApplication, QInputDialog, QLineEdit, QMessageBox, QPushButton

IDLE_MS = 5 * 60 * 1000
RU = {
    "MASTER PASSWORD": "МАСТЕР-ПАРОЛЬ", "Master password": "Мастер-пароль",
    "Enter the master password": "Введите мастер-пароль", "Wrong password": "Неверный пароль",
    "New master password (8+ characters). It cannot be recovered:": "Новый мастер-пароль (от 8 символов). Восстановить его нельзя:",
    "New master password (empty removes it):": "Новый мастер-пароль (пусто — убрать защиту):",
    "Repeat the new password": "Повторите новый пароль", "Passwords do not match": "Пароли не совпадают",
    "Use at least 8 characters": "Нужно не меньше 8 символов",
}


def derive(password: str, salt: bytes) -> Fernet:
    key = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2 ** 15, r=8, p=1, maxmem=2 ** 26, dklen=32)
    return Fernet(base64.urlsafe_b64encode(key))


class MasterStore:
    """Wraps the encrypted store. Without a master password it passes data straight through."""

    def __init__(self, inner):
        self.inner = inner
        data = inner.load([])
        self.box = data if isinstance(data, dict) and data.get("mp") == 1 else None
        self.plain = [] if self.box else data
        self.fernet = self.salt = None

    @property
    def protected(self):
        return self.box is not None

    @property
    def locked(self):
        return self.protected and self.fernet is None

    def load(self, default):
        return self.plain

    def unlock(self, password):
        """Return the entries, or None for a wrong password."""
        salt = base64.b64decode(self.box["salt"])
        fernet = derive(password, salt)
        try:
            entries = json.loads(fernet.decrypt(self.box["blob"].encode()))
        except InvalidToken:
            return None
        self.fernet, self.salt = fernet, salt
        return entries

    def lock(self):
        self.fernet = None

    def save(self, entries):
        if self.locked:
            raise RuntimeError("vault is locked")  # never overwrite a locked vault
        if not self.protected:
            self.inner.save(entries)
            return
        blob = self.fernet.encrypt(json.dumps(entries).encode()).decode()
        box = {"mp": 1, "salt": base64.b64encode(self.salt).decode(), "blob": blob}
        self.inner.save(box)
        self.box = box

    def set_password(self, password, entries):
        """Set, change or (empty password) remove the master password."""
        old = self.box, self.fernet, self.salt
        if password:
            self.salt = os.urandom(16)
            self.fernet = derive(password, self.salt)
            self.box = {}
        else:
            self.box = self.fernet = self.salt = None
        try:
            self.save(entries)
        except OSError:
            self.box, self.fernet, self.salt = old
            raise


class Guard(QObject):
    def __init__(self, win, T):
        super().__init__(win)
        self.win, self.T, self.store = win, T, win.vault.store
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.lock)
        QApplication.instance().installEventFilter(self)
        button = QPushButton(T("MASTER PASSWORD"))
        button.clicked.connect(self.change)
        layout = win.panel.slides.pages[0].layout()
        layout.insertWidget(layout.count() - 1, button)
        QShortcut(QKeySequence("Ctrl+Shift+L"), win).activated.connect(self.lock)

    def eventFilter(self, obj, event):
        if event.type() in (QEvent.Type.KeyPress, QEvent.Type.MouseButtonPress) and self.store.protected \
                and not self.store.locked:
            self.timer.start(IDLE_MS)
        return False

    def ask(self, text):
        value, ok = QInputDialog.getText(self.win, self.T("Master password"), self.T(text), QLineEdit.EchoMode.Password)
        return value if ok else None

    def warn(self, text):
        QMessageBox.warning(self.win, self.T("Master password"), self.T(text))

    def unlock(self) -> bool:
        if not self.store.locked:
            return True
        password = self.ask("Enter the master password")
        if password is None:
            return False
        entries = self.store.unlock(password)
        if entries is None:
            self.warn("Wrong password")
            return False
        self.win.vault.entries = entries
        self.win.panel.refresh()
        self.timer.start(IDLE_MS)
        return True

    def lock(self):
        if not self.store.protected or self.store.locked:
            return
        self.store.lock()
        self.win.vault.entries = []
        panel = self.win.panel
        for field in (panel.site, panel.user, panel.pwd, panel.notes, panel.filter):
            field.clear()
        panel.selected_id = None
        panel.show_list()
        if self.win._panel_open:
            self.win.toggle_panel()

    def change(self):
        if self.store.protected:
            current = self.ask("Enter the master password")
            if current is None:
                return
            if self.store.unlock(current) is None:
                self.warn("Wrong password")
                return
            new = self.ask("New master password (empty removes it):")
        else:
            new = self.ask("New master password (8+ characters). It cannot be recovered:")
        if new is None or (not new and not self.store.protected):
            return
        if new and len(new) < 8:
            self.warn("Use at least 8 characters")
            return
        if new and self.ask("Repeat the new password") != new:
            self.warn("Passwords do not match")
            return
        self.store.set_password(new, self.win.vault.entries)
        self.timer.start(IDLE_MS) if new else self.timer.stop()
