from __future__ import annotations

from PySide6.QtGui import QAction, QIcon, QPainter, QPixmap, QColor, QFont
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon


def _make_icon() -> QIcon:
    pix = QPixmap(64, 64)
    pix.fill(QColor(59, 108, 241))
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QColor("white"))
    f = QFont()
    f.setPointSize(28)
    f.setBold(True)
    p.setFont(f)
    p.drawText(pix.rect(), 0x0084, "S")  # Qt.AlignCenter == 0x0084
    p.end()
    return QIcon(pix)


def install_tray(toolbar) -> QSystemTrayIcon:
    tray = QSystemTrayIcon(_make_icon(), parent=toolbar)
    tray.setToolTip("Snaplens")

    menu = QMenu()
    show = QAction("Show panel", tray)
    show.triggered.connect(lambda: (toolbar.show(), toolbar.raise_(), toolbar.activateWindow()))
    capture = QAction("Capture now", tray)
    capture.triggered.connect(toolbar.trigger_capture)
    upload = QAction("Upload last", tray)
    upload.triggered.connect(toolbar.trigger_upload)
    folder = QAction("Change folder", tray)
    folder.triggered.connect(toolbar.trigger_change_folder)
    quit_act = QAction("Quit", tray)
    quit_act.triggered.connect(QApplication.instance().quit)

    menu.addAction(show)
    menu.addSeparator()
    menu.addAction(capture)
    menu.addAction(upload)
    menu.addAction(folder)
    menu.addSeparator()
    menu.addAction(quit_act)

    tray.setContextMenu(menu)

    def on_activated(reason):
        if reason == QSystemTrayIcon.Trigger:
            toolbar.show()
            toolbar.raise_()
            toolbar.activateWindow()

    tray.activated.connect(on_activated)
    tray.show()
    return tray
