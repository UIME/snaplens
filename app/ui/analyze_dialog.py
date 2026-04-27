from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QFont, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .. import config as config_mod
from ..vision import (
    AVAILABLE_MODELS,
    DEFAULT_MODEL,
    PROMPT_TEMPLATES,
    VisionError,
    analyze_image,
)


class _AnalyzeWorker(QThread):
    done = Signal(str)
    failed = Signal(str)

    def __init__(self, image_path: Path, prompt: str, api_key: str, model_name: str):
        super().__init__()
        self.image_path = image_path
        self.prompt = prompt
        self.api_key = api_key
        self.model_name = model_name

    def run(self) -> None:
        try:
            result = analyze_image(
                image_path=self.image_path,
                prompt=self.prompt,
                api_key=self.api_key,
                model_name=self.model_name,
            )
            self.done.emit(result)
        except VisionError as e:
            self.failed.emit(str(e))
        except Exception as e:
            self.failed.emit(f"{type(e).__name__}: {e}")


class AnalyzeDialog(QDialog):
    def __init__(self, image_path: Path, parent=None):
        super().__init__(parent)
        self.image_path = Path(image_path)
        self.cfg = config_mod.load()
        self._worker: _AnalyzeWorker | None = None

        self.setWindowTitle("Analyze with Gemini")
        self.resize(760, 760)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)

        # Title
        title = QLabel("\U0001f916  Analyze with Gemini")
        f = QFont()
        f.setPointSize(14)
        f.setBold(True)
        title.setFont(f)
        layout.addWidget(title)

        # Image info row with thumbnail
        info_row = QHBoxLayout()
        thumb = QLabel()
        pix = QPixmap(str(self.image_path))
        if not pix.isNull():
            thumb.setPixmap(pix.scaled(96, 96, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        thumb.setFixedSize(96, 96)
        thumb.setStyleSheet("border: 1px solid #3a3a44; border-radius: 4px;")
        info_row.addWidget(thumb)

        info_text = QVBoxLayout()
        size_kb = self.image_path.stat().st_size / 1024.0 if self.image_path.is_file() else 0
        info_text.addWidget(QLabel(f"<b>{self.image_path.name}</b>"))
        info_text.addWidget(
            QLabel(
                f"{pix.width()} × {pix.height()} px  •  {size_kb:.0f} KB"
                if not pix.isNull()
                else "Image not loaded"
            )
        )
        info_text.addWidget(QLabel(str(self.image_path.parent)))
        info_text.addStretch(1)
        info_row.addLayout(info_text, 1)
        layout.addLayout(info_row)

        # API key row
        key_row = QHBoxLayout()
        key_row.addWidget(QLabel("Gemini API key:"))
        self.api_key_input = QLineEdit()
        self.api_key_input.setEchoMode(QLineEdit.Password)
        self.api_key_input.setText(self.cfg.gemini_api_key)
        self.api_key_input.setPlaceholderText("AIza...")
        self.api_key_input.editingFinished.connect(self._save_api_key)
        get_key_btn = QPushButton("Get free key")
        get_key_btn.setToolTip("Open https://aistudio.google.com/apikey")
        get_key_btn.clicked.connect(self._open_api_key_page)
        key_row.addWidget(self.api_key_input, 1)
        key_row.addWidget(get_key_btn)
        layout.addLayout(key_row)

        # Model row
        model_row = QHBoxLayout()
        model_row.addWidget(QLabel("Model:"))
        self.model_combo = QComboBox()
        for value, label in AVAILABLE_MODELS:
            self.model_combo.addItem(label, value)
        # Pre-select saved model.
        for i in range(self.model_combo.count()):
            if self.model_combo.itemData(i) == (self.cfg.gemini_model or DEFAULT_MODEL):
                self.model_combo.setCurrentIndex(i)
                break
        self.model_combo.currentIndexChanged.connect(self._save_model)
        model_row.addWidget(self.model_combo, 1)
        layout.addLayout(model_row)

        # Prompt
        layout.addWidget(QLabel("Prompt:"))
        self.prompt_edit = QTextEdit()
        self.prompt_edit.setPlainText(self.cfg.last_prompt or PROMPT_TEMPLATES[0][1])
        self.prompt_edit.setFixedHeight(96)
        layout.addWidget(self.prompt_edit)

        # Templates
        tpl_row = QHBoxLayout()
        tpl_row.addWidget(QLabel("Templates:"))
        for name, body in PROMPT_TEMPLATES:
            btn = QPushButton(name)
            btn.clicked.connect(lambda _checked=False, b=body: self.prompt_edit.setPlainText(b))
            tpl_row.addWidget(btn)
        tpl_row.addStretch(1)
        layout.addLayout(tpl_row)

        # Run row
        run_row = QHBoxLayout()
        self.run_btn = QPushButton("\U0001f680  Analyze")
        self.run_btn.setDefault(True)
        self.run_btn.clicked.connect(self._on_analyze)
        run_row.addWidget(self.run_btn)
        run_row.addStretch(1)
        self.status = QLabel("")
        self.status.setStyleSheet("color: #9aa3b2; font-size: 11px;")
        run_row.addWidget(self.status)
        layout.addLayout(run_row)

        # Response
        layout.addWidget(QLabel("Response:"))
        self.response_view = QTextEdit()
        self.response_view.setReadOnly(True)
        self.response_view.setPlaceholderText("Gemini's response will appear here.")
        layout.addWidget(self.response_view, 1)

        # Bottom actions
        bottom = QHBoxLayout()
        copy_btn = QPushButton("Copy response")
        copy_btn.clicked.connect(self._copy_response)
        save_btn = QPushButton("Save as .md beside image")
        save_btn.clicked.connect(self._save_response_md)
        save_as_btn = QPushButton("Save as...")
        save_as_btn.clicked.connect(self._save_response_as)
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        bottom.addWidget(copy_btn)
        bottom.addWidget(save_btn)
        bottom.addWidget(save_as_btn)
        bottom.addStretch(1)
        bottom.addWidget(close_btn)
        layout.addLayout(bottom)

    # ----- Slots -----

    def _save_api_key(self) -> None:
        self.cfg.gemini_api_key = self.api_key_input.text().strip()
        config_mod.save(self.cfg)

    def _save_model(self) -> None:
        self.cfg.gemini_model = self.model_combo.currentData()
        config_mod.save(self.cfg)

    def _open_api_key_page(self) -> None:
        QDesktopServices.openUrl(QUrl("https://aistudio.google.com/apikey"))

    def _on_analyze(self) -> None:
        api_key = self.api_key_input.text().strip()
        if not api_key:
            self.status.setText("Enter your Gemini API key first.")
            return
        prompt = self.prompt_edit.toPlainText().strip()
        if not prompt:
            self.status.setText("Prompt is empty.")
            return
        # Persist for next time.
        self.cfg.gemini_api_key = api_key
        self.cfg.last_prompt = prompt
        self.cfg.gemini_model = self.model_combo.currentData() or DEFAULT_MODEL
        config_mod.save(self.cfg)

        self.run_btn.setEnabled(False)
        self.status.setText("Sending image to Gemini...")
        self.response_view.setPlainText("")

        worker = _AnalyzeWorker(
            image_path=self.image_path,
            prompt=prompt,
            api_key=api_key,
            model_name=self.cfg.gemini_model,
        )
        worker.done.connect(self._on_done)
        worker.failed.connect(self._on_failed)
        worker.finished.connect(lambda: setattr(self, "_worker", None))
        self._worker = worker
        worker.start()

    def _on_done(self, text: str) -> None:
        self.run_btn.setEnabled(True)
        self.status.setText("Done.")
        self.response_view.setPlainText(text or "(empty response)")

    def _on_failed(self, msg: str) -> None:
        self.run_btn.setEnabled(True)
        self.status.setText("Failed.")
        self.response_view.setPlainText(f"[error]\n{msg}")

    def _copy_response(self) -> None:
        text = self.response_view.toPlainText()
        if text:
            QApplication.clipboard().setText(text)
            self.status.setText("Response copied to clipboard.")

    def _save_response_md(self) -> None:
        text = self.response_view.toPlainText()
        if not text:
            self.status.setText("Nothing to save.")
            return
        out = self.image_path.with_suffix(".md")
        try:
            out.write_text(
                f"# {self.image_path.name}\n\n"
                f"**Prompt:** {self.prompt_edit.toPlainText().strip()}\n\n"
                f"**Model:** {self.cfg.gemini_model}\n\n---\n\n{text}\n",
                encoding="utf-8",
            )
        except Exception as e:
            self.status.setText(f"Save failed: {e}")
            return
        self.status.setText(f"Saved: {out.name}")

    def _save_response_as(self) -> None:
        text = self.response_view.toPlainText()
        if not text:
            self.status.setText("Nothing to save.")
            return
        suggested = self.image_path.with_suffix(".md").name
        dest, _ = QFileDialog.getSaveFileName(self, "Save response", suggested, "Markdown (*.md);;Text (*.txt)")
        if not dest:
            return
        try:
            Path(dest).write_text(text, encoding="utf-8")
        except Exception as e:
            self.status.setText(f"Save failed: {e}")
            return
        self.status.setText(f"Saved: {Path(dest).name}")
