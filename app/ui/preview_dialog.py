from __future__ import annotations

import os
import platform
import subprocess
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap, QWheelEvent
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QGraphicsPixmapItem,
    QGraphicsScene,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
)


class _ZoomableView(QGraphicsView):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setRenderHints(self.renderHints())
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorUnderMouse)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)

    def wheelEvent(self, event: QWheelEvent) -> None:
        factor = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
        self.scale(factor, factor)


class PreviewDialog(QDialog):
    """Show a captured screenshot with zoom/pan and quick actions."""

    def __init__(self, image_path: str | Path, parent=None):
        super().__init__(parent)
        self.image_path = Path(image_path)
        self.setWindowTitle(f"Preview — {self.image_path.name}")
        self.resize(960, 720)
        self._build_ui()
        self._load_image()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)

        header = QHBoxLayout()
        self.info = QLabel("")
        self.info.setStyleSheet("color: #9aa3b2; font-size: 11px;")
        header.addWidget(self.info, 1)
        layout.addLayout(header)

        self.scene = QGraphicsScene(self)
        self.view = _ZoomableView(self)
        self.view.setScene(self.scene)
        self.view.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        layout.addWidget(self.view, 1)

        actions = QHBoxLayout()
        fit_btn = QPushButton("Fit")
        fit_btn.clicked.connect(self._fit)
        actual_btn = QPushButton("100%")
        actual_btn.clicked.connect(self._actual_size)
        copy_btn = QPushButton("Copy image")
        copy_btn.clicked.connect(self._copy_image)
        open_btn = QPushButton("Open in default viewer")
        open_btn.clicked.connect(self._open_in_viewer)
        folder_btn = QPushButton("Open folder")
        folder_btn.clicked.connect(self._open_folder)
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)

        actions.addWidget(fit_btn)
        actions.addWidget(actual_btn)
        actions.addStretch(1)
        actions.addWidget(copy_btn)
        actions.addWidget(open_btn)
        actions.addWidget(folder_btn)
        actions.addWidget(close_btn)
        layout.addLayout(actions)

    def _load_image(self) -> None:
        if not self.image_path.is_file():
            self.info.setText("File not found.")
            return
        pix = QPixmap(str(self.image_path))
        if pix.isNull():
            self.info.setText("Failed to load image.")
            return
        self._pix_item = QGraphicsPixmapItem(pix)
        self.scene.clear()
        self.scene.addItem(self._pix_item)
        self.scene.setSceneRect(self._pix_item.boundingRect())
        size_kb = self.image_path.stat().st_size / 1024.0
        self.info.setText(
            f"{pix.width()} × {pix.height()} px  •  {size_kb:.0f} KB  •  {self.image_path}"
        )
        self._fit()

    def _fit(self) -> None:
        if hasattr(self, "_pix_item"):
            self.view.fitInView(self._pix_item, Qt.KeepAspectRatio)

    def _actual_size(self) -> None:
        self.view.resetTransform()

    def _copy_image(self) -> None:
        img = QImage(str(self.image_path))
        if not img.isNull():
            QApplication.clipboard().setImage(img)

    def _open_in_viewer(self) -> None:
        path = str(self.image_path)
        try:
            if platform.system() == "Windows":
                os.startfile(path)  # noqa: SIM115 — Windows-only
            elif platform.system() == "Darwin":
                subprocess.Popen(["open", path])
            else:
                subprocess.Popen(["xdg-open", path])
        except Exception:
            pass

    def _open_folder(self) -> None:
        folder = str(self.image_path.parent)
        try:
            if platform.system() == "Windows":
                subprocess.Popen(["explorer", "/select,", str(self.image_path)])
            elif platform.system() == "Darwin":
                subprocess.Popen(["open", "-R", str(self.image_path)])
            else:
                subprocess.Popen(["xdg-open", folder])
        except Exception:
            pass
