from __future__ import annotations

import asyncio
import json
import socket
import subprocess
import urllib.request
from pathlib import Path

from playwright.async_api import async_playwright

from .utils import chrome_cdp_profile_dir, find_chrome_executable


NEUTRALIZE_STICKY_CSS = """
*[style*="position: fixed"], *[style*="position:fixed"],
*[style*="position: sticky"], *[style*="position:sticky"] {
  position: absolute !important;
}
header, nav, [class*="sticky"], [class*="Sticky"],
[class*="fixed"], [class*="Fixed"] {
  position: absolute !important;
}
html, body { scroll-behavior: auto !important; }
"""


DISMISS_OVERLAYS_CSS = """
.modal-backdrop, .modal.show, .modal.in,
[role="dialog"][aria-modal="true"],
.fancybox-container, .fancybox-overlay,
#onetrust-banner-sdk, #onetrust-consent-sdk, #onetrust-pc-sdk,
.osano-cm-window, .osano-cm-dialog,
.cc-window, .cc-banner,
.truste_box_overlay, .truste_overlay,
[class*="cookie-banner"], [class*="cookie-notice"], [class*="cookie-bar"],
[class*="cookie-consent"], [class*="cookie-popup"],
[class*="consent-banner"], [class*="consent-popup"], [class*="consent-modal"],
[class*="gdpr-banner"], [class*="gdpr-notice"], [class*="gdpr-modal"],
[id*="cookie-banner"], [id*="cookie-notice"], [id*="consent-banner"],
[id*="gdpr-"] {
  display: none !important;
  visibility: hidden !important;
  opacity: 0 !important;
  pointer-events: none !important;
}
html, body { overflow: auto !important; }
body.modal-open, body.no-scroll, body.is-locked, body.scroll-lock {
  overflow: auto !important; position: static !important;
}
"""


DISMISS_OVERLAYS_JS = """
() => {
  const W = window.innerWidth, H = window.innerHeight;
  if (!W || !H) return 0;
  const all = document.querySelectorAll('body *');
  let killed = 0;
  for (const el of all) {
    if (!(el instanceof HTMLElement)) continue;
    const cs = getComputedStyle(el);
    if (cs.position !== 'fixed' && cs.position !== 'sticky') continue;
    if (cs.display === 'none' || cs.visibility === 'hidden') continue;
    const r = el.getBoundingClientRect();
    if (r.width <= 0 || r.height <= 0) continue;
    const coverage = (r.width * r.height) / (W * H);
    if (coverage > 0.95) continue;
    const z = parseInt(cs.zIndex, 10) || 0;
    const isLikelyOverlay = coverage > 0.4 || (z >= 100 && coverage > 0.1);
    if (!isLikelyOverlay) continue;
    el.style.setProperty('display', 'none', 'important');
    killed++;
  }
  document.documentElement.style.setProperty('overflow', 'auto', 'important');
  document.body.style.setProperty('overflow', 'auto', 'important');
  document.body.style.setProperty('position', 'static', 'important');
  return killed;
}
"""


async def _dismiss_overlays(page) -> None:
    try:
        await page.add_style_tag(content=DISMISS_OVERLAYS_CSS)
    except Exception:
        pass
    try:
        await page.evaluate(DISMISS_OVERLAYS_JS)
    except Exception:
        pass


async def _scroll_to_bottom(page, step: int) -> None:
    last_height = 0
    stable_iters = 0
    for _ in range(80):
        try:
            height = await page.evaluate("document.documentElement.scrollHeight")
        except Exception:
            break
        if height == last_height:
            stable_iters += 1
            if stable_iters >= 2:
                break
        else:
            stable_iters = 0
        last_height = height
        try:
            await page.evaluate(f"window.scrollBy(0, {step})")
        except Exception:
            break
        await page.wait_for_timeout(180)


async def _prepare_and_screenshot(
    page,
    output_path: str,
    full_page: bool,
    viewport_height: int,
    auto_dismiss: bool,
) -> None:
    if auto_dismiss:
        await _dismiss_overlays(page)
        await page.wait_for_timeout(120)
    await _scroll_to_bottom(page, viewport_height)
    try:
        await page.evaluate("window.scrollTo(0, 0)")
    except Exception:
        pass
    await page.wait_for_timeout(300)
    try:
        await page.add_style_tag(content=NEUTRALIZE_STICKY_CSS)
    except Exception:
        pass
    await page.wait_for_timeout(150)
    if auto_dismiss:
        await _dismiss_overlays(page)
        await page.wait_for_timeout(80)
    await page.screenshot(path=output_path, full_page=full_page, type="png")


# ---------------- Mode: headless URL -------------------------------------


async def _launch_browser_preferring_chrome(p, headless: bool = True):
    """Try installed Chrome first (no extra 150 MB download), fall back to Playwright's Chromium."""
    try:
        return await p.chromium.launch(headless=headless, channel="chrome")
    except Exception:
        return await p.chromium.launch(headless=headless)


async def _capture_async(
    url: str,
    output_path: str,
    viewport_width: int = 1280,
    viewport_height: int = 900,
    device_scale_factor: float = 2.0,
    full_page: bool = True,
    timeout_ms: int = 60_000,
    auto_dismiss: bool = True,
) -> str:
    async with async_playwright() as p:
        browser = await _launch_browser_preferring_chrome(p, headless=True)
        context = await browser.new_context(
            viewport={"width": viewport_width, "height": viewport_height},
            device_scale_factor=device_scale_factor,
        )
        page = await context.new_page()
        page.set_default_timeout(timeout_ms)
        await page.goto(url, wait_until="domcontentloaded")
        try:
            await page.wait_for_load_state("networkidle", timeout=15_000)
        except Exception:
            pass
        await _prepare_and_screenshot(page, output_path, full_page, viewport_height, auto_dismiss)
        await browser.close()
    return output_path


def capture_full_page(
    url: str,
    output_path: str | Path,
    viewport_width: int = 1280,
    viewport_height: int = 900,
    device_scale_factor: float = 2.0,
    auto_dismiss: bool = True,
) -> str:
    return asyncio.run(
        _capture_async(
            url=url,
            output_path=str(output_path),
            viewport_width=viewport_width,
            viewport_height=viewport_height,
            device_scale_factor=device_scale_factor,
            auto_dismiss=auto_dismiss,
        )
    )


# ---------------- Mode B: persistent profile ----------------------------


async def _capture_profile_async(
    url: str,
    output_path: str,
    profile_dir: str,
    viewport_width: int = 1280,
    viewport_height: int = 900,
    device_scale_factor: float = 2.0,
    full_page: bool = True,
    timeout_ms: int = 60_000,
    auto_dismiss: bool = True,
    channel: str | None = "chrome",
    headless: bool = False,
) -> str:
    async with async_playwright() as p:
        try:
            ctx = await p.chromium.launch_persistent_context(
                user_data_dir=profile_dir,
                channel=channel,
                headless=headless,
                viewport={"width": viewport_width, "height": viewport_height},
                device_scale_factor=device_scale_factor,
            )
        except Exception:
            ctx = await p.chromium.launch_persistent_context(
                user_data_dir=profile_dir,
                channel=None,
                headless=headless,
                viewport={"width": viewport_width, "height": viewport_height},
                device_scale_factor=device_scale_factor,
            )
        try:
            pages = ctx.pages
            page = pages[0] if pages else await ctx.new_page()
            page.set_default_timeout(timeout_ms)
            await page.goto(url, wait_until="domcontentloaded")
            try:
                await page.wait_for_load_state("networkidle", timeout=15_000)
            except Exception:
                pass
            await _prepare_and_screenshot(page, output_path, full_page, viewport_height, auto_dismiss)
        finally:
            await ctx.close()
    return output_path


def capture_with_profile(
    url: str,
    output_path: str | Path,
    profile_dir: str | Path,
    viewport_width: int = 1280,
    viewport_height: int = 900,
    device_scale_factor: float = 2.0,
    auto_dismiss: bool = True,
    channel: str | None = "chrome",
    headless: bool = False,
) -> str:
    return asyncio.run(
        _capture_profile_async(
            url=url,
            output_path=str(output_path),
            profile_dir=str(profile_dir),
            viewport_width=viewport_width,
            viewport_height=viewport_height,
            device_scale_factor=device_scale_factor,
            auto_dismiss=auto_dismiss,
            channel=channel,
            headless=headless,
        )
    )


async def _open_profile_for_login_async(profile_dir: str, channel: str | None = "chrome") -> None:
    """Opens the Mode B profile in a normal Chrome window for the user to log in.

    Returns when the user closes the window.
    """
    async with async_playwright() as p:
        try:
            ctx = await p.chromium.launch_persistent_context(
                user_data_dir=profile_dir,
                channel=channel,
                headless=False,
                viewport={"width": 1280, "height": 900},
            )
        except Exception:
            ctx = await p.chromium.launch_persistent_context(
                user_data_dir=profile_dir,
                channel=None,
                headless=False,
                viewport={"width": 1280, "height": 900},
            )
        try:
            pages = ctx.pages
            if not pages:
                await ctx.new_page()
            # Wait until the user closes the window.
            close_event = asyncio.Event()
            ctx.on("close", lambda: close_event.set())
            try:
                await asyncio.wait_for(close_event.wait(), timeout=3600)
            except asyncio.TimeoutError:
                pass
        finally:
            try:
                await ctx.close()
            except Exception:
                pass


def open_profile_for_login(profile_dir: str | Path, channel: str | None = "chrome") -> None:
    asyncio.run(_open_profile_for_login_async(str(profile_dir), channel))


# ---------------- Mode A: CDP to user's Chrome --------------------------


def is_cdp_alive(port: int = 9222, host: str = "127.0.0.1", timeout: float = 0.5) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except Exception:
        return False


def list_cdp_pages(port: int = 9222, timeout: float = 3.0) -> list[dict]:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=timeout) as r:
            data = json.loads(r.read())
    except Exception:
        return []
    return [t for t in data if t.get("type") == "page"]


def launch_debuggable_chrome(
    port: int = 9222,
    profile_dir: str | Path | None = None,
    chrome_path: str | Path | None = None,
) -> subprocess.Popen:
    """Launch the user's installed Chrome with --remote-debugging-port and a separate profile.

    The separate user-data-dir avoids conflict with the user's main Chrome instance.
    """
    if chrome_path is None:
        chrome_path = find_chrome_executable()
    if not chrome_path:
        raise FileNotFoundError(
            "Could not find Google Chrome. Install Chrome or set its path manually."
        )
    if profile_dir is None:
        profile_dir = chrome_cdp_profile_dir()
    args = [
        str(chrome_path),
        f"--remote-debugging-port={port}",
        f"--user-data-dir={profile_dir}",
        "--no-first-run",
        "--no-default-browser-check",
    ]
    return subprocess.Popen(args)


async def _capture_active_tab_cdp_async(
    output_path: str,
    port: int = 9222,
    full_page: bool = True,
    auto_dismiss: bool = True,
    viewport_height: int = 900,
) -> str:
    pages_meta = list_cdp_pages(port)
    if not pages_meta:
        raise RuntimeError(
            f"No tabs available via CDP on port {port}. Is Chrome running with --remote-debugging-port?"
        )
    target_url = pages_meta[0].get("url", "")
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
        try:
            ctx = browser.contexts[0] if browser.contexts else None
            if ctx is None or not ctx.pages:
                raise RuntimeError("CDP connected but no pages exposed.")
            target = None
            for pg in ctx.pages:
                if pg.url == target_url:
                    target = pg
                    break
            if target is None:
                target = ctx.pages[0]
            await _prepare_and_screenshot(target, output_path, full_page, viewport_height, auto_dismiss)
        finally:
            # connect_over_cdp's close just disconnects — does NOT close user's Chrome.
            try:
                await browser.close()
            except Exception:
                pass
    return output_path


def capture_active_tab_cdp(
    output_path: str | Path,
    port: int = 9222,
    auto_dismiss: bool = True,
    viewport_height: int = 900,
) -> str:
    return asyncio.run(
        _capture_active_tab_cdp_async(
            output_path=str(output_path),
            port=port,
            auto_dismiss=auto_dismiss,
            viewport_height=viewport_height,
        )
    )
