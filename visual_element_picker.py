"""visual_element_picker.py — Playwright-based interactive element picker.

Design
------
The picker operates in a **single one-shot Playwright session** that opens once,
extracts ALL visible interactive elements WITH their on-screen bounding rectangles,
takes a full-page screenshot, then closes immediately.

After that initial capture, all user interactions (click detection, highlighting)
work entirely with:
  - the stored screenshot (PIL image)
  - the stored list of elements with their bounding boxes

No second browser session is ever needed, making the UI fast and compatible with
Streamlit's stateless rerun model.

Usage::

    snapshot = capture_page_snapshot(
        url="https://myapp.com/dashboard",
        login_url="https://myapp.com/login",
        login_username="qa@example.com",
        login_password="secret",
    )
    # snapshot.screenshot_b64, snapshot.elements, snapshot.page_url

    el = find_element_at(snapshot.elements, x=300, y=450)
    highlighted_b64 = highlight_element_in_screenshot(snapshot.screenshot_b64, el)
"""

from __future__ import annotations

import asyncio
import base64
import io
import logging
import queue
import sys
import threading
import time
from dataclasses import dataclass, field
from typing import Optional, Any

logger = logging.getLogger(__name__)

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False

try:
    from PIL import Image, ImageDraw
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

from web_element_crawler import (
    _run_in_playwright_thread,
    UIElement,
    _stable_id,
    _url_to_page_name,
    ELEMENT_TYPE_MAP,
)


def _capture_page_snapshot_impl(
    url: str,
    extra_headers,
    extra_cookies,
    login_url,
    login_username,
    login_password,
    viewport_width,
    viewport_height,
) -> "PageSnapshot":  # noqa: F821
    """Headless one-shot snapshot — runs inside a dedicated Playwright thread."""
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            context = browser.new_context(
                viewport={"width": viewport_width, "height": viewport_height},
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                ),
                extra_http_headers=extra_headers or {},
                ignore_https_errors=True,
            )
            if extra_cookies:
                context.add_cookies(extra_cookies)

            if login_url and login_username:
                # Log in on same page; navigate to target afterwards so
                # session cookies AND localStorage are preserved.
                lp = context.new_page()
                _run_login(lp, login_url, login_username, login_password)
                try:
                    lp.goto(url, wait_until="networkidle", timeout=20000)
                except Exception:
                    try:
                        lp.wait_for_load_state("domcontentloaded", timeout=10000)
                    except Exception:
                        pass
                page = lp
            else:
                page = context.new_page()
                logger.info(f"Picker (headless): opening {url}")
                try:
                    page.goto(url, wait_until="networkidle", timeout=20000)
                except Exception:
                    try:
                        page.wait_for_load_state("domcontentloaded", timeout=10000)
                    except Exception:
                        pass

            time.sleep(0.8)
            snap = _collect_snapshot_from_page(page, viewport_width)
            page.close()
        finally:
            browser.close()
    return snap

_SENTINEL_IMPORT = UIElement  # keep import alive for static analysis

# ---------------------------------------------------------------------------
# JavaScript — extract ALL visible interactive elements with bounding rects
# (runs once on page load; no second session needed for click detection)
# ---------------------------------------------------------------------------

_JS_EXTRACT_ALL = """
() => {
    var SELECTORS = [
        'button', 'input:not([type=hidden])',
        'select', 'textarea', 'a[href]',
        '[role="button"]', '[role="link"]', '[role="checkbox"]',
        '[role="radio"]', '[role="tab"]', '[role="menuitem"]',
        '[role="combobox"]', '[role="textbox"]',
        '[onclick]', '[data-testid]'
    ];

    function cssSelector(e) {
        try {
            if (e.getAttribute('data-testid'))
                return '[data-testid="' + e.getAttribute('data-testid') + '"]';
            if (e.id) return '#' + CSS.escape(e.id);
        } catch(x) {
            if (e.id) return '#' + e.id;
        }
        if (e.getAttribute('name'))
            return e.tagName.toLowerCase() + '[name="' + e.getAttribute('name') + '"]';
        if (e.getAttribute('aria-label'))
            return e.tagName.toLowerCase() + '[aria-label="' + e.getAttribute('aria-label') + '"]';
        var classes = Array.from(e.classList)
            .filter(function(c){ return /^[a-zA-Z0-9_-]+$/.test(c); })
            .slice(0, 3).join('.');
        return classes
            ? e.tagName.toLowerCase() + '.' + classes
            : e.tagName.toLowerCase();
    }

    function xpathFor(e) {
        if (e.id) return '//*[@id="' + e.id + '"]';
        if (e.getAttribute('data-testid'))
            return '//*[@data-testid="' + e.getAttribute('data-testid') + '"]';
        if (e.getAttribute('name'))
            return '//' + e.tagName.toLowerCase() + '[@name="' + e.getAttribute('name') + '"]';
        return '//' + e.tagName.toLowerCase();
    }

    function nearestHeading(e) {
        var cur = e.previousElementSibling;
        while (cur) {
            if (/^H[1-3]$/.test(cur.tagName))
                return cur.textContent.trim().slice(0, 80);
            cur = cur.previousElementSibling;
        }
        return e.parentElement ? nearestHeading(e.parentElement) : '';
    }

    var scrollX = window.scrollX || 0;
    var scrollY = window.scrollY || 0;
    var seen = new Set();
    var results = [];

    SELECTORS.forEach(function(sel) {
        try {
            document.querySelectorAll(sel).forEach(function(el) {
                if (seen.has(el)) return;
                seen.add(el);

                var inputType = (el.getAttribute('type') || '').toLowerCase();
                if (inputType === 'hidden') return;

                var rect = el.getBoundingClientRect();
                if (rect.width < 1 || rect.height < 1) return;

                results.push({
                    tag_name:        el.tagName.toLowerCase(),
                    id_attr:         el.id || '',
                    name_attr:       el.getAttribute('name') || '',
                    data_testid:     el.getAttribute('data-testid') || '',
                    aria_label:      el.getAttribute('aria-label') || '',
                    placeholder:     el.getAttribute('placeholder') || '',
                    class_names:     el.className || '',
                    input_type:      inputType,
                    is_required:     el.hasAttribute('required'),
                    text_content:    (el.innerText || el.textContent || '').trim().slice(0, 100),
                    css_selector:    cssSelector(el),
                    xpath:           xpathFor(el),
                    section_heading: nearestHeading(el),
                    parent_form_id:  (function(){
                        var f = el.closest('form');
                        return f ? (f.id || f.getAttribute('name') || 'form') : '';
                    })(),
                    rect_x:      Math.round(rect.left + scrollX),
                    rect_y:      Math.round(rect.top  + scrollY),
                    rect_width:  Math.round(rect.width),
                    rect_height: Math.round(rect.height),
                });
            });
        } catch(e) {}
    });

    return results;
}
"""

# ---------------------------------------------------------------------------
# PageSnapshot dataclass
# ---------------------------------------------------------------------------

@dataclass
class PageSnapshot:
    """Result of :func:`capture_page_snapshot`.  Fully serialisable —
    every field is a primitive or list-of-dicts, safe for Streamlit session_state.
    """
    page_url:       str
    page_title:     str
    page_width:     int
    page_height:    int
    screenshot_b64: str
    elements:       list[dict] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Login helper
# ---------------------------------------------------------------------------

def _run_login(page: Any, login_url: str, username: str, password: str) -> None:
    """Fill and submit a login form on *page*.  Handles multi-step forms
    (email → Next → password → Submit) and React-controlled inputs.
    """
    logger.info(f"Picker: logging in at {login_url}")
    try:
        page.goto(login_url, wait_until="networkidle", timeout=15000)
    except Exception:
        try:
            page.wait_for_load_state("domcontentloaded", timeout=8000)
        except Exception:
            pass

    pre_url = page.url

    # ── Username / email ────────────────────────────────────────────────
    for sel in [
        'input[type="email"]', 'input[name="email"]', 'input[name="username"]',
        'input[name="user"]', 'input[name="login"]',
        'input[id*="email" i]', 'input[id*="user" i]', '#email', '#username',
    ]:
        try:
            loc = page.locator(sel).first
            if loc.count() and loc.is_visible(timeout=1000):
                loc.clear()
                loc.fill(username)
                try:
                    loc.dispatch_event("input")
                    loc.dispatch_event("change")
                except Exception:
                    pass
                logger.info(f"  username via {sel}")
                break
        except Exception:
            pass

    # ── Multi-step: click Next/Continue if password not yet visible ─────
    try:
        pw_visible = page.locator('input[type="password"]').first.is_visible(timeout=500)
    except Exception:
        pw_visible = False

    if not pw_visible:
        for sel in [
            'button:has-text("Next")', 'button:has-text("Continue")',
            'button:has-text("Proceed")', 'input[value="Next"]',
            '[data-testid*="next" i]', '[data-testid*="continue" i]',
        ]:
            try:
                loc = page.locator(sel).first
                if loc.count() and loc.is_visible(timeout=600):
                    loc.click()
                    logger.info(f"  clicked Next/Continue: {sel}")
                    try:
                        page.wait_for_selector(
                            'input[type="password"]', timeout=5000, state="visible"
                        )
                    except Exception:
                        time.sleep(1.5)
                    break
            except Exception:
                pass

    # ── Password ────────────────────────────────────────────────────────
    for sel in ['input[type="password"]', 'input[name="password"]',
                'input[name="pass"]', 'input[id*="pass" i]', '#password']:
        try:
            loc = page.locator(sel).first
            if loc.count() and loc.is_visible(timeout=1500):
                loc.clear()
                loc.fill(password)
                try:
                    loc.dispatch_event("input")
                    loc.dispatch_event("change")
                except Exception:
                    pass
                logger.info(f"  password via {sel}")
                break
        except Exception:
            pass

    # ── Submit ──────────────────────────────────────────────────────────
    submitted = False
    for sel in [
        'button[type="submit"]', 'input[type="submit"]',
        'button:has-text("Login")', 'button:has-text("Log In")',
        'button:has-text("Sign In")', 'button:has-text("Continue")',
        'button:has-text("Submit")', '[data-testid*="submit" i]',
        '[data-testid*="login" i]', '[data-testid*="signin" i]',
    ]:
        try:
            loc = page.locator(sel).first
            if loc.count() and loc.is_visible(timeout=1000):
                loc.click()
                submitted = True
                logger.info(f"  submitted via {sel}")
                break
        except Exception:
            pass

    if not submitted:
        try:
            page.keyboard.press("Enter")
        except Exception:
            pass

    try:
        page.wait_for_url(lambda u: u != pre_url, timeout=12000)
    except Exception:
        try:
            page.wait_for_load_state("networkidle", timeout=10000)
        except Exception:
            try:
                page.wait_for_load_state("domcontentloaded", timeout=5000)
            except Exception:
                pass

    post_url = page.url
    if post_url != pre_url:
        logger.info(f"  login OK — now at {post_url}")
    else:
        logger.warning(f"  login may have failed — URL still {post_url}")


# ---------------------------------------------------------------------------
# Main entry point: ONE-SHOT stateless snapshot
# ---------------------------------------------------------------------------

def capture_page_snapshot(
    url: str,
    *,
    extra_headers: dict[str, str] | None = None,
    extra_cookies: list[dict]     | None = None,
    login_url:      str = "",
    login_username: str = "",
    login_password: str = "",
    viewport_width:  int = 1280,
    viewport_height: int = 800,
) -> PageSnapshot:
    """Open *url* in a headless Chromium browser exactly once, extract all
    visible interactive elements with bounding rects, capture a full-page
    screenshot, close the browser, and return a :class:`PageSnapshot`.

    This is intentionally **one-shot and stateless** — no Playwright object
    survives across calls, so it is safe inside Streamlit reruns.
    """
    if not PLAYWRIGHT_AVAILABLE:
        raise RuntimeError(
            "Playwright is not installed. "
            "Run: pip install playwright && playwright install chromium"
        )

    return _run_in_playwright_thread(
        _capture_page_snapshot_impl,
        url,
        extra_headers,
        extra_cookies,
        login_url,
        login_username,
        login_password,
        viewport_width,
        viewport_height,
    )


# ---------------------------------------------------------------------------
# Click-detection — pure Python, zero Playwright
# ---------------------------------------------------------------------------

def find_element_at(elements: list[dict], x: int, y: int) -> Optional[dict]:
    """Return the smallest element whose bounding box contains *(x, y)*.

    Coordinates must be in the same pixel space as the snapshot screenshot
    (i.e. page coordinates, not screen coordinates).
    """
    candidates = [
        e for e in elements
        if (e["rect_x"] <= x <= e["rect_x"] + e["rect_width"] and
            e["rect_y"] <= y <= e["rect_y"] + e["rect_height"] and
            e["rect_width"] > 0 and e["rect_height"] > 0)
    ]
    if not candidates:
        return None
    return min(candidates, key=lambda e: e["rect_width"] * e["rect_height"])


def element_dict_to_ui_element(d: dict) -> UIElement:
    """Convert a snapshot element dict to a :class:`UIElement` dataclass."""
    return UIElement(
        element_id=d.get("element_id", ""),
        page_url=d.get("page_url", ""),
        page_name=d.get("page_name", ""),
        element_type=d.get("element_type", ""),
        tag_name=d.get("tag_name", ""),
        css_selector=d.get("css_selector", ""),
        xpath=d.get("xpath", ""),
        text_content=d.get("text_content", ""),
        aria_label=d.get("aria_label", ""),
        placeholder=d.get("placeholder", ""),
        name_attr=d.get("name_attr", ""),
        id_attr=d.get("id_attr", ""),
        data_testid=d.get("data_testid", ""),
        class_names=d.get("class_names", ""),
        is_required=bool(d.get("is_required", False)),
        input_type=d.get("input_type", ""),
        parent_form_id=d.get("parent_form_id", ""),
        section_heading=d.get("section_heading", ""),
        semantic_action_name=d.get("semantic_action_name", ""),
        pom_method_name=d.get("pom_method_name", ""),
    )


# ---------------------------------------------------------------------------
# Highlighting — pure PIL, zero Playwright
# ---------------------------------------------------------------------------

def highlight_element_in_screenshot(
    screenshot_b64: str,
    element: dict,
    outline_color: tuple[int, int, int] = (231, 76, 60),
    outline_width: int = 3,
) -> str:
    """Draw a red outline around *element* on the screenshot image.

    Returns the modified image as base64 PNG.  Falls back to the original
    screenshot if PIL is unavailable or drawing fails.
    """
    if not PIL_AVAILABLE:
        return screenshot_b64
    try:
        img_bytes = base64.b64decode(screenshot_b64)
        img = Image.open(io.BytesIO(img_bytes)).convert("RGBA")
        x = element.get("rect_x", 0)
        y = element.get("rect_y", 0)
        w = element.get("rect_width", 0)
        h = element.get("rect_height", 0)
        if w > 0 and h > 0:
            overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
            draw = ImageDraw.Draw(overlay)
            r, g, b = outline_color
            draw.rectangle(
                [x - 2, y - 2, x + w + 2, y + h + 2],
                fill=(r, g, b, 45),
                outline=(r, g, b, 210),
                width=outline_width,
            )
            img = Image.alpha_composite(img, overlay)
        out = io.BytesIO()
        img.convert("RGB").save(out, format="PNG", optimize=True)
        return base64.b64encode(out.getvalue()).decode()
    except Exception as exc:
        logger.warning(f"highlight_element_in_screenshot error: {exc}")
        return screenshot_b64


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def parse_cookie_string(cookie_str: str, domain: str = "") -> list[dict]:
    """Parse ``name=value; name2=value2`` into Playwright cookie dicts."""
    cookies = []
    for part in cookie_str.split(";"):
        part = part.strip()
        if "=" not in part:
            continue
        name, _, value = part.partition("=")
        cookies.append({"name": name.strip(), "value": value.strip(),
                         "domain": domain, "path": "/"})
    return cookies


# ---------------------------------------------------------------------------
# Shared element-extraction helper (used by both headless and headed paths)
# ---------------------------------------------------------------------------

def _collect_snapshot_from_page(page: Any, viewport_width: int = 1280) -> "PageSnapshot":
    """Extract all elements + full-page screenshot from an *already loaded* Playwright page.

    Called from both :func:`_capture_page_snapshot_impl` (headless) and
    :class:`BrowserWorker._handle` (headed interactive browser).
    """
    actual_url = page.url
    page_title = page.title() or _url_to_page_name(actual_url)

    # Slow-scroll to trigger lazy-loaders, then reset to top
    try:
        page.evaluate("""async () => {
            await new Promise(resolve => {
                var total = document.body.scrollHeight;
                var step  = Math.max(300, Math.floor(total / 10));
                var y = 0;
                var t = setInterval(() => {
                    window.scrollBy(0, step); y += step;
                    if (y >= total) { clearInterval(t); resolve(); }
                }, 100);
            });
            window.scrollTo(0, 0);
        }""")
        time.sleep(0.4)
    except Exception:
        pass

    dims = page.evaluate(
        "() => [document.documentElement.scrollWidth,"
        "       document.documentElement.scrollHeight]"
    )
    page_w = max(int(dims[0]), viewport_width)
    page_h = min(int(dims[1]), 15000)

    logger.info("Picker: extracting elements…")
    raw: list[dict] = page.evaluate(_JS_EXTRACT_ALL)
    logger.info(f"Picker: {len(raw)} raw elements")

    seen_css: set[str] = set()
    elements: list[dict] = []
    for r in raw:
        css = r.get("css_selector", "")
        if not css or css in seen_css:
            continue
        seen_css.add(css)
        tag = r.get("tag_name", "")
        elements.append({
            "element_id":           _stable_id(actual_url, css),
            "page_url":             actual_url,
            "page_name":            _url_to_page_name(actual_url),
            "element_type":         ELEMENT_TYPE_MAP.get(tag, tag or "unknown"),
            "tag_name":             tag,
            "css_selector":         css,
            "xpath":                r.get("xpath", ""),
            "text_content":         r.get("text_content", ""),
            "aria_label":           r.get("aria_label", ""),
            "placeholder":          r.get("placeholder", ""),
            "name_attr":            r.get("name_attr", ""),
            "id_attr":              r.get("id_attr", ""),
            "data_testid":          r.get("data_testid", ""),
            "class_names":          str(r.get("class_names", "")),
            "is_required":          bool(r.get("is_required", False)),
            "input_type":           r.get("input_type", ""),
            "parent_form_id":       r.get("parent_form_id", ""),
            "section_heading":      r.get("section_heading", ""),
            "semantic_action_name": "",
            "pom_method_name":      "",
            "rect_x":      int(r.get("rect_x", 0)),
            "rect_y":      int(r.get("rect_y", 0)),
            "rect_width":  int(r.get("rect_width", 0)),
            "rect_height": int(r.get("rect_height", 0)),
        })

    png_bytes = page.screenshot(full_page=True)
    b64 = base64.b64encode(png_bytes).decode()
    logger.info(f"Picker: screenshot {page_w}×{page_h}, {len(elements)} elements")

    return PageSnapshot(
        page_url=actual_url,
        page_title=page_title,
        page_width=page_w,
        page_height=page_h,
        screenshot_b64=b64,
        elements=elements,
    )


# ---------------------------------------------------------------------------
# BrowserWorker — persistent HEADED browser for the interactive visual picker
# ---------------------------------------------------------------------------

class BrowserWorker:
    """Runs a visible (headed) Chromium browser in a daemon thread.

    All Playwright calls happen inside the thread that owns the sync_playwright
    session.  The Streamlit UI communicates with it via ``queue.Queue`` pairs,
    which are thread-safe and survive Streamlit reruns.

    Usage::

        worker = BrowserWorker()                        # launches browser window
        worker.navigate("https://myapp.com/login")      # user logs in manually
        snap = worker.capture_snapshot()                # snapshot current page
        worker.close()                                  # close window + thread
    """

    _LAUNCH_TIMEOUT  = 30
    _COMMAND_TIMEOUT = 60

    def __init__(self, start_url: str = "about:blank") -> None:
        if not PLAYWRIGHT_AVAILABLE:
            raise RuntimeError(
                "Playwright is not installed. "
                "Run: pip install playwright && playwright install chromium"
            )
        self._start_url  = start_url
        self._cmd_q:    queue.Queue = queue.Queue()
        self._result_q: queue.Queue = queue.Queue()
        self._stop      = threading.Event()
        self._thread    = threading.Thread(
            target=self._worker_main, daemon=True, name="BrowserWorker"
        )
        self._thread.start()
        # Block until the browser has launched (or failed)
        status, payload = self._result_q.get(timeout=self._LAUNCH_TIMEOUT)
        if status == "err":
            raise RuntimeError(f"Browser failed to launch: {payload}")

    # ------------------------------------------------------------------
    # Worker thread
    # ------------------------------------------------------------------

    def _worker_main(self) -> None:
        if sys.platform == "win32":
            asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(
                    headless=False,
                    args=["--start-maximized"],
                )
                context = browser.new_context(
                    viewport={"width": 1280, "height": 800},
                    user_agent=(
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/120.0.0.0 Safari/537.36"
                    ),
                    ignore_https_errors=True,
                )
                page = context.new_page()
                if self._start_url and self._start_url != "about:blank":
                    try:
                        page.goto(self._start_url, wait_until="networkidle", timeout=20000)
                    except Exception:
                        try:
                            page.wait_for_load_state("domcontentloaded", timeout=8000)
                        except Exception:
                            pass
                self._result_q.put(("ready", None))

                while not self._stop.is_set():
                    try:
                        cmd, args = self._cmd_q.get(timeout=0.3)
                    except queue.Empty:
                        continue
                    try:
                        result = self._dispatch(page, context, cmd, args)
                        self._result_q.put(("ok", result))
                    except Exception as exc:
                        logger.warning(f"BrowserWorker cmd {cmd!r} failed: {exc}")
                        self._result_q.put(("err", exc))
                browser.close()
        except Exception as exc:
            try:
                self._result_q.put(("err", exc))
            except Exception:
                pass
        finally:
            loop.close()

    def _dispatch(self, page: Any, context: Any, cmd: str, args: tuple) -> Any:
        if cmd == "navigate":
            url = args[0]
            try:
                page.goto(url, wait_until="networkidle", timeout=20000)
            except Exception:
                try:
                    page.wait_for_load_state("domcontentloaded", timeout=8000)
                except Exception:
                    pass
            time.sleep(0.5)
            return page.url

        if cmd == "login":
            login_url, username, password = args
            _run_login(page, login_url, username, password)
            return page.url

        if cmd == "capture":
            return _collect_snapshot_from_page(page)

        if cmd == "get_url":
            return page.url

        if cmd == "close":
            self._stop.set()
            return None

        raise ValueError(f"Unknown BrowserWorker command: {cmd!r}")

    # ------------------------------------------------------------------
    # Public API (callable from any thread)
    # ------------------------------------------------------------------

    def _send(self, cmd: str, *args: Any, timeout: int | None = None) -> Any:
        t = timeout or self._COMMAND_TIMEOUT
        self._cmd_q.put((cmd, args))
        try:
            status, payload = self._result_q.get(timeout=t)
        except queue.Empty:
            raise TimeoutError(f"BrowserWorker command {cmd!r} timed out ({t}s)")
        if status == "err":
            raise payload  # re-raise original exception
        return payload

    def navigate(self, url: str) -> str:
        """Navigate the browser to *url*.  Returns the final URL after redirects."""
        return self._send("navigate", url, timeout=30)

    def auto_login(self, login_url: str, username: str, password: str) -> str:
        """Automatically fill and submit the login form at *login_url*.

        Returns the URL the browser is on after submission.
        """
        return self._send("login", login_url, username, password, timeout=30)

    def capture_snapshot(self) -> "PageSnapshot":
        """Extract all elements + screenshot from the current page."""
        return self._send("capture", timeout=60)

    def current_url(self) -> str:
        """Return the URL the browser is currently showing."""
        return self._send("get_url", timeout=5)

    def close(self) -> None:
        """Close the browser window and terminate the worker thread."""
        self._stop.set()
        try:
            self._cmd_q.put(("close", ()))
        except Exception:
            pass
        self._thread.join(timeout=6)

    def is_alive(self) -> bool:
        """Return True if the browser window is still open and responsive."""
        return self._thread.is_alive() and not self._stop.is_set()
