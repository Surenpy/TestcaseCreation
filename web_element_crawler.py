"""
web_element_crawler.py — Q2A with AI V2.0
===========================================
Crawls a target web application to auto-discover UI elements and generate:
  1. A structured element inventory (JSON)
  2. Page Object Model (POM) files (Python/TypeScript/Java)
  3. A visual element catalog (HTML)
  4. Element-to-test-step mapping hints for AI enrichment

Supports:
  - Static HTML via requests + BeautifulSoup
  - JavaScript-rendered SPAs via Playwright (if installed)
  - Optional pre-auth login sequence
  - Multi-page crawl with depth control
"""

import os
import re
import sys
import json
import time
import asyncio
import hashlib
import logging
import threading
from dataclasses import dataclass, field, asdict
from typing import Optional
from urllib.parse import urljoin, urlparse
from datetime import datetime, timezone

import requests

# Optional BS4 import — graceful fallback
try:
    from bs4 import BeautifulSoup
    BS4_AVAILABLE = True
except ImportError:
    BS4_AVAILABLE = False
    BeautifulSoup = None  # type: ignore

# Optional Playwright import — graceful fallback to BS4-only mode
try:
    from playwright.sync_api import sync_playwright, Page as PlaywrightPage
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False


def _run_in_playwright_thread(fn, *args, **kwargs):
    """Run *fn* in a fresh OS thread that owns a ProactorEventLoop on Windows.

    Playwright's sync API creates a subprocess via asyncio.  When called from
    Streamlit (which already owns a SelectorEventLoop), Windows raises
    NotImplementedError because SelectorEventLoop cannot spawn subprocesses.
    Running in a new thread with an explicit ProactorEventLoop policy fixes this.
    """
    result: list  = []
    exc:    list  = []

    def _target():
        if sys.platform == "win32":
            asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            result.append(fn(*args, **kwargs))
        except Exception as e:  # noqa: BLE001
            exc.append(e)
        finally:
            loop.close()

    t = threading.Thread(target=_target, daemon=True)
    t.start()
    t.join()
    if exc:
        raise exc[0]
    return result[0] if result else None


# Optional OpenAI import — used for AI semantic naming of elements
try:
    from openai import OpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------

@dataclass
class UIElement:
    """Represents a single discovered UI element."""
    element_id: str                    # stable hash-based ID
    page_url: str
    page_name: str                     # AI-inferred or URL-derived
    element_type: str                  # button, input, select, link, etc.
    tag_name: str
    css_selector: str
    xpath: str
    text_content: str
    aria_label: str
    placeholder: str
    name_attr: str
    id_attr: str
    data_testid: str
    class_names: str
    is_required: bool
    input_type: str                    # text, email, password, checkbox, etc.
    parent_form_id: str
    section_heading: str               # nearest h1/h2/h3 heading above element
    semantic_action_name: str          # AI-generated: e.g. "SubmitLoginForm"
    pom_method_name: str               # e.g. "click_submit_login_form"


@dataclass
class PageInventory:
    """All elements discovered on a single page."""
    page_url: str
    page_title: str
    page_name: str
    crawled_at: str
    elements: list[UIElement] = field(default_factory=list)
    forms: list[dict] = field(default_factory=list)       # form-level metadata
    navigation_links: list[str] = field(default_factory=list)


@dataclass
class CrawlResult:
    """Full result from a crawl session."""
    target_url: str
    crawl_start: str
    crawl_end: str
    pages_crawled: int
    total_elements: int
    pages: list[PageInventory] = field(default_factory=list)
    pom_files: dict[str, str] = field(default_factory=dict)   # filename → code


# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------

def _stable_id(url: str, css: str) -> str:
    """Generate a stable short ID for an element based on URL + CSS selector."""
    raw = f"{url}::{css}"
    return hashlib.md5(raw.encode()).hexdigest()[:12]


def _url_to_page_name(url: str) -> str:
    """Derive a CamelCase page name from a URL path."""
    path = urlparse(url).path.strip("/")
    if not path:
        return "HomePage"
    parts = re.split(r"[/_\-]", path)
    return "".join(p.capitalize() for p in parts if p) + "Page"


def _build_css_selector(tag) -> str:
    """Build a reasonably unique CSS selector for a BeautifulSoup tag."""
    if tag.get("data-testid"):
        return f'[data-testid="{tag["data-testid"]}"]'
    if tag.get("id"):
        return f'#{tag["id"]}'
    if tag.get("name"):
        return f'{tag.name}[name="{tag["name"]}"]'
    if tag.get("aria-label"):
        return f'{tag.name}[aria-label="{tag["aria-label"]}"]'
    classes = tag.get("class", [])
    if classes:
        cls = ".".join(c for c in classes[:3] if not re.search(r"[^a-zA-Z0-9_-]", c))
        if cls:
            return f"{tag.name}.{cls}"
    return tag.name


def _build_xpath(tag) -> str:
    """Build an XPath expression for a BeautifulSoup tag (best-effort)."""
    if tag.get("id"):
        return f'//*[@id="{tag["id"]}"]'
    if tag.get("data-testid"):
        return f'//*[@data-testid="{tag["data-testid"]}"]'
    if tag.get("name"):
        return f'//{tag.name}[@name="{tag["name"]}"]'
    if tag.get("aria-label"):
        return f'//{tag.name}[@aria-label="{tag["aria-label"]}"]'
    return f"//{tag.name}"


def _nearest_heading(tag) -> str:
    """Walk up the DOM to find the nearest preceding heading."""
    for parent in tag.parents:
        prev = parent.find_previous_sibling(re.compile(r"^h[1-3]$"))
        if prev:
            return prev.get_text(strip=True)[:80]
    return ""


def _parent_form_id(tag) -> str:
    """Return the id/name of the closest ancestor <form>."""
    form = tag.find_parent("form")
    if not form:
        return ""
    return form.get("id") or form.get("name") or "form"


# ---------------------------------------------------------------------------
# Core element extractor (BeautifulSoup-based)
# ---------------------------------------------------------------------------

INTERACTIVE_SELECTORS = [
    "button",
    "input",
    "select",
    "textarea",
    "a[href]",
    "[role='button']",
    "[role='link']",
    "[role='checkbox']",
    "[role='radio']",
    "[role='tab']",
    "[role='menuitem']",
    "[role='combobox']",
    "[role='textbox']",
    "[onclick]",
    "[data-testid]",
]

ELEMENT_TYPE_MAP = {
    "button": "button",
    "input": "input",
    "select": "dropdown",
    "textarea": "textarea",
    "a": "link",
}

INPUT_SKIP_TYPES = {"hidden", "submit", "reset", "image"}


def extract_elements_from_html(html: str, page_url: str) -> PageInventory:
    """Parse HTML and extract all interactive UI elements."""
    if not BS4_AVAILABLE or BeautifulSoup is None:
        raise ImportError("beautifulsoup4 is required for HTML parsing. Install: pip install beautifulsoup4 lxml")
    soup = BeautifulSoup(html, "lxml")
    page_title = soup.title.string.strip() if soup.title else _url_to_page_name(page_url)
    page_name = _url_to_page_name(page_url)
    elements: list[UIElement] = []
    seen_selectors: set[str] = set()

    # Collect forms
    forms = []
    for form in soup.find_all("form"):
        forms.append({
            "id": form.get("id", ""),
            "name": form.get("name", ""),
            "action": form.get("action", ""),
            "method": form.get("method", "get").upper(),
        })

    # Collect navigation links — ALL same-document <a href> tags, not just <nav>
    navigation_links = []
    _seen_links: set[str] = set()
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if not href or href.startswith("#") or href.startswith("javascript") or href.startswith("mailto"):
            continue
        full = urljoin(page_url, href)
        # Normalize: strip fragment and query params to prevent infinite crawl loops
        # caused by pagination (?page=N), sorting (?sort=X), session IDs, etc.
        parsed = urlparse(full)
        normalised = parsed._replace(query="", fragment="").geturl().rstrip("/")
        if not normalised:
            continue
        if normalised not in _seen_links:
            _seen_links.add(normalised)
            navigation_links.append(normalised)

    # Extract interactive elements
    all_tags = []
    for selector in INTERACTIVE_SELECTORS:
        # Use CSS selector approach via BeautifulSoup
        try:
            all_tags.extend(soup.select(selector))
        except Exception:
            pass

    # Deduplicate by object identity
    seen_ids = set()
    unique_tags = []
    for t in all_tags:
        tid = id(t)
        if tid not in seen_ids:
            seen_ids.add(tid)
            unique_tags.append(t)

    for tag in unique_tags:
        # Skip hidden inputs and invisible elements
        tag_name = tag.name.lower()
        input_type = tag.get("type", "").lower()
        if tag_name == "input" and input_type in INPUT_SKIP_TYPES:
            continue

        css = _build_css_selector(tag)
        if css in seen_selectors:
            continue
        seen_selectors.add(css)

        text = tag.get_text(separator=" ", strip=True)[:100]
        el = UIElement(
            element_id=_stable_id(page_url, css),
            page_url=page_url,
            page_name=page_name,
            element_type=ELEMENT_TYPE_MAP.get(tag_name, tag_name),
            tag_name=tag_name,
            css_selector=css,
            xpath=_build_xpath(tag),
            text_content=text,
            aria_label=tag.get("aria-label", ""),
            placeholder=tag.get("placeholder", ""),
            name_attr=tag.get("name", ""),
            id_attr=tag.get("id", ""),
            data_testid=tag.get("data-testid", ""),
            class_names=" ".join(tag.get("class", [])),
            is_required=tag.has_attr("required"),
            input_type=input_type,
            parent_form_id=_parent_form_id(tag),
            section_heading=_nearest_heading(tag),
            semantic_action_name="",   # filled by AI pass
            pom_method_name="",        # filled by POM generator
        )
        elements.append(el)

    return PageInventory(
        page_url=page_url,
        page_title=page_title,
        page_name=page_name,
        crawled_at=datetime.now(timezone.utc).isoformat(),
        elements=elements,
        forms=forms,
        navigation_links=navigation_links,
    )


# ---------------------------------------------------------------------------
# AI semantic naming pass
# ---------------------------------------------------------------------------

def enrich_elements_with_ai(pages: list[PageInventory], openai_client, model: str = "gpt-4o-mini") -> None:
    """
    Use GPT to assign human-readable semantic action names to each element.
    Mutates elements in-place.  Batches elements per page to minimise API calls.
    """
    if not OPENAI_AVAILABLE or openai_client is None:
        _fallback_semantic_names(pages)
        return

    for page in pages:
        if not page.elements:
            continue

        batch = []
        for el in page.elements:
            label = (
                el.aria_label or el.text_content or el.placeholder
                or el.name_attr or el.id_attr or el.data_testid
                or f"{el.element_type} on {el.page_name}"
            )
            batch.append({
                "element_id": el.element_id,
                "type": el.element_type,
                "label": label[:80],
                "page": el.page_name,
                "section": el.section_heading,
            })

        prompt = (
            "You are a QA automation engineer naming UI elements for Page Object Models.\n"
            "For each element below, provide:\n"
            "1. semantic_action_name: CamelCase action name (e.g. SubmitLoginForm, SearchProductInput)\n"
            "2. pom_method_name: snake_case method name (e.g. submit_login_form, search_product_input)\n\n"
            "Return a JSON array with objects: {element_id, semantic_action_name, pom_method_name}\n\n"
            f"Elements:\n{json.dumps(batch, indent=2)}"
        )

        try:
            response = openai_client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
                temperature=0.1,
            )
            raw = response.choices[0].message.content
            # The model may wrap in a key — find the array
            parsed = json.loads(raw)
            items = parsed if isinstance(parsed, list) else next(
                (v for v in parsed.values() if isinstance(v, list)), []
            )
            name_map = {item["element_id"]: item for item in items}
            for el in page.elements:
                if el.element_id in name_map:
                    el.semantic_action_name = name_map[el.element_id].get("semantic_action_name", "")
                    el.pom_method_name = name_map[el.element_id].get("pom_method_name", "")
        except Exception as exc:
            logger.warning(f"AI naming failed for {page.page_url}: {exc}")

    # Fill any gaps with fallback names
    _fallback_semantic_names(pages)


def _fallback_semantic_names(pages: list[PageInventory]) -> None:
    """Rule-based semantic naming when AI is unavailable."""
    for page in pages:
        for el in page.elements:
            if el.semantic_action_name:
                continue
            label = (
                el.aria_label or el.text_content or el.placeholder
                or el.name_attr or el.id_attr or el.data_testid or el.element_type
            )
            # CamelCase
            words = re.split(r"[\s_\-]+", str(label))
            camel = "".join(w.capitalize() for w in words if w)
            el.semantic_action_name = f"{camel}{el.page_name.replace('Page','')}" or f"Element{el.element_id}"
            # snake_case
            el.pom_method_name = re.sub(r"(?<!^)(?=[A-Z])", "_", el.semantic_action_name).lower()


# ---------------------------------------------------------------------------
# POM Generator
# ---------------------------------------------------------------------------

POM_PYTHON_TEMPLATE = '''"""
{page_name} — Page Object Model
Auto-generated by Q2A with AI v2.0
Source URL: {page_url}
Generated: {generated_at}
"""
from playwright.sync_api import Page, expect


class {page_name}:
    URL = "{page_url}"

    def __init__(self, page: Page):
        self.page = page

    def navigate(self):
        self.page.goto(self.URL)
        self.page.wait_for_load_state("networkidle")

{methods}
'''

POM_TS_TEMPLATE = '''/**
 * {page_name} — Page Object Model
 * Auto-generated by Q2A with AI v2.0
 * Source URL: {page_url}
 * Generated: {generated_at}
 */
import {{ Page, expect }} from "@playwright/test";

export class {page_name} {{
  readonly URL = "{page_url}";
  constructor(private page: Page) {{}}

  async navigate() {{
    await this.page.goto(this.URL);
    await this.page.waitForLoadState("networkidle");
  }}

{methods}
}}
'''


def _python_method(el: UIElement) -> str:
    method = el.pom_method_name or f"interact_with_{el.element_id}"
    css = el.css_selector.replace('"', '\\"')
    et = el.element_type

    if et in ("button",) or (et == "input" and el.input_type in ("submit", "button")):
        return (
            f"    def {method}(self):\n"
            f'        """Click: {el.semantic_action_name} — {el.section_heading}"""\n'
            f'        self.page.locator("{css}").click()\n'
        )
    elif et in ("input", "textarea"):
        return (
            f"    def {method}(self, value: str):\n"
            f'        """Fill: {el.semantic_action_name} — {el.section_heading}"""\n'
            f'        self.page.locator("{css}").fill(value)\n'
        )
    elif et == "dropdown":
        return (
            f"    def {method}(self, value: str):\n"
            f'        """Select: {el.semantic_action_name} — {el.section_heading}"""\n'
            f'        self.page.locator("{css}").select_option(value)\n'
        )
    elif et == "link":
        return (
            f"    def {method}(self):\n"
            f'        """Click link: {el.semantic_action_name}"""\n'
            f'        self.page.locator("{css}").click()\n'
        )
    else:
        return (
            f"    def {method}(self):\n"
            f'        """Interact: {el.semantic_action_name}"""\n'
            f'        self.page.locator("{css}").click()\n'
        )


def _typescript_method(el: UIElement) -> str:
    method = re.sub(r"_([a-z])", lambda m: m.group(1).upper(), el.pom_method_name or f"interactWith_{el.element_id}")
    css = el.css_selector.replace('"', '\\"')
    et = el.element_type

    if et in ("button",) or (et == "input" and el.input_type in ("submit", "button")):
        return (
            f"  async {method}(): Promise<void> {{\n"
            f"    // Click: {el.semantic_action_name}\n"
            f'    await this.page.locator("{css}").click();\n'
            f"  }}\n"
        )
    elif et in ("input", "textarea"):
        return (
            f"  async {method}(value: string): Promise<void> {{\n"
            f"    // Fill: {el.semantic_action_name}\n"
            f'    await this.page.locator("{css}").fill(value);\n'
            f"  }}\n"
        )
    elif et == "dropdown":
        return (
            f"  async {method}(value: string): Promise<void> {{\n"
            f"    // Select: {el.semantic_action_name}\n"
            f'    await this.page.locator("{css}").selectOption(value);\n'
            f"  }}\n"
        )
    else:
        return (
            f"  async {method}(): Promise<void> {{\n"
            f"    // Interact: {el.semantic_action_name}\n"
            f'    await this.page.locator("{css}").click();\n'
            f"  }}\n"
        )


def generate_pom_files(pages: list[PageInventory], language: str = "python") -> dict[str, str]:
    """
    Generate POM source files for all crawled pages.
    Returns dict: {filename → source_code}
    """
    result: dict[str, str] = {}
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    for page in pages:
        if not page.elements:
            continue

        if language == "python":
            methods_code = "\n".join(_python_method(el) for el in page.elements)
            code = POM_PYTHON_TEMPLATE.format(
                page_name=page.page_name,
                page_url=page.page_url,
                generated_at=generated_at,
                methods=methods_code,
            )
            result[f"{page.page_name}.py"] = code

        elif language == "typescript":
            methods_code = "\n".join(_typescript_method(el) for el in page.elements)
            code = POM_TS_TEMPLATE.format(
                page_name=page.page_name,
                page_url=page.page_url,
                generated_at=generated_at,
                methods=methods_code,
            )
            result[f"{page.page_name}.ts"] = code

    return result


# ---------------------------------------------------------------------------
# HTML Element Catalog
# ---------------------------------------------------------------------------

def generate_element_catalog_html(result: CrawlResult) -> str:
    """Generate a rich HTML visual catalog of all discovered elements."""
    rows = []
    for page in result.pages:
        for el in page.elements:
            badge_color = {
                "button": "#e74c3c", "input": "#3498db", "dropdown": "#9b59b6",
                "link": "#27ae60", "textarea": "#f39c12",
            }.get(el.element_type, "#7f8c8d")
            rows.append(f"""
            <tr>
                <td><span style="background:{badge_color};color:#fff;padding:2px 8px;border-radius:12px;font-size:11px">{el.element_type}</span></td>
                <td><a href="{el.page_url}" target="_blank">{el.page_name}</a></td>
                <td><strong>{el.semantic_action_name or '—'}</strong><br><small>{el.text_content or el.aria_label or el.placeholder}</small></td>
                <td><code style="font-size:11px">{el.css_selector}</code></td>
                <td><code style="font-size:10px">{el.xpath}</code></td>
                <td><code style="font-size:11px">{el.pom_method_name or '—'}</code></td>
                <td>{'✅' if el.is_required else ''}</td>
                <td><code>{el.id_attr or el.data_testid or '—'}</code></td>
            </tr>""")

    return f"""<!DOCTYPE html>
<html>
<head>
<title>Q2A Element Catalog — {result.target_url}</title>
<meta charset="utf-8">
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; margin: 0; background: #f0f2f5; }}
  .header {{ background: linear-gradient(135deg,#1a1a2e,#16213e); color:#fff; padding:24px 32px; }}
  .header h1 {{ margin:0; font-size:22px; }}
  .header p {{ margin:4px 0 0; opacity:.7; font-size:13px; }}
  .stats {{ display:flex; gap:16px; padding:16px 32px; background:#fff; border-bottom:1px solid #e1e4e8; flex-wrap:wrap; }}
  .stat {{ background:#f8f9fa; border-radius:8px; padding:12px 20px; text-align:center; }}
  .stat .num {{ font-size:28px; font-weight:700; color:#1a1a2e; }}
  .stat .lbl {{ font-size:11px; color:#6c757d; text-transform:uppercase; letter-spacing:.5px; }}
  table {{ width:100%; border-collapse:collapse; background:#fff; margin:16px 32px; width:calc(100% - 64px); border-radius:8px; overflow:hidden; box-shadow:0 1px 3px rgba(0,0,0,.1); }}
  th {{ background:#1a1a2e; color:#fff; padding:10px 12px; text-align:left; font-size:12px; font-weight:600; text-transform:uppercase; letter-spacing:.5px; }}
  td {{ padding:8px 12px; border-bottom:1px solid #f0f2f5; font-size:13px; vertical-align:top; }}
  tr:hover td {{ background:#f8f9fa; }}
  code {{ background:#f0f2f5; padding:2px 6px; border-radius:4px; font-family:monospace; }}
  a {{ color:#0066cc; text-decoration:none; }}
  a:hover {{ text-decoration:underline; }}
</style>
</head>
<body>
<div class="header">
  <h1>🔍 Q2A Element Catalog</h1>
  <p>Target: {result.target_url} &nbsp;•&nbsp; Crawled: {result.crawl_start} &nbsp;•&nbsp; Pages: {result.pages_crawled} &nbsp;•&nbsp; Elements: {result.total_elements}</p>
</div>
<div class="stats">
  <div class="stat"><div class="num">{result.pages_crawled}</div><div class="lbl">Pages</div></div>
  <div class="stat"><div class="num">{result.total_elements}</div><div class="lbl">Elements</div></div>
  <div class="stat"><div class="num">{sum(1 for p in result.pages for e in p.elements if e.element_type == 'button')}</div><div class="lbl">Buttons</div></div>
  <div class="stat"><div class="num">{sum(1 for p in result.pages for e in p.elements if e.element_type == 'input')}</div><div class="lbl">Inputs</div></div>
  <div class="stat"><div class="num">{sum(1 for p in result.pages for e in p.elements if e.element_type == 'link')}</div><div class="lbl">Links</div></div>
  <div class="stat"><div class="num">{len(result.pages)}</div><div class="lbl">POM Files</div></div>
</div>
<table>
  <thead>
    <tr>
      <th>Type</th><th>Page</th><th>Element / Label</th><th>CSS Selector</th>
      <th>XPath</th><th>POM Method</th><th>Required</th><th>ID / testid</th>
    </tr>
  </thead>
  <tbody>
    {"".join(rows)}
  </tbody>
</table>
</body>
</html>"""


# ---------------------------------------------------------------------------
# Web Crawler (multi-page)
# ---------------------------------------------------------------------------

class WebElementCrawler:
    """
    Multi-page web crawler that discovers UI elements and generates POMs.

    Usage:
        crawler = WebElementCrawler(
            target_url="https://your-app.com",
            max_depth=2,
            language="python",
            output_dir="./output/pom",
        )
        result = crawler.crawl()
        crawler.save_outputs(result)
    """

    def __init__(
        self,
        target_url: str,
        max_depth: int = 2,
        language: str = "python",
        output_dir: str = "./output/pom",
        requires_auth: bool = False,
        login_url: str = "",
        login_username: str = "",
        login_password: str = "",
        # Extra HTTP headers injected into every request (Bearer token, API key, etc.)
        extra_headers: dict[str, str] | None = None,
        # Cookies to inject — each dict must have at least 'name' and 'value' keys
        extra_cookies: list[dict] | None = None,
        exclude_patterns: list[str] | None = None,
        openai_api_key: str | None = None,
        openai_model: str = "gpt-4o-mini",
        use_playwright: bool = True,
        # Path to SQLite DB for persisting elements; None = skip DB storage
        db_path: str | None = None,
    ):
        self.target_url = target_url.rstrip("/")
        self.base_domain = urlparse(target_url).netloc
        self.max_depth = max_depth
        self.language = language
        self.output_dir = output_dir
        self.requires_auth = requires_auth
        self.login_url = login_url
        self.login_username = login_username
        self.login_password = login_password
        self.extra_headers  = extra_headers or {}
        self.extra_cookies  = extra_cookies or []
        self.exclude_patterns = exclude_patterns or []
        self.max_pages = 50  # hard cap to prevent infinite crawl loops
        self.use_playwright = use_playwright and PLAYWRIGHT_AVAILABLE
        self.db_path = db_path

        self._ai_client = None
        if openai_api_key and OPENAI_AVAILABLE:
            self._ai_client = OpenAI(api_key=openai_api_key)
        self._openai_model = openai_model

        os.makedirs(output_dir, exist_ok=True)

    # ------------------------------------------------------------------
    # Playwright-based crawl
    # ------------------------------------------------------------------

    def _playwright_crawl(self) -> list[PageInventory]:
        """Crawl using Playwright for SPA/JS-rendered content."""
        pages_data: list[PageInventory] = []
        visited: set[str] = set()
        queue: list[tuple[str, int]] = [(self.target_url, 0)]

        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            context = browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                           "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                extra_http_headers=self.extra_headers,
                ignore_https_errors=True,
            )
            if self.extra_cookies:
                context.add_cookies(self.extra_cookies)

            if self.requires_auth and self.login_url:
                self._playwright_login(context)

            while queue:
                # ── max_pages safety brake ─────────────────────────────
                if len(pages_data) >= self.max_pages:
                    logger.info(f"Reached max_pages limit ({self.max_pages}). Stopping crawl.")
                    break

                url, depth = queue.pop(0)
                if url in visited or depth > self.max_depth:
                    continue
                if self._is_excluded(url):
                    continue

                visited.add(url)
                logger.info(f"Crawling (depth={depth}, page {len(pages_data)+1}/{self.max_pages}): {url}")

                try:
                    page = context.new_page()
                    # networkidle can hang on SPAs with polling; fall back gracefully
                    try:
                        page.goto(url, wait_until="networkidle", timeout=20000)
                    except Exception:
                        try:
                            page.wait_for_load_state("domcontentloaded", timeout=10000)
                        except Exception:
                            pass  # best-effort — grab whatever rendered
                    time.sleep(0.8)  # allow deferred JS renders
                    html = page.content()
                    inv = extract_elements_from_html(html, url)
                    logger.info(f"  → {len(inv.elements)} elements, {len(inv.navigation_links)} links found")
                    pages_data.append(inv)

                    # Enqueue discovered same-domain links
                    if depth < self.max_depth:
                        for link in inv.navigation_links:
                            if self._is_same_domain(link) and link not in visited:
                                queue.append((link, depth + 1))
                    page.close()
                except Exception as exc:
                    logger.warning(f"Failed to crawl {url}: {exc}")

            browser.close()

        return pages_data

    def _playwright_login(self, context) -> None:
        """Perform login flow via Playwright before crawling.

        Handles single-step and multi-step (email → Next → password → Submit)
        login forms.  After a successful login the **same page** is navigated to
        the target URL so that both cookies and localStorage auth tokens are
        always preserved in the context.
        """
        page = context.new_page()
        try:
            logger.info(f"Navigating to login URL: {self.login_url}")
            try:
                page.goto(self.login_url, wait_until="networkidle", timeout=15000)
            except Exception:
                try:
                    page.wait_for_load_state("domcontentloaded", timeout=8000)
                except Exception:
                    pass

            pre_login_url = page.url

            # ── Username / Email field ──────────────────────────────────
            _username_selectors = [
                'input[type="email"]',
                'input[name="email"]',
                'input[name="username"]',
                'input[name="user"]',
                'input[name="login"]',
                'input[id*="email" i]',
                'input[id*="user" i]',
                '#email', '#username', '#user', '#login',
            ]
            filled_user = False
            for sel in _username_selectors:
                try:
                    loc = page.locator(sel).first
                    if loc.count() and loc.is_visible(timeout=1500):
                        loc.clear()
                        loc.fill(self.login_username)
                        # Some React inputs need explicit input event
                        try:
                            loc.dispatch_event("input")
                            loc.dispatch_event("change")
                        except Exception:
                            pass
                        filled_user = True
                        logger.info(f"  Filled username with selector: {sel}")
                        break
                except Exception:
                    pass
            if not filled_user:
                logger.warning("  Could not find username/email input field")

            # ── Multi-step: look for a "Next / Continue" button BEFORE password ──
            _next_selectors = [
                'button:has-text("Next")',
                'button:has-text("Continue")',
                'button:has-text("Proceed")',
                'input[value="Next"]',
                'input[value="Continue"]',
                '[data-testid*="next" i]',
                '[data-testid*="continue" i]',
            ]
            for sel in _next_selectors:
                try:
                    loc = page.locator(sel).first
                    if loc.count() and loc.is_visible(timeout=800):
                        loc.click()
                        logger.info(f"  Clicked multi-step Next button: {sel}")
                        # Wait for password field to appear
                        try:
                            page.wait_for_selector(
                                'input[type="password"]', timeout=5000, state="visible"
                            )
                        except Exception:
                            time.sleep(1.5)
                        break
                except Exception:
                    pass

            # ── Password field ─────────────────────────────────────────
            _password_selectors = [
                'input[type="password"]',
                'input[name="password"]',
                'input[name="pass"]',
                'input[id*="pass" i]',
                '#password', '#pass',
            ]
            filled_pass = False
            for sel in _password_selectors:
                try:
                    loc = page.locator(sel).first
                    if loc.count() and loc.is_visible(timeout=2000):
                        loc.clear()
                        loc.fill(self.login_password)
                        try:
                            loc.dispatch_event("input")
                            loc.dispatch_event("change")
                        except Exception:
                            pass
                        filled_pass = True
                        logger.info(f"  Filled password with selector: {sel}")
                        break
                except Exception:
                    pass
            if not filled_pass:
                logger.warning("  Could not find password input field")

            # ── Submit button ──────────────────────────────────────────
            _submit_selectors = [
                'button[type="submit"]',
                'input[type="submit"]',
                'button:has-text("Login")',
                'button:has-text("Log In")',
                'button:has-text("Sign In")',
                'button:has-text("Continue")',
                'button:has-text("Next")',
                'button:has-text("Submit")',
                '[data-testid*="login" i]',
                '[data-testid*="submit" i]',
                '[data-testid*="signin" i]',
            ]
            clicked = False
            for sel in _submit_selectors:
                try:
                    loc = page.locator(sel).first
                    if loc.count() and loc.is_visible(timeout=1500):
                        loc.click()
                        clicked = True
                        logger.info(f"  Clicked submit with selector: {sel}")
                        break
                except Exception:
                    pass
            if not clicked:
                logger.warning("  Could not find submit button; trying Enter key")
                try:
                    page.keyboard.press("Enter")
                except Exception:
                    pass

            # ── Wait for navigation after submit ──────────────────────
            try:
                page.wait_for_url(
                    lambda u: u != pre_login_url,
                    timeout=12000,
                )
            except Exception:
                try:
                    page.wait_for_load_state("networkidle", timeout=10000)
                except Exception:
                    try:
                        page.wait_for_load_state("domcontentloaded", timeout=5000)
                    except Exception:
                        pass

            post_login_url = page.url
            if post_login_url != pre_login_url:
                logger.info(f"Login succeeded — redirected to: {post_login_url}")
            else:
                logger.warning(
                    f"Login may have failed — URL unchanged: {post_login_url}.  "
                    "Check credentials or login_url."
                )

            # Navigate this same page to the target URL so that localStorage
            # tokens set during login are carried into the crawl session.
            if post_login_url != pre_login_url:
                try:
                    target_origin = self.target_url.split("/")[0:3]
                    login_origin  = self.login_url.split("/")[0:3]
                    if target_origin != login_origin:
                        # Different origin: warm-up request so auth redirect cookies land
                        page.goto(self.target_url, wait_until="domcontentloaded", timeout=10000)
                        logger.info(f"  Warmed up target origin: {self.target_url}")
                except Exception:
                    pass

        except Exception as exc:
            logger.warning(f"Login sequence error: {exc}")
        finally:
            page.close()

    # ------------------------------------------------------------------
    # Requests + BS4-based crawl (fallback)
    # ------------------------------------------------------------------

    def _requests_crawl(self) -> list[PageInventory]:
        """Crawl using requests + BeautifulSoup for static HTML."""
        pages_data: list[PageInventory] = []
        visited: set[str] = set()
        queue: list[tuple[str, int]] = [(self.target_url, 0)]
        session = requests.Session()
        session.headers.update({"User-Agent": "Mozilla/5.0 (Q2A-Crawler/2.0)"})
        if self.extra_headers:
            session.headers.update(self.extra_headers)
        for ck in self.extra_cookies:
            session.cookies.set(ck.get("name", ""), ck.get("value", ""),
                                domain=ck.get("domain", ""))

        while queue:
            # ── max_pages safety brake ─────────────────────────────────
            if len(pages_data) >= self.max_pages:
                logger.info(f"Reached max_pages limit ({self.max_pages}). Stopping crawl.")
                break

            url, depth = queue.pop(0)
            if url in visited or depth > self.max_depth:
                continue
            if self._is_excluded(url):
                continue
            visited.add(url)
            logger.info(f"Crawling (requests, depth={depth}, page {len(pages_data)+1}/{self.max_pages}): {url}")

            try:
                resp = session.get(url, timeout=10, allow_redirects=True)
                resp.raise_for_status()
                content_type = resp.headers.get("content-type", "")
                if "text/html" not in content_type:
                    continue
                inv = extract_elements_from_html(resp.text, url)
                pages_data.append(inv)
                if depth < self.max_depth:
                    for link in inv.navigation_links:
                        if self._is_same_domain(link) and link not in visited:
                            queue.append((link, depth + 1))
            except Exception as exc:
                logger.warning(f"Failed to crawl {url}: {exc}")

        return pages_data

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _is_same_domain(self, url: str) -> bool:
        return urlparse(url).netloc == self.base_domain

    def _is_excluded(self, url: str) -> bool:
        path = urlparse(url).path
        return any(excl in path for excl in self.exclude_patterns)

    # ------------------------------------------------------------------
    # Main entry point
    # ------------------------------------------------------------------

    def crawl(self) -> CrawlResult:
        """Run the full crawl and return a CrawlResult."""
        start = datetime.now(timezone.utc).isoformat()
        logger.info(f"Starting crawl of {self.target_url} (depth={self.max_depth})")

        if self.use_playwright:
            logger.info("Using Playwright (JS rendering enabled)")
            pages = _run_in_playwright_thread(self._playwright_crawl)
        else:
            logger.info("Using requests+BeautifulSoup (static HTML only)")
            pages = self._requests_crawl()

        # AI semantic naming pass
        enrich_elements_with_ai(pages, self._ai_client, self._openai_model)

        # Generate POMs
        pom_files = generate_pom_files(pages, self.language)

        end = datetime.now(timezone.utc).isoformat()
        total_elements = sum(len(p.elements) for p in pages)

        result = CrawlResult(
            target_url=self.target_url,
            crawl_start=start,
            crawl_end=end,
            pages_crawled=len(pages),
            total_elements=total_elements,
            pages=pages,
            pom_files=pom_files,
        )
        logger.info(f"Crawl complete: {len(pages)} pages, {total_elements} elements")

        # Persist to SQLite database if db_path configured
        if self.db_path:
            try:
                from element_db import ElementDatabase  # local import to avoid circular dep
                db = ElementDatabase(db_path=self.db_path)
                n = db.upsert_crawl_result(result)
                logger.info(f"Saved {n} elements to DB: {self.db_path}")
            except Exception as exc:
                logger.warning(f"DB save failed (non-fatal): {exc}")

        return result

    def save_outputs(self, result: CrawlResult) -> dict[str, str]:
        """
        Persist all outputs to disk.
        Returns dict of {output_type: file_path}.
        """
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        saved: dict[str, str] = {}

        # POM files
        pom_dir = os.path.join(self.output_dir, "pom")
        os.makedirs(pom_dir, exist_ok=True)
        for filename, code in result.pom_files.items():
            fp = os.path.join(pom_dir, filename)
            with open(fp, "w", encoding="utf-8") as f:
                f.write(code)
            saved[f"pom_{filename}"] = fp

        # Element inventory JSON
        inventory_path = os.path.join(self.output_dir, f"element_inventory_{ts}.json")
        inventory = {
            "target_url": result.target_url,
            "crawl_start": result.crawl_start,
            "crawl_end": result.crawl_end,
            "pages_crawled": result.pages_crawled,
            "total_elements": result.total_elements,
            "pages": [
                {
                    "page_url": p.page_url,
                    "page_name": p.page_name,
                    "page_title": p.page_title,
                    "crawled_at": p.crawled_at,
                    "element_count": len(p.elements),
                    "elements": [asdict(e) for e in p.elements],
                    "forms": p.forms,
                }
                for p in result.pages
            ],
        }
        with open(inventory_path, "w", encoding="utf-8") as f:
            json.dump(inventory, f, indent=2)
        saved["element_inventory"] = inventory_path

        # HTML catalog
        catalog_path = os.path.join(self.output_dir, f"element_catalog_{ts}.html")
        with open(catalog_path, "w", encoding="utf-8") as f:
            f.write(generate_element_catalog_html(result))
        saved["element_catalog"] = catalog_path

        logger.info(f"Outputs saved: {list(saved.values())}")
        return saved


# ---------------------------------------------------------------------------
# CLI / standalone usage
# ---------------------------------------------------------------------------

def crawl_from_env() -> CrawlResult:
    """Run crawler using settings from environment variables (.env file)."""
    from dotenv import load_dotenv
    load_dotenv()

    target_url = os.getenv("CRAWL_TARGET_URL", "")
    if not target_url:
        raise ValueError("CRAWL_TARGET_URL not set in .env")

    exclude_raw = os.getenv("CRAWL_EXCLUDE_PATHS", "")
    exclude_patterns = [p.strip() for p in exclude_raw.split(",") if p.strip()]

    crawler = WebElementCrawler(
        target_url=target_url,
        max_depth=int(os.getenv("CRAWL_MAX_DEPTH", "2")),
        language=os.getenv("CRAWL_LANGUAGE", "python"),
        output_dir=os.getenv("OUTPUT_DIR", "./output"),
        requires_auth=os.getenv("CRAWL_REQUIRES_AUTH", "false").lower() == "true",
        login_url=os.getenv("CRAWL_LOGIN_URL", ""),
        login_username=os.getenv("CRAWL_LOGIN_USERNAME", ""),
        login_password=os.getenv("CRAWL_LOGIN_PASSWORD", ""),
        exclude_patterns=exclude_patterns,
        openai_api_key=os.getenv("OPENAI_API_KEY"),
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        use_playwright=PLAYWRIGHT_AVAILABLE,
    )

    result = crawler.crawl()
    saved = crawler.save_outputs(result)
    print(f"\n✅ Crawl complete!")
    print(f"   Pages crawled : {result.pages_crawled}")
    print(f"   Elements found: {result.total_elements}")
    print(f"   POM files     : {len(result.pom_files)}")
    for key, path in saved.items():
        print(f"   {key:20s}: {path}")
    return result


if __name__ == "__main__":
    crawl_from_env()
