from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from ..drive import DriveClient


class _ListWorker(QThread):
    done = Signal(list)
    failed = Signal(str)

    def __init__(self, drive: DriveClient, folder_id: str):
        super().__init__()
        self.drive = drive
        self.folder_id = folder_id

    def run(self) -> None:
        try:
            items = self.drive.list_folders(self.folder_id)
            self.done.emit(items)
        except Exception as e:
            self.failed.emit(str(e))


class FolderPickerDialog(QDialog):
    """Browse Drive folders, drill in/out, create subfolders, and select target."""

    def __init__(self, drive: DriveClient, start_folder_id: str | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Select Drive folder")
        self.resize(520, 480)
        self.drive = drive
        self.selected_id: str | None = None
        self.selected_path: str = "My Drive"

        # Stack of (id, name) — root is implicit ("root", "My Drive").
        self._stack: list[tuple[str, str]] = [("root", "My Drive")]
        if start_folder_id and start_folder_id != "root":
            try:
                self._stack = self._build_stack(start_folder_id)
            except Exception:
                self._stack = [("root", "My Drive")]

        self._build_ui()
        self._refresh()

    def _build_stack(self, folder_id: str) -> list[tuple[str, str]]:
        chain: list[tuple[str, str]] = []
        current = folder_id
        for _ in range(20):
            meta = self.drive.get_folder(current)
            chain.append((meta["id"], meta.get("name", "?")))
            parents = meta.get("parents") or []
            if not parents or parents[0] == "root":
                break
            current = parents[0]
        chain.append(("root", "My Drive"))
        return list(reversed(chain))

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)

        nav_row = QHBoxLayout()
        self.up_btn = QPushButton("⬆ Up")
        self.up_btn.clicked.connect(self._on_up)
        nav_row.addWidget(self.up_btn)

        self.path_label = QLabel(self._current_path())
        self.path_label.setStyleSheet("color: #555;")
        nav_row.addWidget(self.path_label, 1)
        layout.addLayout(nav_row)

        self.list_widget = QListWidget()
        self.list_widget.itemDoubleClicked.connect(self._on_open)
        layout.addWidget(self.list_widget, 1)

        actions_row = QHBoxLayout()
        self.new_btn = QPushButton("+ New folder...")
        self.new_btn.clicked.connect(self._on_new)
        self.today_btn = QPushButton("+ Today's date")
        self.today_btn.clicked.connect(self._on_today)
        actions_row.addWidget(self.new_btn)
        actions_row.addWidget(self.today_btn)
        actions_row.addStretch(1)
        layout.addLayout(actions_row)

        select_row = QHBoxLayout()
        select_row.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        select = QPushButton("Select this folder")
        select.setDefault(True)
        select.clicked.connect(self._on_select)
        select_row.addWidget(cancel)
        select_row.addWidget(select)
        layout.addLayout(select_row)

    def _current_id(self) -> str:
        return self._stack[-1][0]

    def _current_path(self) -> str:
        return " / ".join(name for _, name in self._stack)

    def _refresh(self) -> None:
        self.path_label.setText(self._current_path())
        self.up_btn.setEnabled(len(self._stack) > 1)
        self.list_widget.clear()
        loading = QListWidgetItem("Loading...")
        loading.setFlags(Qt.NoItemFlags)
        self.list_widget.addItem(loading)
        self._worker = _ListWorker(self.drive, self._current_id())
        self._worker.done.connect(self._on_listed)
        self._worker.failed.connect(self._on_list_failed)
        self._worker.start()

    def _on_listed(self, items: list[dict]) -> None:
        self.list_widget.clear()
        if not items:
            placeholder = QListWidgetItem("(empty)")
            placeholder.setFlags(Qt.NoItemFlags)
            self.list_widget.addItem(placeholder)
            return
        for it in items:
            row = QListWidgetItem(f"\U0001f4c1  {it['name']}")
            row.setData(Qt.UserRole, it)
            self.list_widget.addItem(row)

    def _on_list_failed(self, msg: str) -> None:
        self.list_widget.clear()
        err = QListWidgetItem(f"Error: {msg}")
        err.setFlags(Qt.NoItemFlags)
        self.list_widget.addItem(err)

    def _on_open(self, item: QListWidgetItem) -> None:
        data = item.data(Qt.UserRole)
        if not isinstance(data, dict):
            return
        self._stack.append((data["id"], data["name"]))
        self._refresh()

    def _on_up(self) -> None:
        if len(self._stack) > 1:
            self._stack.pop()
            self._refresh()

    def _on_new(self) -> None:
        name, ok = QInputDialog.getText(self, "New folder", "Folder name:")
        if not ok or not name.strip():
            return
        try:
            self.drive.create_folder(name.strip(), self._current_id())
        except Exception as e:
            QMessageBox.warning(self, "Drive error", str(e))
            return
        self._refresh()

    def _on_today(self) -> None:
        name = datetime.now().strftime("%Y-%m-%d")
        try:
            self.drive.create_folder(name, self._current_id())
        except Exception as e:
            QMessageBox.warning(self, "Drive error", str(e))
            return
        self._refresh()

    def _on_select(self) -> None:
        self.selected_id = self._current_id()
        self.selected_path = self._current_path()
        self.accept()
