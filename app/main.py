from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from . import config as config_mod
from .hotkeys import HotkeyManager
from .ui.toolbar import Toolbar
from .ui.tray import install_tray


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Snaplens")
    app.setQuitOnLastWindowClosed(False)

    cfg = config_mod.load()

    toolbar = Toolbar()
    toolbar.show()

    tray = install_tray(toolbar)  # noqa: F841 — kept alive by parent

    hotkeys = HotkeyManager(
        capture=cfg.hotkey_capture,
        upload=cfg.hotkey_upload,
        folder=cfg.hotkey_folder,
    )
    hotkeys.capture_triggered.connect(
        toolbar.trigger_capture, Qt.QueuedConnection
    )
    hotkeys.upload_triggered.connect(
        toolbar.trigger_upload, Qt.QueuedConnection
    )
    hotkeys.folder_triggered.connect(
        toolbar.trigger_change_folder, Qt.QueuedConnection
    )
    hotkeys.start()

    try:
        return app.exec()
    finally:
        hotkeys.stop()


if __name__ == "__main__":
    raise SystemExit(main())
