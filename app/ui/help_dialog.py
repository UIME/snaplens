from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
)


HELP_HTML = """
<style>
  body { font-family: 'Segoe UI', system-ui, sans-serif; font-size: 13px; color: #ececf1; }
  h2   { color: #6f95ff; margin-top: 18px; margin-bottom: 6px; font-size: 15px; }
  h3   { color: #9aa3b2; margin-top: 12px; margin-bottom: 4px; font-size: 13px; }
  code { background: #15151a; padding: 1px 5px; border-radius: 3px; color: #ffd58a; }
  ul   { margin: 4px 0 8px 18px; }
  li   { margin: 3px 0; }
  .muted { color: #9aa3b2; }
</style>

<h2>What this app does</h2>
<p>Capture web pages, regions, or windows on your screen, and upload them to a chosen Google Drive folder with one click. Works on top of any other window.</p>

<h2>Five capture modes</h2>

<h3>📷 Capture URL <span class="muted">(headless)</span></h3>
<ul>
  <li>Type a URL → click <b>Capture URL</b>. App opens it in a hidden Chromium, scrolls to the bottom (lazy-loads), neutralises sticky headers, and saves a single PNG.</li>
  <li>No login state — for public pages.</li>
</ul>

<h3>🌐 Capture via my Chrome <span class="muted">(persistent profile)</span></h3>
<ul>
  <li>Same as Capture URL, but uses an isolated profile that <b>remembers your logins</b>. First time, click <b>Setup my Chrome</b> below to open the profile in a normal window and log into the sites you want.</li>
  <li>Later, captures of those sites work as logged-in user.</li>
</ul>

<h3>📌 Capture active tab <span class="muted">(CDP)</span></h3>
<ul>
  <li>Snapshots whatever tab you're currently looking at in a debuggable Chrome instance. Click <b>Launch CDP Chrome</b> below — it opens a separate Chrome with debug port enabled (separate profile from your main Chrome). Browse to whatever you want, then back to this panel and click 📌.</li>
  <li>Works while the app stays in the background. Don't close that Chrome between captures.</li>
</ul>

<h3>✂ Capture region</h3>
<ul>
  <li>Click → screen darkens with a crosshair cursor → drag a rectangle → release. ESC cancels.</li>
  <li>Captures any app: VS Code, Telegram, Figma, anything.</li>
</ul>

<h3>🗖 Capture window</h3>
<ul>
  <li>Pick a window from the list → captures its bounds.</li>
  <li>On macOS the list is limited; use Capture region as a fallback.</li>
</ul>

<h2>🤖 Analyze with Gemini</h2>
<ul>
  <li>Click the <b>🤖</b> icon in the title bar after capturing something. A dialog opens with the image, a prompt field, and template buttons (<i>Describe</i>, <i>Extract text</i>, <i>Summarize</i>, <i>Find issues</i>, <i>Translate</i>, <i>Code</i>).</li>
  <li>Get a free API key at <a href="https://aistudio.google.com/apikey">aistudio.google.com/apikey</a> — no credit card needed.</li>
  <li>Default model: <b>Gemini 2.5 Flash</b> (free tier: ~10 requests/min, 500/day). Switch to <i>Flash-Lite</i> for higher RPM or <i>Pro</i> for best quality (lower limit).</li>
  <li>Save the response as a <code>.md</code> file beside the image, or copy to clipboard.</li>
</ul>

<h2>Drive operations</h2>
<ul>
  <li><b>Folder:</b> click <b>Change…</b> to browse Drive, drill into folders, or create new ones (custom name or today's date).</li>
  <li><b>⬆ Upload</b>: pushes the last screenshot to the current Drive folder.</li>
  <li><b>🔗 Copy link</b>: makes the file shareable (anyone with link, viewer) and copies the URL.</li>
  <li><b>📋 Copy image</b>: puts the PNG into the system clipboard.</li>
  <li><b>⬇ Download</b>: re-saves the uploaded file from Drive locally.</li>
</ul>

<h2>Hotkeys</h2>
<ul>
  <li><code>Ctrl+Shift+S</code> — Capture URL</li>
  <li><code>Ctrl+Shift+U</code> — Upload last</li>
  <li><code>Ctrl+Shift+F</code> — Change folder</li>
</ul>

<h2>Auto-dismiss popups</h2>
<p>The checkbox affects only URL-based captures (URL / My Chrome / Active tab). It hides cookie banners and modal popups via CSS + a coverage heuristic on fixed/sticky elements. Disable it on a site where it removes legitimate content.</p>

<h2>Where things live</h2>
<ul>
  <li><b>Screenshots:</b> <code>%APPDATA%/Snaplens/screenshots/</code> (Win) or <code>~/Library/Application Support/Snaplens/screenshots/</code> (Mac).</li>
  <li><b>OAuth token:</b> <code>token.json</code> in the same dir. Delete to re-login to Google.</li>
  <li><b>My Chrome profile:</b> <code>chrome_b_profile/</code> in the same dir.</li>
  <li><b>CDP Chrome profile:</b> <code>chrome_cdp_profile/</code> in the same dir.</li>
</ul>

<h2>Troubleshooting</h2>
<ul>
  <li><b>Mac — region capture is black:</b> grant Python <i>Screen Recording</i> permission in System Settings → Privacy & Security, then restart the app.</li>
  <li><b>Active tab capture says "no tabs":</b> click <b>Launch CDP Chrome</b> and keep it open while you capture.</li>
  <li><b>Drive auth fails:</b> delete <code>token.json</code> in the app data dir to retry.</li>
  <li><b>Site looks broken in URL mode:</b> uncheck "Auto-dismiss popups" and try again, or use Capture via my Chrome.</li>
</ul>
"""


class HelpDialog(QDialog):
    setup_my_chrome_clicked = Signal()
    launch_cdp_chrome_clicked = Signal()
    sign_out_drive_clicked = Signal()
    switch_drive_account_clicked = Signal()
    oauth_wizard_clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Snaplens — Help")
        self.resize(720, 700)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)

        title = QLabel("Help & Instructions")
        f = QFont()
        f.setPointSize(14)
        f.setBold(True)
        title.setFont(f)
        layout.addWidget(title)

        # Drive account section
        account_row = QHBoxLayout()
        account_row.addWidget(QLabel("Drive account:"))
        self.account_label = QLabel("not signed in")
        self.account_label.setStyleSheet("color: #6f95ff;")
        account_row.addWidget(self.account_label, 1)
        self.signout_btn = QPushButton("Sign out")
        self.signout_btn.clicked.connect(self.sign_out_drive_clicked.emit)
        self.signout_btn.setEnabled(False)
        self.switch_btn = QPushButton("Switch account")
        self.switch_btn.clicked.connect(self.switch_drive_account_clicked.emit)
        account_row.addWidget(self.signout_btn)
        account_row.addWidget(self.switch_btn)
        layout.addLayout(account_row)

        browser = QTextBrowser()
        browser.setOpenExternalLinks(True)
        browser.setHtml(HELP_HTML)
        layout.addWidget(browser, 1)

        actions = QHBoxLayout()
        wizard_b = QPushButton("\U0001f510  OAuth setup wizard")
        wizard_b.setToolTip("Walk through creating your own Google OAuth client.")
        wizard_b.clicked.connect(self.oauth_wizard_clicked.emit)

        setup_b = QPushButton("\U0001f527  Setup my Chrome (login)")
        setup_b.setToolTip("Open the persistent profile so you can log into sites once.")
        setup_b.clicked.connect(self.setup_my_chrome_clicked.emit)

        launch_a = QPushButton("\U0001f680  Launch CDP Chrome")
        launch_a.setToolTip(
            "Launch your installed Chrome with --remote-debugging-port=9222 "
            "and a separate profile. Required for Capture active tab."
        )
        launch_a.clicked.connect(self.launch_cdp_chrome_clicked.emit)

        close = QPushButton("Close")
        close.clicked.connect(self.accept)

        actions.addWidget(wizard_b)
        actions.addWidget(setup_b)
        actions.addWidget(launch_a)
        actions.addStretch(1)
        actions.addWidget(close)
        layout.addLayout(actions)

    def set_drive_account(self, email: str) -> None:
        if email:
            self.account_label.setText(email)
            self.account_label.setStyleSheet("color: #b9f2c0;")
            self.signout_btn.setEnabled(True)
        else:
            self.account_label.setText("not signed in")
            self.account_label.setStyleSheet("color: #6f95ff;")
            self.signout_btn.setEnabled(False)
