from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPen,
)
from PySide6.QtWidgets import QApplication, QWidget


class RegionOverlay(QWidget):
    """Full-screen translucent overlay that lets the user drag a rectangle.

    Emits `captured(QRect, screen)` with the rectangle in logical coords on the
    given Qt screen, then closes itself. The rectangle is emitted only after
    the overlay is actually hidden, so the screenshot won't include the dim layer.
    """

    captured = Signal(QRect, object)
    cancelled = Signal()

    def __init__(self, screen):
        super().__init__()
        self._screen = screen
        self._origin: QPoint | None = None
        self._end: QPoint | None = None
        self._final: QRect | None = None

        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.BypassWindowManagerHint
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.setCursor(Qt.CrossCursor)
        self.setMouseTracking(True)
        self.setGeometry(screen.geometry())

    def show_on_screen(self) -> None:
        self.showFullScreen()
        self.raise_()
        self.activateWindow()
        self.setFocus(Qt.OtherFocusReason)

    # ----- Painting -----

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, False)
        # Dim the whole overlay.
        p.fillRect(self.rect(), QColor(0, 0, 0, 110))
        if self._origin and self._end:
            rect = QRect(self._origin, self._end).normalized()
            # Punch a transparent hole where the user is selecting.
            p.setCompositionMode(QPainter.CompositionMode_Source)
            p.fillRect(rect, QColor(0, 0, 0, 0))
            p.setCompositionMode(QPainter.CompositionMode_SourceOver)
            # Border.
            pen = QPen(QColor(59, 108, 241), 2)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawRect(rect)
            # Size label near the bottom-right corner of the rect.
            label = f"{rect.width()} × {rect.height()}"
            p.setPen(QColor(255, 255, 255))
            tx = max(rect.right() - 80, 4)
            ty = min(rect.bottom() + 16, self.height() - 4)
            p.drawText(QPoint(tx, ty), label)
        # Hint at the top.
        p.setPen(QColor(220, 220, 230))
        p.drawText(QPoint(20, 28), "Drag to select an area  •  ESC to cancel")

    # ----- Input -----

    def mousePressEvent(self, e: QMouseEvent) -> None:
        if e.button() == Qt.LeftButton:
            self._origin = e.position().toPoint()
            self._end = self._origin
            self.update()
            e.accept()

    def mouseMoveEvent(self, e: QMouseEvent) -> None:
        if self._origin is not None:
            self._end = e.position().toPoint()
            self.update()
            e.accept()

    def mouseReleaseEvent(self, e: QMouseEvent) -> None:
        if e.button() != Qt.LeftButton:
            return
        if self._origin is None or self._end is None:
            self._emit_cancelled_and_close()
            return
        rect = QRect(self._origin, self._end).normalized()
        if rect.width() < 4 or rect.height() < 4:
            self._emit_cancelled_and_close()
            return
        self._final = rect
        self.hide()
        QApplication.processEvents()
        # Wait a couple of frames so the OS compositor actually clears the overlay
        # before mss grabs the screen underneath.
        QTimer.singleShot(120, self._emit_captured)

    def keyPressEvent(self, e: QKeyEvent) -> None:
        if e.key() == Qt.Key_Escape:
            self._emit_cancelled_and_close()
            return
        super().keyPressEvent(e)

    # ----- Helpers -----

    def _emit_captured(self) -> None:
        if self._final is None:
            self._emit_cancelled_and_close()
            return
        rect = self._final
        screen = self._screen
        self.close()
        self.captured.emit(rect, screen)

    def _emit_cancelled_and_close(self) -> None:
        self.cancelled.emit()
        self.close()


def overlay_for_cursor() -> RegionOverlay:
    """Create an overlay on the screen containing the cursor (or primary)."""
    pos = QGuiApplication.primaryScreen().geometry().center()
    try:
        from PySide6.QtGui import QCursor

        pos = QCursor.pos()
    except Exception:
        pass
    screen = QGuiApplication.screenAt(pos) or QGuiApplication.primaryScreen()
    return RegionOverlay(screen)
