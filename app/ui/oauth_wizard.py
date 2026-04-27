from __future__ import annotations

import json
import shutil
from pathlib import Path

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QDragEnterEvent, QDropEvent, QFont
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from ..utils import find_client_secret, project_root


WIZARD_INTRO_HTML = """
<p>Snaplens uploads to <b>your</b> Google Drive using <b>your own</b> OAuth client —
Google requires this for desktop apps that aren't formally verified. It's a free,
one-time setup; takes ~5 minutes of clicking.</p>
<p>This wizard opens each Google page for you. Do the steps below in order, then
drop the downloaded JSON file in the box at the bottom.</p>
<p style="color:#9aa3b2; font-size:11px;">
For a longer walkthrough with every click named, screenshots, and common-error fixes,
see <code>docs/OAUTH_SETUP.md</code> in the Snaplens folder.</p>
"""


def _build_step(num: int, title: str, body: str, button_text: str, url: str) -> QFrame:
    frame = QFrame()
    frame.setFrameShape(QFrame.NoFrame)
    layout = QHBoxLayout(frame)
    layout.setContentsMargins(0, 0, 0, 0)

    bullet = QLabel(str(num))
    f = QFont()
    f.setPointSize(13)
    f.setBold(True)
    bullet.setFont(f)
    bullet.setFixedWidth(24)
    bullet.setAlignment(Qt.AlignTop)
    bullet.setStyleSheet("color: #6f95ff;")
    layout.addWidget(bullet)

    text = QVBoxLayout()
    title_label = QLabel(f"<b>{title}</b>")
    title_label.setTextFormat(Qt.RichText)
    body_label = QLabel(body)
    body_label.setTextFormat(Qt.RichText)
    body_label.setWordWrap(True)
    body_label.setStyleSheet("color: #c9c9d3;")
    text.addWidget(title_label)
    text.addWidget(body_label)
    layout.addLayout(text, 1)

    if url:
        btn = QPushButton(button_text)
        btn.clicked.connect(lambda _checked=False, u=url: QDesktopServices.openUrl(QUrl(u)))
        btn.setFixedWidth(170)
        layout.addWidget(btn, 0, Qt.AlignTop)

    return frame


class _DropArea(QFrame):
    file_dropped = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setFrameShape(QFrame.StyledPanel)
        self.setStyleSheet(
            "QFrame { background: #15151a; border: 2px dashed #3a3a44; "
            "border-radius: 8px; min-height: 70px; }"
        )
        layout = QVBoxLayout(self)
        self.label = QLabel(
            "Drop the downloaded client_secret_*.json file here\n"
            "(or click Browse below)"
        )
        self.label.setAlignment(Qt.AlignCenter)
        self.label.setStyleSheet("color: #9aa3b2;")
        layout.addWidget(self.label)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            urls = event.mimeData().urls()
            if any(u.toLocalFile().lower().endswith(".json") for u in urls):
                event.acceptProposedAction()
                return
        event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            if path.lower().endswith(".json"):
                self.file_dropped.emit(path)
                event.acceptProposedAction()
                return
        event.ignore()


class OAuthWizardDialog(QDialog):
    """Walks the user through creating their own Google OAuth client and
    placing the downloaded JSON in the project root.
    """

    finished_with_secret = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Snaplens — Google Drive OAuth setup")
        self.resize(720, 720)
        self._build_ui()
        self._refresh_status()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)

        title = QLabel("\U0001f510  Google Drive OAuth setup")
        f = QFont()
        f.setPointSize(14)
        f.setBold(True)
        title.setFont(f)
        layout.addWidget(title)

        intro = QLabel(WIZARD_INTRO_HTML)
        intro.setWordWrap(True)
        intro.setTextFormat(Qt.RichText)
        intro.setStyleSheet("color: #d8d8df;")
        layout.addWidget(intro)

        steps = [
            (
                1,
                "Create a Google Cloud project",
                "Sign in if needed. At the top of the page, click the "
                "project picker (next to the 'Google Cloud' logo) → "
                "<b>NEW PROJECT</b> → name it <code>snaplens</code> → "
                "<b>CREATE</b>. Then click the picker again and "
                "<b>select</b> the new project — projects don't auto-switch "
                "after creation.",
                "Open Cloud Console",
                "https://console.cloud.google.com/",
            ),
            (
                2,
                "Enable the Google Drive API",
                "On the page that opens, make sure your <code>snaplens</code> "
                "project is selected at the top, then click the big blue "
                "<b>ENABLE</b> button. The page changes to a management "
                "view — that means it's enabled.",
                "Open Drive API",
                "https://console.cloud.google.com/apis/library/drive.googleapis.com",
            ),
            (
                3,
                "Configure the OAuth consent screen",
                "If you see <i>'Google Auth Platform not configured yet'</i>, "
                "click <b>Get started</b>. Fill in: App name = "
                "<code>Snaplens</code>, support email = your email, "
                "Audience = <b>External</b> (the only choice for personal "
                "Gmail), Developer email = your email. <br><br>"
                "<b>Critical:</b> after that, click <b>Audience</b> in the "
                "left sidebar → <b>Test users</b> → <b>+ Add users</b> → "
                "add your own Gmail. Without this Google will refuse to "
                "log you into your own app.",
                "Open Auth Platform",
                "https://console.cloud.google.com/auth",
            ),
            (
                4,
                "Create an OAuth Desktop client",
                "In the left sidebar click <b>Clients</b> → "
                "<b>+ Create client</b> → Application type: <b>Desktop app</b> "
                "(not Web application!) → name it <code>Snaplens Desktop</code> "
                "→ <b>Create</b>. A popup shows the client info — click "
                "<b>Download JSON</b>. Don't worry about the long filename — "
                "Snaplens picks it up automatically.",
                "Open Clients",
                "https://console.cloud.google.com/auth/clients",
            ),
        ]
        for num, t, body, btn_text, url in steps:
            layout.addWidget(_build_step(num, t, body, btn_text, url))

        layout.addSpacing(8)
        layout.addWidget(QLabel("<b>Step 5 — drop the JSON file here</b>"))
        self.drop_area = _DropArea()
        self.drop_area.file_dropped.connect(self._on_file)
        layout.addWidget(self.drop_area)

        browse_row = QHBoxLayout()
        browse_btn = QPushButton("Browse...")
        browse_btn.clicked.connect(self._browse)
        self.status = QLabel(self._initial_status_text())
        self.status.setStyleSheet("color: #9aa3b2; font-size: 11px;")
        self.status.setWordWrap(True)
        browse_row.addWidget(browse_btn)
        browse_row.addWidget(self.status, 1)
        layout.addLayout(browse_row)

        # Bottom buttons
        bottom = QHBoxLayout()
        bottom.addStretch(1)
        close_btn = QPushButton("Done")
        close_btn.setDefault(True)
        close_btn.clicked.connect(self.accept)
        bottom.addWidget(close_btn)
        layout.addLayout(bottom)

    def _initial_status_text(self) -> str:
        existing = find_client_secret()
        if existing:
            return f"✔ Existing credential file detected: {existing.name}"
        return "No credential file detected yet. Drop one above or browse."

    def _refresh_status(self) -> None:
        existing = find_client_secret()
        if existing:
            self.status.setText(f"✔ Ready: {existing}")
            self.status.setStyleSheet("color: #b9f2c0; font-size: 11px;")
        else:
            self.status.setText("No credential file detected yet.")
            self.status.setStyleSheet("color: #9aa3b2; font-size: 11px;")

    def _browse(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select the OAuth client JSON", "", "JSON (*.json)"
        )
        if path:
            self._on_file(path)

    def _on_file(self, src_path: str) -> None:
        try:
            data = json.loads(Path(src_path).read_text(encoding="utf-8"))
        except Exception as e:
            self.status.setText(f"Could not read JSON: {e}")
            self.status.setStyleSheet("color: #ff8a8a; font-size: 11px;")
            return
        if "installed" not in data and "web" not in data:
            self.status.setText(
                "This JSON doesn't look like an OAuth client_secret file "
                "(missing 'installed' or 'web' key)."
            )
            self.status.setStyleSheet("color: #ff8a8a; font-size: 11px;")
            return
        # Copy into project root with the canonical name.
        dest = project_root() / Path(src_path).name
        try:
            if Path(src_path).resolve() != dest.resolve():
                shutil.copy2(src_path, dest)
        except Exception as e:
            self.status.setText(f"Copy failed: {e}")
            self.status.setStyleSheet("color: #ff8a8a; font-size: 11px;")
            return
        self.status.setText(f"✔ Saved: {dest.name} — you can now use Drive.")
        self.status.setStyleSheet("color: #b9f2c0; font-size: 11px;")
        self.finished_with_secret.emit(str(dest))
