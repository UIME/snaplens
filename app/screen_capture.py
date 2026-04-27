from __future__ import annotations

from pathlib import Path
from typing import Any

import mss
from PIL import Image


def _grab_to_pil(bbox: dict, sct) -> Image.Image:
    shot = sct.grab(bbox)
    return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")


def _find_mss_monitor(sct, expected_w: int, expected_h: int, expected_left: int | None = None,
                      expected_top: int | None = None) -> dict:
    """Match a Qt screen to an mss monitor by physical size (and optionally origin)."""
    candidates = sct.monitors[1:]
    if not candidates:
        return sct.monitors[0]
    if expected_left is not None and expected_top is not None:
        for mon in candidates:
            if (
                abs(mon["width"] - expected_w) <= 2
                and abs(mon["height"] - expected_h) <= 2
                and abs(mon["left"] - expected_left) <= 2
                and abs(mon["top"] - expected_top) <= 2
            ):
                return mon
    for mon in candidates:
        if abs(mon["width"] - expected_w) <= 2 and abs(mon["height"] - expected_h) <= 2:
            return mon
    return candidates[0]


def capture_region_on_screen(
    qt_screen: Any,
    local_x: int,
    local_y: int,
    width: int,
    height: int,
    output_path: str | Path,
) -> str:
    """Capture a logical-coord rectangle on a specific Qt screen.

    Coordinates are in Qt logical pixels relative to that screen's top-left.
    Handles HiDPI by multiplying by the screen's devicePixelRatio.
    """
    output_path = str(output_path)
    dpr = float(qt_screen.devicePixelRatio())
    geom = qt_screen.geometry()
    expected_w = round(geom.width() * dpr)
    expected_h = round(geom.height() * dpr)
    with mss.mss() as sct:
        target = _find_mss_monitor(sct, expected_w, expected_h)
        bbox = {
            "left": int(target["left"] + local_x * dpr),
            "top": int(target["top"] + local_y * dpr),
            "width": max(1, int(width * dpr)),
            "height": max(1, int(height * dpr)),
        }
        img = _grab_to_pil(bbox, sct)
    img.save(output_path, format="PNG")
    return output_path


def capture_absolute_rect(
    left: int, top: int, width: int, height: int, output_path: str | Path
) -> str:
    """Capture a rectangle in absolute physical pixels (multi-monitor virtual desktop)."""
    output_path = str(output_path)
    with mss.mss() as sct:
        bbox = {
            "left": int(left),
            "top": int(top),
            "width": max(1, int(width)),
            "height": max(1, int(height)),
        }
        img = _grab_to_pil(bbox, sct)
    img.save(output_path, format="PNG")
    return output_path


def list_windows() -> list[dict]:
    """Return visible windows with title and bounds.

    Notes:
    - Windows: works well via Win32 GetWindowRect.
    - macOS: pygetwindow has limited support; may return only the active app's
      windows. Empty list is possible.
    """
    try:
        import pygetwindow as gw
    except Exception:
        return []
    out: list[dict] = []
    try:
        windows = gw.getAllWindows()
    except Exception:
        return []
    for w in windows:
        try:
            title = (w.title or "").strip()
            if not title:
                continue
            if int(w.width) <= 1 or int(w.height) <= 1:
                continue
            if getattr(w, "isMinimized", False):
                continue
            out.append(
                {
                    "title": title,
                    "left": int(w.left),
                    "top": int(w.top),
                    "width": int(w.width),
                    "height": int(w.height),
                }
            )
        except Exception:
            continue
    return out


def activate_window(title: str) -> bool:
    """Bring a window with matching title to the foreground. Best-effort."""
    try:
        import pygetwindow as gw
    except Exception:
        return False
    try:
        for w in gw.getWindowsWithTitle(title):
            try:
                w.activate()
                return True
            except Exception:
                continue
    except Exception:
        return False
    return False
