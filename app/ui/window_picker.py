from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
)


class WindowPickerDialog(QDialog):
    """Pick a visible window to screenshot. Caller passes a list of window dicts."""

    def __init__(self, windows: list[dict], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Select window")
        self.resize(520, 480)
        self._windows = windows
        self.selected: dict | None = None
        self._build_ui()
        self._populate(windows)

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)

        if not self._windows:
            layout.addWidget(QLabel(
                "No windows detected.\n\n"
                "On Windows this list comes from Win32 GetAllWindows.\n"
                "On macOS, pygetwindow's coverage is limited — try giving the\n"
                "Python process Screen Recording permission and try again, or\n"
                "use Capture region instead."
            ))
            close = QPushButton("Close")
            close.clicked.connect(self.reject)
            layout.addWidget(close)
            return

        self.search = QLineEdit()
        self.search.setPlaceholderText("Filter by title...")
        self.search.textChanged.connect(self._on_filter)
        layout.addWidget(self.search)

        self.list_widget = QListWidget()
        self.list_widget.itemDoubleClicked.connect(self._on_accept)
        layout.addWidget(self.list_widget, 1)

        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("Capture")
        ok.setDefault(True)
        ok.clicked.connect(self._on_accept)
        row.addWidget(cancel)
        row.addWidget(ok)
        layout.addLayout(row)

    def _populate(self, windows: list[dict]) -> None:
        if not hasattr(self, "list_widget"):
            return
        self.list_widget.clear()
        for w in windows:
            label = f"{w['title']}  ({w['width']}×{w['height']})"
            item = QListWidgetItem(label)
            item.setData(Qt.UserRole, w)
            self.list_widget.addItem(item)
        if windows:
            self.list_widget.setCurrentRow(0)

    def _on_filter(self, text: str) -> None:
        text = text.strip().lower()
        if not text:
            self._populate(self._windows)
            return
        filtered = [w for w in self._windows if text in w["title"].lower()]
        self._populate(filtered)

    def _on_accept(self, *_args) -> None:
        item = self.list_widget.currentItem()
        if item is None:
            return
        self.selected = item.data(Qt.UserRole)
        self.accept()
