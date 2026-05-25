"""confluence_agent.py — Confluence integration for requirements import (Phase 3).

Connects to Confluence Cloud or Server/Data Center to fetch pages and extract
requirements (headings, tables, acceptance criteria) which can be used as
stories for AI test-case generation.

Supported APIs
--------------
- **Confluence Cloud** : ``https://<org>.atlassian.net/wiki``
  Auth: Basic (email + Atlassian API token)
- **Confluence Server / DC** : ``https://confluence.yourorg.com``
  Auth: Basic (username + password or PAT token)

Usage::

    from confluence_agent import ConfluenceAgent

    agent = ConfluenceAgent(
        base_url="https://yourorg.atlassian.net/wiki",
        user="you@email.com",
        api_token="your-atlassian-api-token",
    )

    ok = agent.test_connection()
    spaces = agent.get_spaces()
    pages  = agent.search_pages("user story", space_key="PROJ")
    reqs   = agent.extract_requirements("12345678")
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Optional
from urllib.parse import urljoin, urlparse

try:
    import requests
    from requests.auth import HTTPBasicAuth
    REQUESTS_AVAILABLE = True
except ImportError:
    REQUESTS_AVAILABLE = False

try:
    from bs4 import BeautifulSoup
    BS4_AVAILABLE = True
except ImportError:
    BS4_AVAILABLE = False


# ─────────────────────────────────────────────────────────────────────────────
# Data models
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class ConfluenceSpace:
    key: str
    name: str
    url: str = ""
    space_type: str = "global"
    description: str = ""


@dataclass
class ConfluencePage:
    page_id: str
    title: str
    url: str = ""
    space_key: str = ""
    space_name: str = ""
    last_modified: str = ""
    author: str = ""
    body_html: str = ""
    body_text: str = ""


@dataclass
class ConfluenceRequirement:
    """A single requirement extracted from a Confluence page."""

    req_id: str
    title: str
    description: str = ""
    acceptance_criteria: list[str] = field(default_factory=list)
    source_page_id: str = ""
    source_page_title: str = ""
    source_page_url: str = ""

    def to_story_dict(self) -> dict:
        """Convert to the ``story`` dict format consumed by ZephyrTestCaseGenerator."""
        return {
            "key":                  self.req_id,
            "summary":              self.title,
            "description":          self.description,
            "acceptance_criteria":  "\n".join(self.acceptance_criteria),
            "source":               "confluence",
            "source_page_id":       self.source_page_id,
            "source_page_url":      self.source_page_url,
        }


# ─────────────────────────────────────────────────────────────────────────────
# Agent
# ─────────────────────────────────────────────────────────────────────────────

class ConfluenceAgent:
    """REST API client for Confluence Cloud / Server.

    Parameters
    ----------
    base_url:
        Root URL of your Confluence instance.  For Cloud this is typically
        ``https://yourorg.atlassian.net`` (the ``/wiki`` suffix is added
        automatically if missing).  For Server it's the bare install URL.
    user:
        Confluence username / email address.
    api_token:
        Atlassian Cloud API token **or** Confluence Server password / PAT.
    timeout:
        HTTP request timeout in seconds.
    """

    def __init__(
        self,
        base_url: str,
        user: str,
        api_token: str,
        timeout: int = 20,
    ) -> None:
        if not REQUESTS_AVAILABLE:
            raise RuntimeError("Install 'requests' to use ConfluenceAgent: pip install requests")

        # Normalise base URL — ensure /wiki suffix for Cloud
        base = base_url.rstrip("/")
        parsed = urlparse(base)
        if parsed.netloc.endswith("atlassian.net") and not base.endswith("/wiki"):
            base = base + "/wiki"
        self._base = base
        self._rest_v1 = f"{base}/rest/api"
        self._auth = HTTPBasicAuth(user, api_token)
        self._timeout = timeout
        self._session = requests.Session()
        self._session.auth = self._auth
        self._session.headers.update({
            "Accept":       "application/json",
            "Content-Type": "application/json",
        })

    # ──────────────────────────────────────────────────────────────────────
    # Connection
    # ──────────────────────────────────────────────────────────────────────

    def test_connection(self) -> dict[str, Any]:
        """Test connectivity and return a status dict.

        Returns
        -------
        dict with keys: ``ok`` (bool), ``message`` (str), ``server_title`` (str).
        """
        try:
            resp = self._session.get(
                f"{self._rest_v1}/space",
                params={"limit": 1},
                timeout=self._timeout,
            )
            if resp.status_code == 200:
                data = resp.json()
                count = data.get("size", "?")
                return {
                    "ok": True,
                    "message": f"Connected — {count} space(s) accessible",
                    "server_title": "",
                }
            elif resp.status_code == 401:
                return {"ok": False, "message": "Authentication failed — check user + token", "server_title": ""}
            elif resp.status_code == 403:
                return {"ok": False, "message": "Access denied — check permissions", "server_title": ""}
            else:
                return {"ok": False, "message": f"HTTP {resp.status_code}: {resp.text[:200]}", "server_title": ""}
        except requests.exceptions.ConnectionError:
            return {"ok": False, "message": "Cannot reach Confluence — check base URL", "server_title": ""}
        except Exception as exc:
            return {"ok": False, "message": str(exc)[:300], "server_title": ""}

    # ──────────────────────────────────────────────────────────────────────
    # Spaces
    # ──────────────────────────────────────────────────────────────────────

    def get_spaces(self, limit: int = 50) -> list[ConfluenceSpace]:
        """Return a list of accessible Confluence spaces."""
        spaces: list[ConfluenceSpace] = []
        start = 0
        while True:
            resp = self._session.get(
                f"{self._rest_v1}/space",
                params={"limit": min(limit, 50), "start": start, "type": "global"},
                timeout=self._timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            results = data.get("results", [])
            for s in results:
                spaces.append(ConfluenceSpace(
                    key=s.get("key", ""),
                    name=s.get("name", ""),
                    url=urljoin(self._base, s.get("_links", {}).get("webui", "")),
                    space_type=s.get("type", "global"),
                    description=s.get("description", {}).get("plain", {}).get("value", ""),
                ))
            if data.get("_links", {}).get("next"):
                start += len(results)
            else:
                break
            if len(spaces) >= limit:
                break
        return spaces

    # ──────────────────────────────────────────────────────────────────────
    # Pages
    # ──────────────────────────────────────────────────────────────────────

    def get_pages_in_space(
        self,
        space_key: str,
        limit: int = 50,
        title_filter: str = "",
    ) -> list[ConfluencePage]:
        """Return pages in *space_key*, optionally filtered by title substring."""
        pages: list[ConfluencePage] = []
        params: dict = {
            "spaceKey": space_key,
            "type":     "page",
            "limit":    min(limit, 50),
            "start":    0,
            "expand":   "version,space",
        }
        if title_filter:
            params["title"] = title_filter

        while len(pages) < limit:
            resp = self._session.get(
                f"{self._rest_v1}/content",
                params=params,
                timeout=self._timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            results = data.get("results", [])
            for p in results:
                pages.append(self._page_from_result(p))
            if data.get("_links", {}).get("next"):
                params["start"] += len(results)
            else:
                break
        return pages[:limit]

    def search_pages(
        self,
        query: str,
        space_key: str = "",
        limit: int = 20,
    ) -> list[ConfluencePage]:
        """Full-text search for pages matching *query*."""
        # Escape CQL special characters to prevent injection
        def _escape_cql(value: str) -> str:
            for ch in ('"', "'", "\\"):
                value = value.replace(ch, "\\" + ch)
            return value

        cql = f'type=page AND text~"{_escape_cql(query)}"'
        if space_key:
            cql += f' AND space.key="{_escape_cql(space_key)}"'
        resp = self._session.get(
            f"{self._rest_v1}/content/search",
            params={"cql": cql, "limit": limit, "expand": "space,version"},
            timeout=self._timeout,
        )
        resp.raise_for_status()
        return [self._page_from_result(p) for p in resp.json().get("results", [])]

    def get_page(self, page_id: str) -> ConfluencePage:
        """Fetch a single page including its body HTML."""
        resp = self._session.get(
            f"{self._rest_v1}/content/{page_id}",
            params={"expand": "body.storage,version,space,ancestors"},
            timeout=self._timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        page = self._page_from_result(data)
        page.body_html = data.get("body", {}).get("storage", {}).get("value", "")
        if BS4_AVAILABLE and page.body_html:
            page.body_text = BeautifulSoup(page.body_html, "html.parser").get_text(separator="\n")
        return page

    def get_page_by_url(self, url: str) -> ConfluencePage:
        """Fetch a page from its browser URL or numeric ID string."""
        # If it's a numeric ID, use directly
        stripped = url.strip()
        if stripped.isdigit():
            return self.get_page(stripped)
        # Try to extract ID from URL patterns like /pages/12345 or ?pageId=12345
        m = re.search(r"/pages/(\d+)", stripped) or re.search(r"pageId=(\d+)", stripped)
        if m:
            return self.get_page(m.group(1))
        raise ValueError(
            f"Cannot extract page ID from: {url!r}  "
            "Pass a numeric page ID or a URL containing /pages/<id> or pageId=<id>."
        )

    # ──────────────────────────────────────────────────────────────────────
    # Requirements extraction
    # ──────────────────────────────────────────────────────────────────────

    def extract_requirements(
        self, page_id: str, prefix: str = "REQ"
    ) -> list[ConfluenceRequirement]:
        """Parse a Confluence page and extract requirements.

        Extraction strategy (tries in order, takes first that yields results):
        1. **Table rows** — if the page has a table with a "Requirement" or
           "User Story" heading column, each row becomes a requirement.
        2. **Heading-separated sections** — h2/h3 headings define requirement
           titles; the following paragraphs are the description; bullet lists
           under those headings are acceptance criteria.
        3. **Bullet list** — top-level bullet items as requirements.
        4. **Full page text** — fallback, returns the entire page as one req.
        """
        page = self.get_page(page_id)
        if not page.body_html:
            return [ConfluenceRequirement(
                req_id=f"{prefix}-1",
                title=page.title,
                description=page.body_text[:2000],
                source_page_id=page_id,
                source_page_title=page.title,
                source_page_url=page.url,
            )]

        if not BS4_AVAILABLE:
            # BeautifulSoup not available — return whole page as one requirement
            return [ConfluenceRequirement(
                req_id=f"{prefix}-1",
                title=page.title,
                description=(page.body_text or page.body_html)[:2000],
                source_page_id=page_id,
                source_page_title=page.title,
                source_page_url=page.url,
            )]

        soup = BeautifulSoup(page.body_html, "html.parser")

        # Strategy 1: structured table
        reqs = self._extract_from_table(soup, page, prefix)
        if reqs:
            return reqs

        # Strategy 2: heading-delimited sections
        reqs = self._extract_from_headings(soup, page, prefix)
        if reqs:
            return reqs

        # Strategy 3: top-level bullet list
        reqs = self._extract_from_bullets(soup, page, prefix)
        if reqs:
            return reqs

        # Strategy 4: whole page as single requirement
        return [ConfluenceRequirement(
            req_id=f"{prefix}-1",
            title=page.title,
            description=soup.get_text(separator="\n")[:2000],
            source_page_id=page_id,
            source_page_title=page.title,
            source_page_url=page.url,
        )]

    # ──────────────────────────────────────────────────────────────────────
    # Internal helpers
    # ──────────────────────────────────────────────────────────────────────

    def _page_from_result(self, data: dict) -> ConfluencePage:
        links = data.get("_links", {})
        web_ui = links.get("webui", "")
        full_url = urljoin(self._base, web_ui) if web_ui else ""
        version_info = data.get("version", {})
        space = data.get("space", {})
        return ConfluencePage(
            page_id=str(data.get("id", "")),
            title=data.get("title", ""),
            url=full_url,
            space_key=space.get("key", ""),
            space_name=space.get("name", ""),
            last_modified=version_info.get("when", ""),
            author=version_info.get("by", {}).get("displayName", ""),
        )

    def _extract_from_table(
        self, soup: "BeautifulSoup", page: ConfluencePage, prefix: str
    ) -> list[ConfluenceRequirement]:
        """Look for tables with requirement-like column headers."""
        _TITLE_COLS = {"requirement", "user story", "story", "feature", "title", "name", "id"}
        _DESC_COLS  = {"description", "detail", "overview", "as a", "i want"}
        _AC_COLS    = {"acceptance criteria", "ac", "given", "scenario", "criteria", "conditions"}

        requirements: list[ConfluenceRequirement] = []

        for table in soup.find_all("table"):
            # Find header row
            headers: list[str] = []
            th_row = table.find("tr")
            if not th_row:
                continue
            for cell in th_row.find_all(["th", "td"]):
                headers.append(cell.get_text(strip=True).lower())

            title_idx = next((i for i, h in enumerate(headers) if any(k in h for k in _TITLE_COLS)), -1)
            desc_idx  = next((i for i, h in enumerate(headers) if any(k in h for k in _DESC_COLS)), -1)
            ac_idx    = next((i for i, h in enumerate(headers) if any(k in h for k in _AC_COLS)), -1)

            if title_idx == -1:
                continue

            rows = table.find_all("tr")[1:]  # skip header
            for row_idx, row in enumerate(rows, start=1):
                cells = row.find_all(["td", "th"])
                if len(cells) <= title_idx:
                    continue
                title_text = cells[title_idx].get_text(strip=True)
                if not title_text:
                    continue

                desc_text = cells[desc_idx].get_text(separator="\n", strip=True) if desc_idx != -1 and len(cells) > desc_idx else ""
                ac_text   = cells[ac_idx].get_text(separator="\n", strip=True)   if ac_idx  != -1 and len(cells) > ac_idx  else ""

                requirements.append(ConfluenceRequirement(
                    req_id=f"{prefix}-{row_idx}",
                    title=title_text,
                    description=desc_text,
                    acceptance_criteria=[ac_text] if ac_text else [],
                    source_page_id=page.page_id,
                    source_page_title=page.title,
                    source_page_url=page.url,
                ))

        return requirements

    def _extract_from_headings(
        self, soup: "BeautifulSoup", page: ConfluencePage, prefix: str
    ) -> list[ConfluenceRequirement]:
        """Split page at h2/h3 headings; body text → description, bullets → AC."""
        requirements: list[ConfluenceRequirement] = []
        headings = soup.find_all(["h2", "h3"])
        if not headings:
            return []

        for idx, heading in enumerate(headings, start=1):
            title_text = heading.get_text(strip=True)
            if not title_text or len(title_text) < 5:
                continue

            # Collect siblings until next heading of same or higher level
            desc_parts: list[str] = []
            ac_items: list[str]   = []
            sibling = heading.find_next_sibling()
            while sibling:
                if sibling.name in {"h1", "h2", "h3"}:
                    break
                if sibling.name in {"ul", "ol"}:
                    for li in sibling.find_all("li"):
                        text = li.get_text(strip=True)
                        if text:
                            # Heuristic: short items with Given/When/Then are AC
                            low = text.lower()
                            if any(low.startswith(k) for k in ("given", "when", "then", "and", "but")):
                                ac_items.append(text)
                            else:
                                desc_parts.append(f"• {text}")
                elif sibling.name == "p":
                    text = sibling.get_text(strip=True)
                    if text:
                        desc_parts.append(text)
                sibling = sibling.find_next_sibling()

            requirements.append(ConfluenceRequirement(
                req_id=f"{prefix}-{idx}",
                title=title_text,
                description="\n".join(desc_parts)[:1500],
                acceptance_criteria=ac_items,
                source_page_id=page.page_id,
                source_page_title=page.title,
                source_page_url=page.url,
            ))

        return requirements

    def _extract_from_bullets(
        self, soup: "BeautifulSoup", page: ConfluencePage, prefix: str
    ) -> list[ConfluenceRequirement]:
        """Treat each top-level bullet item as a requirement."""
        requirements: list[ConfluenceRequirement] = []
        for ul in soup.find_all(["ul", "ol"]):
            # Only top-level lists (not nested)
            if ul.find_parent(["ul", "ol"]):
                continue
            for idx, li in enumerate(ul.find_all("li", recursive=False), start=1):
                text = li.get_text(strip=True)
                if text:
                    requirements.append(ConfluenceRequirement(
                        req_id=f"{prefix}-{idx}",
                        title=text[:120],
                        description=text,
                        source_page_id=page.page_id,
                        source_page_title=page.title,
                        source_page_url=page.url,
                    ))
            if requirements:
                break  # use first list found
        return requirements


# ─────────────────────────────────────────────────────────────────────────────
# Convenience factory
# ─────────────────────────────────────────────────────────────────────────────

def agent_from_settings() -> Optional[ConfluenceAgent]:
    """Build a :class:`ConfluenceAgent` from ``settings_manager`` defaults.

    Returns ``None`` if required credentials are not configured.
    """
    try:
        from settings_manager import get_setting
        base  = get_setting("confluence_base") or ""
        user  = get_setting("confluence_user") or ""
        token = get_setting("confluence_token") or ""
        if base and user and token:
            return ConfluenceAgent(base_url=base, user=user, api_token=token)
    except Exception:
        pass
    return None


# ─────────────────────────────────────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse
    import json as _json
    import os
    import sys

    parser = argparse.ArgumentParser(description="Confluence requirements extractor")
    parser.add_argument("page_id", nargs="?", help="Confluence page ID to extract from")
    parser.add_argument("--base",    default=os.getenv("CONFLUENCE_BASE", ""), help="Confluence base URL")
    parser.add_argument("--user",    default=os.getenv("CONFLUENCE_USER", ""), help="Username / email")
    parser.add_argument("--token",   default=os.getenv("CONFLUENCE_TOKEN", ""), help="API token")
    parser.add_argument("--spaces",  action="store_true", help="List all spaces")
    parser.add_argument("--search",  default="",  help="Search text for pages")
    parser.add_argument("--space",   default="",  help="Limit search to space key")
    parser.add_argument("--prefix",  default="REQ", help="Requirement ID prefix")
    parser.add_argument("--output",  default="",  help="Output JSON file path")
    args = parser.parse_args()

    if not args.base or not args.user or not args.token:
        print("ERROR: --base, --user, and --token are required (or set CONFLUENCE_BASE/USER/TOKEN env vars)")
        sys.exit(1)

    agent = ConfluenceAgent(base_url=args.base, user=args.user, api_token=args.token)

    conn = agent.test_connection()
    print(f"Connection: {'✅' if conn['ok'] else '❌'} {conn['message']}")
    if not conn["ok"]:
        sys.exit(1)

    if args.spaces:
        spaces = agent.get_spaces()
        print(f"\n{len(spaces)} spaces:")
        for s in spaces:
            print(f"  {s.key}  —  {s.name}")
        sys.exit(0)

    if args.search:
        pages = agent.search_pages(args.search, space_key=args.space)
        print(f"\nFound {len(pages)} pages:")
        for p in pages:
            print(f"  [{p.page_id}]  {p.title}  ({p.space_key})")
        sys.exit(0)

    if args.page_id:
        reqs = agent.extract_requirements(args.page_id, prefix=args.prefix)
        print(f"\nExtracted {len(reqs)} requirements from page {args.page_id}:")
        for r in reqs:
            print(f"  {r.req_id}: {r.title}")
            if r.acceptance_criteria:
                print(f"    AC: {r.acceptance_criteria[0][:80]}...")
        if args.output:
            import pathlib
            out = [r.to_story_dict() for r in reqs]
            pathlib.Path(args.output).write_text(_json.dumps(out, indent=2), encoding="utf-8")
            print(f"\nSaved to {args.output}")
    else:
        parser.print_help()
