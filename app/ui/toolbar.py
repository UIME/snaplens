from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPoint, QRect, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QImage, QMouseEvent
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .. import config as config_mod
from .. import screen_capture
from ..capture import (
    capture_active_tab_cdp,
    capture_full_page,
    capture_with_profile,
    is_cdp_alive,
    launch_debuggable_chrome,
    open_profile_for_login,
)
from ..drive import DriveAuthError, DriveClient
from ..utils import (
    chrome_b_profile_dir,
    default_screenshot_name,
    find_client_secret,
    screenshots_dir,
)
from .analyze_dialog import AnalyzeDialog
from .folder_picker import FolderPickerDialog
from .help_dialog import HelpDialog
from .oauth_wizard import OAuthWizardDialog
from .preview_dialog import PreviewDialog
from .region_overlay import RegionOverlay
from .window_picker import WindowPickerDialog


PANEL_QSS = """
QWidget#Toolbar {
    background-color: #1f1f24;
    border: 1px solid #3a3a44;
    border-radius: 10px;
}
QLabel { color: #d8d8df; font-size: 12px; }
QLabel#PathLabel { color: #9aa3b2; font-size: 11px; }
QLabel#StatusLabel { color: #7aa3ff; font-size: 11px; }
QLineEdit {
    background: #15151a; color: #ececf1;
    border: 1px solid #3a3a44; border-radius: 6px;
    padding: 4px 8px; selection-background-color: #3b6cf1;
}
QPushButton {
    background: #2a2a32; color: #ececf1;
    border: 1px solid #3a3a44; border-radius: 6px;
    padding: 5px 10px; font-size: 12px;
}
QPushButton:hover { background: #34343d; }
QPushButton:pressed { background: #1d1d22; }
QPushButton#Primary { background: #3b6cf1; border-color: #3b6cf1; color: white; }
QPushButton#Primary:hover { background: #4f7df3; }
QPushButton#TitleBtn {
    background: transparent; border: none; color: #9aa3b2;
    padding: 0px 6px; font-size: 14px;
}
QPushButton#TitleBtn:hover { color: #ececf1; }
QPushButton#Close { background: transparent; border: none; color: #9aa3b2; padding: 0px 6px; }
QPushButton#Close:hover { color: #ff7676; }
QPushButton#Mini {
    padding: 4px 8px; font-size: 13px;
}
QCheckBox { color: #d8d8df; font-size: 12px; }
"""


# ---------------- Workers ------------------------------------------------


class _CaptureWorker(QThread):
    finished_path = Signal(str)
    failed = Signal(str)

    def __init__(
        self,
        url: str,
        output: Path,
        vw: int,
        vh: int,
        dsf: float,
        auto_dismiss: bool = True,
    ):
        super().__init__()
        self.url = url
        self.output = output
        self.vw = vw
        self.vh = vh
        self.dsf = dsf
        self.auto_dismiss = auto_dismiss

    def run(self) -> None:
        try:
            capture_full_page(
                url=self.url,
                output_path=self.output,
                viewport_width=self.vw,
                viewport_height=self.vh,
                device_scale_factor=self.dsf,
                auto_dismiss=self.auto_dismiss,
            )
            self.finished_path.emit(str(self.output))
        except Exception as e:
            self.failed.emit(f"{type(e).__name__}: {e}")


class _ProfileCaptureWorker(QThread):
    finished_path = Signal(str)
    failed = Signal(str)

    def __init__(
        self,
        url: str,
        output: Path,
        profile_dir: Path,
        vw: int,
        vh: int,
        dsf: float,
        auto_dismiss: bool = True,
    ):
        super().__init__()
        self.url = url
        self.output = output
        self.profile_dir = profile_dir
        self.vw = vw
        self.vh = vh
        self.dsf = dsf
        self.auto_dismiss = auto_dismiss

    def run(self) -> None:
        try:
            capture_with_profile(
                url=self.url,
                output_path=self.output,
                profile_dir=self.profile_dir,
                viewport_width=self.vw,
                viewport_height=self.vh,
                device_scale_factor=self.dsf,
                auto_dismiss=self.auto_dismiss,
            )
            self.finished_path.emit(str(self.output))
        except Exception as e:
            self.failed.emit(f"{type(e).__name__}: {e}")


class _CDPCaptureWorker(QThread):
    finished_path = Signal(str)
    failed = Signal(str)

    def __init__(self, output: Path, port: int, vh: int, auto_dismiss: bool):
        super().__init__()
        self.output = output
        self.port = port
        self.vh = vh
        self.auto_dismiss = auto_dismiss

    def run(self) -> None:
        try:
            capture_active_tab_cdp(
                output_path=self.output,
                port=self.port,
                viewport_height=self.vh,
                auto_dismiss=self.auto_dismiss,
            )
            self.finished_path.emit(str(self.output))
        except Exception as e:
            self.failed.emit(f"{type(e).__name__}: {e}")


class _ProfileLoginWorker(QThread):
    done = Signal()
    failed = Signal(str)

    def __init__(self, profile_dir: Path):
        super().__init__()
        self.profile_dir = profile_dir

    def run(self) -> None:
        try:
            open_profile_for_login(self.profile_dir)
            self.done.emit()
        except Exception as e:
            self.failed.emit(f"{type(e).__name__}: {e}")


class _UploadWorker(QThread):
    done = Signal(dict)
    failed = Signal(str)

    def __init__(self, drive: DriveClient, file_path: Path, folder_id: str | None):
        super().__init__()
        self.drive = drive
        self.file_path = file_path
        self.folder_id = folder_id

    def run(self) -> None:
        try:
            res = self.drive.upload(self.file_path, self.folder_id)
            self.done.emit(res)
        except Exception as e:
            self.failed.emit(f"{type(e).__name__}: {e}")


class _SimpleWorker(QThread):
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn, *args, **kwargs):
        super().__init__()
        self._fn = fn
        self._args = args
        self._kwargs = kwargs

    def run(self) -> None:
        try:
            self.done.emit(self._fn(*self._args, **self._kwargs))
        except Exception as e:
            self.failed.emit(f"{type(e).__name__}: {e}")


# ---------------- Toolbar ------------------------------------------------


FULL_WIDTH = 460
FULL_HEIGHT = 285
MINI_WIDTH = 320
MINI_HEIGHT = 44


class Toolbar(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("Toolbar")
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground, False)
        self.setStyleSheet(PANEL_QSS)

        self.cfg = config_mod.get()
        self.drive: DriveClient | None = None
        self.last_screenshot: Path | None = None
        self.last_uploaded_id: str | None = None
        self.last_uploaded_link: str | None = None
        self._workers: list[QThread] = []
        self._chrome_proc = None
        self._drag_pos: QPoint | None = None
        self._region_overlay: RegionOverlay | None = None
        self._help_dialog: HelpDialog | None = None

        self._build_ui()
        self._restore_position()

        if self.cfg.panel_minimized:
            self._apply_minimized()
        else:
            self._apply_expanded()

    # ----- UI -----

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 8, 10, 10)
        outer.setSpacing(6)

        self._stack = QStackedWidget(self)
        self._stack.addWidget(self._build_full_panel())
        self._stack.addWidget(self._build_mini_panel())
        outer.addWidget(self._stack)

        self._update_action_buttons()

    def _build_full_panel(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(6)

        # Title row
        title_row = QHBoxLayout()
        title = QLabel("\U0001f4f8  Snaplens")
        title.setStyleSheet("color: #ececf1; font-weight: 600;")
        title_row.addWidget(title)
        title_row.addStretch(1)

        min_btn = QPushButton("—")  # em dash
        min_btn.setObjectName("TitleBtn")
        min_btn.setFixedWidth(22)
        min_btn.setToolTip("Minimize")
        min_btn.clicked.connect(self._toggle_minimized)
        title_row.addWidget(min_btn)

        self.analyze_title_btn = QPushButton("\U0001f916")
        self.analyze_title_btn.setObjectName("TitleBtn")
        self.analyze_title_btn.setFixedWidth(26)
        self.analyze_title_btn.setToolTip("Analyze last screenshot with Gemini AI")
        self.analyze_title_btn.clicked.connect(self.on_analyze)
        title_row.addWidget(self.analyze_title_btn)

        help_btn = QPushButton("?")
        help_btn.setObjectName("TitleBtn")
        help_btn.setFixedWidth(22)
        help_btn.setToolTip("Help & instructions")
        help_btn.clicked.connect(self.show_help)
        title_row.addWidget(help_btn)

        close_btn = QPushButton("✕")
        close_btn.setObjectName("Close")
        close_btn.setFixedWidth(22)
        close_btn.setToolTip("Hide panel (still in tray)")
        close_btn.clicked.connect(self.hide)
        title_row.addWidget(close_btn)
        v.addLayout(title_row)

        # URL row
        url_row = QHBoxLayout()
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("https://example.com")
        self.url_input.setText(self.cfg.last_url)
        self.url_input.returnPressed.connect(self.on_capture)
        url_row.addWidget(self.url_input, 1)
        v.addLayout(url_row)

        # Web capture row
        web_row = QHBoxLayout()
        self.capture_btn = QPushButton("\U0001f4f7  URL")
        self.capture_btn.setObjectName("Primary")
        self.capture_btn.setToolTip("Capture URL via headless Chromium (no logins)")
        self.capture_btn.clicked.connect(self.on_capture)
        self.capture_my_chrome_btn = QPushButton("\U0001f310  My Chrome")
        self.capture_my_chrome_btn.setToolTip(
            "Capture URL via persistent profile (uses your logins). "
            "First time, click Help → Setup my Chrome to log in."
        )
        self.capture_my_chrome_btn.clicked.connect(self.on_capture_my_chrome)
        self.capture_active_tab_btn = QPushButton("\U0001f4cc  Active tab")
        self.capture_active_tab_btn.setToolTip(
            "Capture the active tab in the debuggable Chrome you launched via Help → Launch CDP Chrome"
        )
        self.capture_active_tab_btn.clicked.connect(self.on_capture_active_tab)
        web_row.addWidget(self.capture_btn)
        web_row.addWidget(self.capture_my_chrome_btn)
        web_row.addWidget(self.capture_active_tab_btn)
        v.addLayout(web_row)

        # Screen capture row
        screen_row = QHBoxLayout()
        self.region_btn = QPushButton("✂  Region")
        self.region_btn.setToolTip("Drag a rectangle anywhere on screen")
        self.region_btn.clicked.connect(self.on_capture_region)
        self.window_btn = QPushButton("\U0001f5d6  Window")
        self.window_btn.setToolTip("Pick a window from the list")
        self.window_btn.clicked.connect(self.on_capture_window)
        screen_row.addWidget(self.region_btn)
        screen_row.addWidget(self.window_btn)
        screen_row.addStretch(1)
        v.addLayout(screen_row)

        # Options row
        opts_row = QHBoxLayout()
        self.dismiss_check = QCheckBox("Auto-dismiss popups (URL modes)")
        self.dismiss_check.setChecked(bool(self.cfg.auto_dismiss_popups))
        self.dismiss_check.toggled.connect(self._on_dismiss_toggled)
        opts_row.addWidget(self.dismiss_check)
        opts_row.addStretch(1)
        v.addLayout(opts_row)

        # Folder row
        folder_row = QHBoxLayout()
        folder_row.addWidget(QLabel("Folder:"))
        self.folder_label = QLabel(self.cfg.target_folder_path or "My Drive")
        self.folder_label.setObjectName("PathLabel")
        self.folder_label.setToolTip(self.cfg.target_folder_path or "My Drive")
        change_btn = QPushButton("Change…")
        change_btn.clicked.connect(self.on_change_folder)
        folder_row.addWidget(self.folder_label, 1)
        folder_row.addWidget(change_btn)
        v.addLayout(folder_row)

        # Action row
        action_row = QHBoxLayout()
        self.preview_btn = QPushButton("\U0001f441 Preview")
        self.preview_btn.setToolTip("Open the last screenshot in a preview window")
        self.preview_btn.clicked.connect(self.on_preview)
        self.upload_btn = QPushButton("⬆ Upload")
        self.upload_btn.clicked.connect(self.on_upload)
        self.copy_link_btn = QPushButton("\U0001f517 Link")
        self.copy_link_btn.clicked.connect(self.on_copy_link)
        self.copy_img_btn = QPushButton("\U0001f4cb Image")
        self.copy_img_btn.clicked.connect(self.on_copy_image)
        self.download_btn = QPushButton("⬇ Download")
        self.download_btn.clicked.connect(self.on_download)
        action_row.addWidget(self.preview_btn)
        action_row.addWidget(self.upload_btn)
        action_row.addWidget(self.copy_link_btn)
        action_row.addWidget(self.copy_img_btn)
        action_row.addWidget(self.download_btn)
        v.addLayout(action_row)

        # Status
        self.status = QLabel("Ready.")
        self.status.setObjectName("StatusLabel")
        v.addWidget(self.status)

        return page

    def _build_mini_panel(self) -> QWidget:
        page = QWidget()
        h = QHBoxLayout(page)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(4)

        title = QLabel("\U0001f4f8")
        title.setStyleSheet("color: #ececf1; font-size: 14px;")
        h.addWidget(title)

        mini_url = QPushButton("\U0001f4f7")
        mini_url.setObjectName("Mini")
        mini_url.setFixedWidth(34)
        mini_url.setToolTip("Capture URL (uses URL field — expand panel to type)")
        mini_url.clicked.connect(self._on_mini_capture_url)
        h.addWidget(mini_url)

        mini_region = QPushButton("✂")
        mini_region.setObjectName("Mini")
        mini_region.setFixedWidth(28)
        mini_region.setToolTip("Capture region")
        mini_region.clicked.connect(self.on_capture_region)
        h.addWidget(mini_region)

        mini_window = QPushButton("\U0001f5d6")
        mini_window.setObjectName("Mini")
        mini_window.setFixedWidth(34)
        mini_window.setToolTip("Capture window")
        mini_window.clicked.connect(self.on_capture_window)
        h.addWidget(mini_window)

        mini_active = QPushButton("\U0001f4cc")
        mini_active.setObjectName("Mini")
        mini_active.setFixedWidth(34)
        mini_active.setToolTip("Capture active tab (CDP)")
        mini_active.clicked.connect(self.on_capture_active_tab)
        h.addWidget(mini_active)

        mini_upload = QPushButton("⬆")
        mini_upload.setObjectName("Mini")
        mini_upload.setFixedWidth(28)
        mini_upload.setToolTip("Upload last")
        mini_upload.clicked.connect(self.on_upload)
        h.addWidget(mini_upload)

        h.addStretch(1)

        expand_btn = QPushButton("□")
        expand_btn.setObjectName("TitleBtn")
        expand_btn.setFixedWidth(22)
        expand_btn.setToolTip("Expand panel")
        expand_btn.clicked.connect(self._toggle_minimized)
        h.addWidget(expand_btn)

        close_btn = QPushButton("✕")
        close_btn.setObjectName("Close")
        close_btn.setFixedWidth(22)
        close_btn.setToolTip("Hide panel")
        close_btn.clicked.connect(self.hide)
        h.addWidget(close_btn)

        return page

    def _update_action_buttons(self) -> None:
        has_local = self.last_screenshot is not None and self.last_screenshot.is_file()
        has_remote = self.last_uploaded_id is not None
        self.preview_btn.setEnabled(has_local)
        self.upload_btn.setEnabled(has_local)
        self.copy_img_btn.setEnabled(has_local)
        self.copy_link_btn.setEnabled(has_remote)
        self.download_btn.setEnabled(has_remote)
        if hasattr(self, "analyze_title_btn"):
            self.analyze_title_btn.setEnabled(has_local)

    def _restore_position(self) -> None:
        if self.cfg.panel_pos_x >= 0 and self.cfg.panel_pos_y >= 0:
            self.move(self.cfg.panel_pos_x, self.cfg.panel_pos_y)
            return
        screen = QGuiApplication.primaryScreen().availableGeometry()
        x = screen.right() - FULL_WIDTH - 24
        y = screen.top() + 60
        self.move(x, y)

    def closeEvent(self, event):
        self._save_state()
        super().closeEvent(event)

    def _save_state(self) -> None:
        self.cfg.panel_pos_x = self.x()
        self.cfg.panel_pos_y = self.y()
        self.cfg.last_url = self.url_input.text().strip()
        config_mod.save(self.cfg)

    def _on_dismiss_toggled(self, checked: bool) -> None:
        self.cfg.auto_dismiss_popups = bool(checked)
        config_mod.save(self.cfg)

    # ----- Minimize / expand -----

    def _toggle_minimized(self) -> None:
        if self.cfg.panel_minimized:
            self._apply_expanded()
        else:
            self._apply_minimized()

    def _apply_minimized(self) -> None:
        self.cfg.panel_minimized = True
        config_mod.save(self.cfg)
        self._stack.setCurrentIndex(1)
        self.setFixedSize(MINI_WIDTH, MINI_HEIGHT)

    def _apply_expanded(self) -> None:
        self.cfg.panel_minimized = False
        config_mod.save(self.cfg)
        self._stack.setCurrentIndex(0)
        self.setMinimumSize(FULL_WIDTH, FULL_HEIGHT)
        self.setMaximumSize(16777215, 16777215)
        self.resize(FULL_WIDTH, FULL_HEIGHT)

    def _on_mini_capture_url(self) -> None:
        if not self.url_input.text().strip():
            self._apply_expanded()
            self._set_status("Type a URL, then press Capture.", error=True)
            return
        self.on_capture()

    # ----- Drag to move (frameless) -----

    def mousePressEvent(self, e: QMouseEvent) -> None:
        if e.button() == Qt.LeftButton:
            self._drag_pos = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
            e.accept()

    def mouseMoveEvent(self, e: QMouseEvent) -> None:
        if self._drag_pos is not None and e.buttons() & Qt.LeftButton:
            self.move(e.globalPosition().toPoint() - self._drag_pos)
            e.accept()

    def mouseReleaseEvent(self, e: QMouseEvent) -> None:
        self._drag_pos = None
        e.accept()

    # ----- Drive bootstrap -----

    def _ensure_drive(self) -> bool:
        if self.drive is not None:
            return True
        secret = find_client_secret()
        if secret is None:
            box = QMessageBox(self)
            box.setWindowTitle("Google Drive — first-time setup")
            box.setIcon(QMessageBox.Information)
            box.setText(
                "Google Drive needs your own OAuth client (~5 minute one-time setup)."
            )
            box.setInformativeText(
                "Open the wizard — it walks you through 4 Google Cloud Console "
                "pages and lets you drop the downloaded JSON in."
            )
            wizard_btn = box.addButton("Open OAuth wizard", QMessageBox.AcceptRole)
            box.addButton("Cancel", QMessageBox.RejectRole)
            box.exec()
            if box.clickedButton() is wizard_btn:
                self.show_oauth_wizard()
            return False
        from ..config import token_path

        self.drive = DriveClient(secret, token_path())
        try:
            self.drive.authenticate()
        except DriveAuthError as e:
            QMessageBox.warning(self, "Drive auth", str(e))
            self.drive = None
            return False
        except Exception as e:
            QMessageBox.warning(self, "Drive auth", f"{type(e).__name__}: {e}")
            self.drive = None
            return False
        return True

    # ----- Help -----

    def show_help(self) -> None:
        if self._help_dialog is None:
            self._help_dialog = HelpDialog(parent=self)
            self._help_dialog.setup_my_chrome_clicked.connect(self.on_setup_my_chrome)
            self._help_dialog.launch_cdp_chrome_clicked.connect(self.on_launch_cdp_chrome)
            self._help_dialog.sign_out_drive_clicked.connect(self.on_sign_out_drive)
            self._help_dialog.switch_drive_account_clicked.connect(self.on_switch_drive_account)
            self._help_dialog.oauth_wizard_clicked.connect(self.show_oauth_wizard)
        self._refresh_drive_account_label()
        self._help_dialog.show()
        self._help_dialog.raise_()

    def show_oauth_wizard(self) -> None:
        dlg = OAuthWizardDialog(parent=self)
        dlg.finished_with_secret.connect(lambda _p: self._set_status("OAuth client saved. Click Change folder or Upload to sign in."))
        dlg.exec()

    def _refresh_drive_account_label(self) -> None:
        if self._help_dialog is None:
            return
        email = ""
        if self.drive is not None:
            try:
                email = self.drive.get_user_email()
            except Exception:
                email = ""
        self._help_dialog.set_drive_account(email)

    def on_sign_out_drive(self) -> None:
        if self.drive is None:
            self._set_status("Not signed in.")
            self._refresh_drive_account_label()
            return
        try:
            self.drive.sign_out()
        except Exception as e:
            self._set_status(f"Sign-out failed: {e}", error=True)
            return
        self.drive = None
        self._refresh_drive_account_label()
        self._set_status("Signed out of Google Drive.")

    def on_switch_drive_account(self) -> None:
        secret = find_client_secret()
        if secret is None:
            self._set_status("client_secret.json not found.", error=True)
            return
        from ..config import token_path

        if self.drive is None:
            self.drive = DriveClient(secret, token_path())
        self._set_status("Switching account... opening Google sign-in.")
        worker = _SimpleWorker(self.drive.switch_account)
        worker.done.connect(lambda _r: self._on_switched())
        worker.failed.connect(lambda m: self._set_status(f"Switch failed: {m}", error=True))
        worker.finished.connect(lambda: self._workers.remove(worker))
        self._workers.append(worker)
        worker.start()

    def _on_switched(self) -> None:
        self._refresh_drive_account_label()
        try:
            email = self.drive.get_user_email() if self.drive else ""
        except Exception:
            email = ""
        self._set_status(f"Signed in as {email}." if email else "Signed in.")

    def on_setup_my_chrome(self) -> None:
        self._set_status("Opening Chrome profile for login... close the window when done.")
        worker = _ProfileLoginWorker(chrome_b_profile_dir())
        worker.done.connect(lambda: self._set_status("Profile is set up. You can now use Capture via my Chrome."))
        worker.failed.connect(lambda m: self._set_status(f"Setup failed: {m}", error=True))
        worker.finished.connect(lambda: self._workers.remove(worker))
        self._workers.append(worker)
        worker.start()

    def on_launch_cdp_chrome(self) -> None:
        if is_cdp_alive(self.cfg.cdp_port):
            self._set_status(f"Debuggable Chrome already running on port {self.cfg.cdp_port}.")
            return
        try:
            self._chrome_proc = launch_debuggable_chrome(port=self.cfg.cdp_port)
        except FileNotFoundError as e:
            self._set_status(f"Could not find Chrome: {e}", error=True)
            return
        except Exception as e:
            self._set_status(f"Launch failed: {type(e).__name__}: {e}", error=True)
            return
        self._set_status(f"Chrome launching, waiting for port {self.cfg.cdp_port}...")
        self._cdp_poll_attempts = 0
        if not hasattr(self, "_cdp_poll_timer") or self._cdp_poll_timer is None:
            self._cdp_poll_timer = QTimer(self)
            self._cdp_poll_timer.timeout.connect(self._poll_cdp_alive)
        self._cdp_poll_timer.start(500)

    def _poll_cdp_alive(self) -> None:
        self._cdp_poll_attempts = getattr(self, "_cdp_poll_attempts", 0) + 1
        if is_cdp_alive(self.cfg.cdp_port):
            self._cdp_poll_timer.stop()
            self._set_status(
                f"✔ Chrome ready on port {self.cfg.cdp_port}. Browse to a tab, then click Active tab."
            )
            return
        if self._cdp_poll_attempts >= 30:  # 15 seconds
            self._cdp_poll_timer.stop()
            self._set_status(
                f"Chrome started but didn't expose port {self.cfg.cdp_port} within 15s. "
                "Check that no other instance is using this port.",
                error=True,
            )

    # ----- Capture: URL (headless) -----

    def on_capture(self) -> None:
        url = self.url_input.text().strip()
        if not url:
            self._set_status("Enter a URL first.", error=True)
            return
        if not (url.startswith("http://") or url.startswith("https://")):
            url = "https://" + url
            self.url_input.setText(url)

        out = screenshots_dir() / default_screenshot_name(url)
        self._set_status("Capturing... headless browser is loading the page.")
        self.capture_btn.setEnabled(False)

        worker = _CaptureWorker(
            url=url,
            output=out,
            vw=self.cfg.viewport_width,
            vh=self.cfg.viewport_height,
            dsf=self.cfg.device_scale_factor,
            auto_dismiss=bool(self.cfg.auto_dismiss_popups),
        )
        worker.finished_path.connect(self._on_captured)
        worker.failed.connect(self._on_capture_failed)
        worker.finished.connect(lambda: self._workers.remove(worker))
        self._workers.append(worker)
        worker.start()

    def _on_captured(self, path: str) -> None:
        self.capture_btn.setEnabled(True)
        self.last_screenshot = Path(path)
        self.last_uploaded_id = None
        self.last_uploaded_link = None
        self._update_action_buttons()
        self._set_status(f"Saved: {Path(path).name}")
        self.cfg.last_url = self.url_input.text().strip()
        config_mod.save(self.cfg)

    def _on_capture_failed(self, msg: str) -> None:
        self.capture_btn.setEnabled(True)
        self._set_status(f"Capture failed: {msg}", error=True)

    # ----- Capture: My Chrome (Mode B) -----

    def on_capture_my_chrome(self) -> None:
        url = self.url_input.text().strip()
        if not url:
            self._set_status("Enter a URL first.", error=True)
            return
        if not (url.startswith("http://") or url.startswith("https://")):
            url = "https://" + url
            self.url_input.setText(url)

        out = screenshots_dir() / default_screenshot_name(url)
        self._set_status("Capturing via your Chrome profile...")
        self.capture_my_chrome_btn.setEnabled(False)

        worker = _ProfileCaptureWorker(
            url=url,
            output=out,
            profile_dir=chrome_b_profile_dir(),
            vw=self.cfg.viewport_width,
            vh=self.cfg.viewport_height,
            dsf=self.cfg.device_scale_factor,
            auto_dismiss=bool(self.cfg.auto_dismiss_popups),
        )
        worker.finished_path.connect(self._on_my_chrome_captured)
        worker.failed.connect(self._on_my_chrome_failed)
        worker.finished.connect(lambda: self._workers.remove(worker))
        self._workers.append(worker)
        worker.start()

    def _on_my_chrome_captured(self, path: str) -> None:
        self.capture_my_chrome_btn.setEnabled(True)
        self.last_screenshot = Path(path)
        self.last_uploaded_id = None
        self.last_uploaded_link = None
        self._update_action_buttons()
        self._set_status(f"Saved: {Path(path).name}")
        self.cfg.last_url = self.url_input.text().strip()
        config_mod.save(self.cfg)

    def _on_my_chrome_failed(self, msg: str) -> None:
        self.capture_my_chrome_btn.setEnabled(True)
        self._set_status(f"My Chrome capture failed: {msg}", error=True)

    # ----- Capture: Active tab (Mode A, CDP) -----

    def on_capture_active_tab(self) -> None:
        if not is_cdp_alive(self.cfg.cdp_port):
            box = QMessageBox(self)
            box.setWindowTitle("Active tab capture")
            box.setIcon(QMessageBox.Information)
            box.setText(f"No debuggable Chrome running on port {self.cfg.cdp_port}.")
            box.setInformativeText(
                "Snaplens needs to launch a separate Chrome instance with the "
                "remote-debugging port enabled. It uses your installed Chrome "
                "but a separate profile, so it won't conflict with your normal "
                "browsing.\n\nLaunch it now?"
            )
            launch_btn = box.addButton("Launch CDP Chrome", QMessageBox.AcceptRole)
            box.addButton("Cancel", QMessageBox.RejectRole)
            box.exec()
            if box.clickedButton() is launch_btn:
                self.on_launch_cdp_chrome()
            return
        out = screenshots_dir() / default_screenshot_name("active_tab")
        self._set_status("Capturing active tab via CDP...")
        self.capture_active_tab_btn.setEnabled(False)

        worker = _CDPCaptureWorker(
            output=out,
            port=self.cfg.cdp_port,
            vh=self.cfg.viewport_height,
            auto_dismiss=bool(self.cfg.auto_dismiss_popups),
        )
        worker.finished_path.connect(self._on_active_tab_captured)
        worker.failed.connect(self._on_active_tab_failed)
        worker.finished.connect(lambda: self._workers.remove(worker))
        self._workers.append(worker)
        worker.start()

    def _on_active_tab_captured(self, path: str) -> None:
        self.capture_active_tab_btn.setEnabled(True)
        self.last_screenshot = Path(path)
        self.last_uploaded_id = None
        self.last_uploaded_link = None
        self._update_action_buttons()
        self._set_status(f"Saved: {Path(path).name}")

    def _on_active_tab_failed(self, msg: str) -> None:
        self.capture_active_tab_btn.setEnabled(True)
        self._set_status(f"Active tab capture failed: {msg}", error=True)

    # ----- Drive ops -----

    def on_change_folder(self) -> None:
        if not self._ensure_drive():
            return
        dlg = FolderPickerDialog(self.drive, self.cfg.target_folder_id, parent=self)
        if dlg.exec() == dlg.DialogCode.Accepted and dlg.selected_id:
            self.cfg.target_folder_id = (
                None if dlg.selected_id == "root" else dlg.selected_id
            )
            self.cfg.target_folder_path = dlg.selected_path
            config_mod.save(self.cfg)
            self.folder_label.setText(self.cfg.target_folder_path)
            self.folder_label.setToolTip(self.cfg.target_folder_path)
            self._set_status(f"Folder set: {self.cfg.target_folder_path}")

    def on_upload(self) -> None:
        if self.last_screenshot is None or not self.last_screenshot.is_file():
            self._set_status("Capture something first.", error=True)
            return
        if not self._ensure_drive():
            return
        self._set_status("Uploading to Drive...")
        self.upload_btn.setEnabled(False)
        worker = _UploadWorker(self.drive, self.last_screenshot, self.cfg.target_folder_id)
        worker.done.connect(self._on_uploaded)
        worker.failed.connect(self._on_upload_failed)
        worker.finished.connect(lambda: self._workers.remove(worker))
        self._workers.append(worker)
        worker.start()

    def _on_uploaded(self, res: dict) -> None:
        self.last_uploaded_id = res.get("id")
        self.last_uploaded_link = res.get("webViewLink")
        self._update_action_buttons()
        self._set_status(f"Uploaded: {res.get('name', '?')}")

    def _on_upload_failed(self, msg: str) -> None:
        self.upload_btn.setEnabled(True)
        self._update_action_buttons()
        self._set_status(f"Upload failed: {msg}", error=True)

    def on_copy_link(self) -> None:
        if not self.last_uploaded_id:
            return
        if not self._ensure_drive():
            return
        self._set_status("Generating share link...")
        worker = _SimpleWorker(self.drive.get_share_link, self.last_uploaded_id)
        worker.done.connect(self._on_share_link)
        worker.failed.connect(lambda m: self._set_status(f"Share failed: {m}", error=True))
        worker.finished.connect(lambda: self._workers.remove(worker))
        self._workers.append(worker)
        worker.start()

    def _on_share_link(self, link) -> None:
        link = str(link or "")
        if not link:
            self._set_status("No link returned.", error=True)
            return
        QApplication.clipboard().setText(link)
        self.last_uploaded_link = link
        self._set_status("Link copied to clipboard.")

    def on_preview(self) -> None:
        if self.last_screenshot is None or not self.last_screenshot.is_file():
            self._set_status("Capture something first.", error=True)
            return
        dlg = PreviewDialog(self.last_screenshot, parent=self)
        dlg.show()

    def on_analyze(self) -> None:
        if self.last_screenshot is None or not self.last_screenshot.is_file():
            self._set_status("Capture something first, then analyze it.", error=True)
            return
        dlg = AnalyzeDialog(self.last_screenshot, parent=self)
        dlg.show()

    def on_copy_image(self) -> None:
        if self.last_screenshot is None or not self.last_screenshot.is_file():
            return
        img = QImage(str(self.last_screenshot))
        if img.isNull():
            self._set_status("Failed to load image.", error=True)
            return
        QApplication.clipboard().setImage(img)
        self._set_status("Image copied to clipboard.")

    def on_download(self) -> None:
        if not self.last_uploaded_id:
            return
        if not self._ensure_drive():
            return
        suggested = self.last_screenshot.name if self.last_screenshot else "screenshot.png"
        dest, _ = QFileDialog.getSaveFileName(self, "Download as", suggested, "PNG (*.png)")
        if not dest:
            return
        self._set_status("Downloading from Drive...")
        worker = _SimpleWorker(self.drive.download, self.last_uploaded_id, dest)
        worker.done.connect(lambda p: self._set_status(f"Downloaded: {p}"))
        worker.failed.connect(lambda m: self._set_status(f"Download failed: {m}", error=True))
        worker.finished.connect(lambda: self._workers.remove(worker))
        self._workers.append(worker)
        worker.start()

    # ----- Region capture -----

    def on_capture_region(self) -> None:
        if self._region_overlay is not None:
            return
        self.hide()
        QApplication.processEvents()
        screen = self.screen() or QGuiApplication.primaryScreen()
        overlay = RegionOverlay(screen)
        overlay.captured.connect(self._on_region_captured)
        overlay.cancelled.connect(self._on_region_cancelled)
        overlay.destroyed.connect(self._on_overlay_destroyed)
        self._region_overlay = overlay
        QTimer.singleShot(120, overlay.show_on_screen)

    def _on_region_captured(self, rect: QRect, screen) -> None:
        out = screenshots_dir() / default_screenshot_name("region")
        try:
            screen_capture.capture_region_on_screen(
                screen, rect.x(), rect.y(), rect.width(), rect.height(), out
            )
        except Exception as e:
            self._set_status(f"Region capture failed: {type(e).__name__}: {e}", error=True)
            self.show()
            return
        self.last_screenshot = out
        self.last_uploaded_id = None
        self.last_uploaded_link = None
        self.show()
        self._update_action_buttons()
        self._set_status(f"Saved: {out.name}")

    def _on_region_cancelled(self) -> None:
        self.show()
        self._set_status("Region capture cancelled.")

    def _on_overlay_destroyed(self, *_args) -> None:
        self._region_overlay = None

    # ----- Window capture -----

    def on_capture_window(self) -> None:
        windows = screen_capture.list_windows()
        own_titles = {"Snaplens", self.windowTitle()}
        windows = [w for w in windows if w["title"] not in own_titles]
        dlg = WindowPickerDialog(windows, parent=self)
        if dlg.exec() != dlg.DialogCode.Accepted or not dlg.selected:
            return
        sel = dlg.selected
        screen_capture.activate_window(sel["title"])
        self.hide()
        QApplication.processEvents()
        QTimer.singleShot(350, lambda: self._do_capture_window(sel))

    def _do_capture_window(self, sel: dict) -> None:
        out = screenshots_dir() / default_screenshot_name("window")
        try:
            screen_capture.capture_absolute_rect(
                sel["left"], sel["top"], sel["width"], sel["height"], out
            )
        except Exception as e:
            self._set_status(f"Window capture failed: {type(e).__name__}: {e}", error=True)
            self.show()
            return
        self.last_screenshot = out
        self.last_uploaded_id = None
        self.last_uploaded_link = None
        self.show()
        self._update_action_buttons()
        self._set_status(f"Saved: {out.name}")

    # ----- Hotkey-friendly entry points -----

    def trigger_capture(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()
        self.on_capture()

    def trigger_upload(self) -> None:
        self.show()
        self.raise_()
        self.on_upload()

    def trigger_change_folder(self) -> None:
        self.show()
        self.raise_()
        self.on_change_folder()

    # ----- Status helper -----

    def _set_status(self, text: str, error: bool = False) -> None:
        color = "#ff8a8a" if error else "#7aa3ff"
        self.status.setStyleSheet(f"color: {color}; font-size: 11px;")
        self.status.setText(text)
