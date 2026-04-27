from __future__ import annotations

import os
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse


APP_NAME = "Snaplens"


def app_data_dir() -> Path:
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        base = str(Path.home() / "Library" / "Application Support")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    p = Path(base) / APP_NAME
    p.mkdir(parents=True, exist_ok=True)
    return p


def screenshots_dir() -> Path:
    p = app_data_dir() / "screenshots"
    p.mkdir(parents=True, exist_ok=True)
    return p


def project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def find_client_secret() -> Path | None:
    """Find the Google OAuth client JSON.

    Accepts either the user-renamed `client_secret.json` or the original
    Google download name `client_secret_<id>.apps.googleusercontent.com.json`.
    Searches the project root first, then the app data dir.
    """
    search_dirs = [project_root(), app_data_dir()]
    for d in search_dirs:
        exact = d / "client_secret.json"
        if exact.is_file():
            return exact
    for d in search_dirs:
        matches = sorted(d.glob("client_secret*.apps.googleusercontent.com.json"))
        if matches:
            return matches[0]
        matches = sorted(d.glob("client_secret*.json"))
        if matches:
            return matches[0]
    return None


_safe_re = re.compile(r"[^A-Za-z0-9._-]+")


def safe_filename(s: str, max_len: int = 60) -> str:
    s = _safe_re.sub("_", s).strip("_.")
    return s[:max_len] or "untitled"


def domain_from_url(url: str) -> str:
    try:
        host = urlparse(url).hostname or ""
        return host.lstrip("www.") or "page"
    except Exception:
        return "page"


def default_screenshot_name(tag: str = "page") -> str:
    """Build a default screenshot filename. `tag` may be a URL or a label."""
    ts = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    if tag.startswith("http://") or tag.startswith("https://"):
        suffix = safe_filename(domain_from_url(tag))
    else:
        suffix = safe_filename(tag) or "page"
    return f"{ts}_{suffix}.png"


def today_folder_name() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def find_chrome_executable() -> Path | None:
    """Locate the user's installed Google Chrome (or Chromium fallback)."""
    if sys.platform.startswith("win"):
        env = os.environ
        candidates = [
            (env.get("PROGRAMFILES") or "") + r"\Google\Chrome\Application\chrome.exe",
            (env.get("PROGRAMFILES(X86)") or "") + r"\Google\Chrome\Application\chrome.exe",
            (env.get("LOCALAPPDATA") or "") + r"\Google\Chrome\Application\chrome.exe",
        ]
    elif sys.platform == "darwin":
        candidates = [
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            str(Path.home())
            + "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        ]
    else:
        candidates = [
            "/usr/bin/google-chrome",
            "/usr/bin/google-chrome-stable",
            "/usr/bin/chromium",
            "/usr/bin/chromium-browser",
        ]
    for c in candidates:
        if c and Path(c).is_file():
            return Path(c)
    found = (
        shutil.which("chrome")
        or shutil.which("google-chrome")
        or shutil.which("chromium")
    )
    return Path(found) if found else None


def chrome_cdp_profile_dir() -> Path:
    p = app_data_dir() / "chrome_cdp_profile"
    p.mkdir(parents=True, exist_ok=True)
    return p


def chrome_b_profile_dir() -> Path:
    """Profile directory for the persistent-context (Mode B) capture."""
    p = app_data_dir() / "chrome_b_profile"
    p.mkdir(parents=True, exist_ok=True)
    return p
