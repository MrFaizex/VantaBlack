"""Encrypted bookmarks: Ctrl+D adds/removes the page, Ctrl+Shift+O opens the list, HTML import."""
import copy
from html.parser import HTMLParser

from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import (QDialog, QFileDialog, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem,
                             QPushButton, QVBoxLayout)

RU = {
    "Bookmarks": "Закладки", "Bookmarks (Ctrl+Shift+O)": "Закладки (Ctrl+Shift+O)",
    "Search bookmarks": "Поиск по закладкам", "Open": "Открыть", "Delete bookmark": "Удалить",
    "Import from Chrome (HTML)": "Импорт из Chrome (HTML)", "Bookmark added": "Закладка добавлена",
    "Bookmark removed": "Закладка удалена", "Imported bookmarks: {n}": "Импортировано закладок: {n}",
    "Could not read the file": "Не удалось прочитать файл",
}


class _Links(HTMLParser):
    """Reads the bookmarks HTML file that Chrome, Edge and Firefox export."""

    def __init__(self):
        super().__init__()
        self.links, self.href, self.title = [], None, ""

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.href, self.title = dict(attrs).get("href"), ""

    def handle_data(self, data):
        if self.href:
            self.title += data

    def handle_endtag(self, tag):
        if tag == "a" and self.href:
            self.links.append((self.href, self.title.strip()))
            self.href = None


class Book:
    def __init__(self, store):
        self.store = store
        self.items = store.load([])

    def has(self, url):
        return any(item["url"] == url for item in self.items)

    def add(self, url, title, save=True):
        if not url.startswith(("http://", "https://")) or self.has(url):
            return False
        self.items.append({"url": url, "title": title or url})
        if save:
            self.store.save(self.items)
        return True

    def remove(self, url):
        self.items = [item for item in self.items if item["url"] != url]
        self.store.save(self.items)

    def import_html(self, path):
        parser = _Links()
        with open(path, encoding="utf-8", errors="replace") as handle:
            parser.feed(handle.read())
        added = sum(self.add(url, title, save=False) for url, title in parser.links)
        if added:
            self.store.save(self.items)
        return added


class Bookmarks:
    def __init__(self, win, T):
        self.win, self.T = win, T
        store = copy.copy(win.vault.store.inner)  # same encryption key, separate file
        store.path = store.path.with_name("bookmarks.enc")
        self.book = Book(store)
        button = QPushButton("\u2605")
        button.setToolTip(T("Bookmarks (Ctrl+Shift+O)"))
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.clicked.connect(self.show)
        layout = win.omni.parentWidget().layout()
        layout.insertWidget(layout.indexOf(win.omni) + 1, button)
        QShortcut(QKeySequence("Ctrl+D"), win).activated.connect(self.toggle)
        QShortcut(QKeySequence("Ctrl+Shift+O"), win).activated.connect(self.show)

    def say(self, text):
        self.win.show_prompt(text, self.T("OK"), lambda: None)

    def toggle(self):
        if not self.win.current:
            return
        view = self.win.current.view
        url = view.url().toString()
        if self.book.has(url):
            self.book.remove(url)
            self.say(self.T("Bookmark removed"))
        elif self.book.add(url, view.title()):
            self.say(self.T("Bookmark added"))

    def build(self):
        dialog = QDialog(self.win)
        dialog.setWindowTitle(self.T("Bookmarks"))
        dialog.resize(620, 480)
        lay = QVBoxLayout(dialog)
        search = QLineEdit()
        search.setPlaceholderText(self.T("Search bookmarks"))
        items = QListWidget()
        lay.addWidget(search)
        lay.addWidget(items, 1)

        def refresh():
            items.clear()
            needle = search.text().lower()
            for mark in self.book.items:
                if needle in (mark["title"] + " " + mark["url"]).lower():
                    row = QListWidgetItem(mark["title"])
                    row.setToolTip(mark["url"])
                    row.setData(Qt.ItemDataRole.UserRole, mark["url"])
                    items.addItem(row)

        def open_item(*_):
            row = items.currentItem()
            if row:
                self.win.open_tab(QUrl(row.data(Qt.ItemDataRole.UserRole)))
                dialog.accept()

        def delete():
            row = items.currentItem()
            if row:
                self.book.remove(row.data(Qt.ItemDataRole.UserRole))
                refresh()

        def import_file():
            path, _ = QFileDialog.getOpenFileName(dialog, self.T("Import from Chrome (HTML)"), "", "HTML (*.html *.htm)")
            if not path:
                return
            try:
                count = self.book.import_html(path)
            except OSError:
                self.say(self.T("Could not read the file"))
                return
            refresh()
            self.say(self.T("Imported bookmarks: {n}").format(n=count))

        row = QHBoxLayout()
        for text, slot in (("Open", open_item), ("Delete bookmark", delete), ("Import from Chrome (HTML)", import_file)):
            button = QPushButton(self.T(text))
            button.setAutoDefault(False)
            button.clicked.connect(slot)
            row.addWidget(button)
        lay.addLayout(row)
        search.textChanged.connect(lambda _: refresh())
        items.itemActivated.connect(open_item)
        refresh()
        return dialog

    def show(self):
        self.build().exec()
