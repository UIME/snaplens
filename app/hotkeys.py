from __future__ import annotations

from PySide6.QtCore import QObject, Signal


class HotkeyManager(QObject):
    capture_triggered = Signal()
    upload_triggered = Signal()
    folder_triggered = Signal()

    def __init__(self, capture: str, upload: str, folder: str):
        super().__init__()
        self._capture = capture
        self._upload = upload
        self._folder = folder
        self._listener = None

    def start(self) -> None:
        try:
            from pynput import keyboard
        except Exception:
            return

        def safe_emit(sig):
            return lambda: sig.emit()

        try:
            self._listener = keyboard.GlobalHotKeys(
                {
                    self._capture: safe_emit(self.capture_triggered),
                    self._upload: safe_emit(self.upload_triggered),
                    self._folder: safe_emit(self.folder_triggered),
                }
            )
            self._listener.daemon = True
            self._listener.start()
        except Exception:
            self._listener = None

    def stop(self) -> None:
        if self._listener is not None:
            try:
                self._listener.stop()
            except Exception:
                pass
            self._listener = None
