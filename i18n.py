"""Russian / English interface strings."""
from __future__ import annotations

from PyQt6.QtWidgets import QCheckBox, QComboBox, QLabel, QLineEdit, QListWidget, QPlainTextEdit, QPushButton, QToolButton, QWidget
from i18n_ru import RU as RU_STRINGS
from language import LANG_DEFAULT, language_profile


#!/usr/bin/env python3
"""
Vantablack - a minimalist, privacy-first desktop browser (PyQt6 + QtWebEngine).

Features
  * Chrome-on-Windows identity (User-Agent, client hints, navigator.platform)
  * Google / Yandex / DuckDuckGo search selector
  * Dark mode on every site; sites with their own dark theme (Google, Yandex, DuckDuckGo ...) keep it
  * One language setting passed to sites (Accept-Language, navigator.languages, search engines)
  * Network-level stealth ad/tracker blocker (QWebEngineUrlRequestInterceptor)
  * No history, no disk cache, off-the-record profile
  * Cookies kept across launches but stored ONLY as Fernet-encrypted data
  * Locally encrypted password manager with autofill and save prompts
  * Optional Dutch exit route (Tor with NL exit nodes, or your own proxy) that fails closed
  * Layered dark QSS interface (near-black shell, hairline borders, red accent) with animated tabs and panels
"""


# --------------------------------------------------------------------------- #
# Interface language (Russian / English). Follows the language setting unless set explicitly.
# --------------------------------------------------------------------------- #
I18N = {"lang": "en"}


def ui_language(data: dict) -> str:
    pref = data.get("ui_language", "auto")
    if pref in ("ru", "en"):
        return pref
    key = data.get("language", LANG_DEFAULT)
    if key == "custom":
        tags = language_profile(data, "off")["tags"]
        base = tags[0].split("-")[0].lower() if tags else "en"
    else:
        base = str(key).split("-")[0].lower()
    return "ru" if base == "ru" else "en"


def T(text):
    """Translate an interface string (exact English source text)."""
    if I18N["lang"] == "ru" and isinstance(text, str):
        return RU_STRINGS.get(text, text)
    return text


def TF(text, **kwargs):
    return T(text).format(**kwargs)


# --------------------------------------------------------------------------- #
# Icons (painted, strictly black/white, geometric)
# --------------------------------------------------------------------------- #
RAW_LABEL_SETTEXT = QLabel.setText      # page titles must never be translated
RAW_SET_TOOLTIP = QWidget.setToolTip


def install_ui_translation():
    """Make later setText/setToolTip/... calls translate exact interface strings."""
    if I18N["lang"] != "ru":
        return

    def wrap(cls, name):
        original = getattr(cls, name)

        def wrapper(self, text, *args, **kwargs):
            return original(self, T(text) if isinstance(text, str) else text, *args, **kwargs)

        wrapper.__name__ = name
        setattr(cls, name, wrapper)

    for cls in (QLabel, QPushButton, QCheckBox, QToolButton):
        wrap(cls, "setText")
    wrap(QWidget, "setToolTip")
    wrap(QLineEdit, "setPlaceholderText")
    wrap(QPlainTextEdit, "setPlaceholderText")


def translate_tree(root):
    """Translate texts that were given to widget constructors."""
    if I18N["lang"] != "ru":
        return
    for w in [root] + root.findChildren(QWidget):
        try:
            if isinstance(w, (QLabel, QPushButton, QCheckBox, QToolButton)) and w.text():
                w.setText(T(w.text()))
            if w.toolTip():
                w.setToolTip(T(w.toolTip()))
            if isinstance(w, (QLineEdit, QPlainTextEdit)) and w.placeholderText():
                w.setPlaceholderText(T(w.placeholderText()))
            if isinstance(w, QComboBox):
                for i in range(w.count()):
                    w.setItemText(i, T(w.itemText(i)))
            if isinstance(w, QListWidget):
                for i in range(w.count()):
                    w.item(i).setText(T(w.item(i).text()))
        except RuntimeError:
            pass
