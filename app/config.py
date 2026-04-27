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


_shared: Config | None = None


def load() -> Config:
    """Read config from disk into a fresh Config object (does not touch the singleton)."""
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


def get() -> Config:
    """Return the process-wide singleton config. All UI components must use this
    so that saves from one component are visible to others.
    """
    global _shared
    if _shared is None:
        _shared = load()
    return _shared


def save(cfg: Config | None = None) -> None:
    """Persist `cfg` (or the singleton) to disk.

    If `cfg` is a different instance from the singleton, its values are merged
    into the singleton before writing — that prevents stale in-memory copies
    from clobbering newer fields written by another component.
    """
    global _shared
    if cfg is None:
        cfg = get()
    if _shared is not None and cfg is not _shared:
        for k, v in asdict(cfg).items():
            setattr(_shared, k, v)
        cfg = _shared
    else:
        _shared = cfg
    CONFIG_FILE.write_text(
        json.dumps(asdict(cfg), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def token_path() -> Path:
    return app_data_dir() / "token.json"
