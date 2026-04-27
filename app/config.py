from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .utils import app_data_dir


CONFIG_FILE = app_data_dir() / "config.json"


@dataclass
class Config:
    target_folder_id: str | None = None
    target_folder_path: str = "My Drive"
    last_url: str = ""
    image_format: str = "png"
    viewport_width: int = 1280
    viewport_height: int = 900
    device_scale_factor: float = 2.0
    hotkey_capture: str = "<ctrl>+<shift>+s"
    hotkey_upload: str = "<ctrl>+<shift>+u"
    hotkey_folder: str = "<ctrl>+<shift>+f"
    autostart: bool = False
    auto_dismiss_popups: bool = True
    panel_pos_x: int = -1
    panel_pos_y: int = -1
    panel_minimized: bool = False
    cdp_port: int = 9222
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    last_prompt: str = "Describe this screenshot in detail."
    extra: dict = field(default_factory=dict)


def load() -> Config:
    if not CONFIG_FILE.is_file():
        return Config()
    try:
        data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    except Exception:
        return Config()
    cfg = Config()
    for k, v in data.items():
        if hasattr(cfg, k):
            setattr(cfg, k, v)
    return cfg


def save(cfg: Config) -> None:
    CONFIG_FILE.write_text(
        json.dumps(asdict(cfg), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def token_path() -> Path:
    return app_data_dir() / "token.json"
