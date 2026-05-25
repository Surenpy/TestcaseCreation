"""element_db.py — SQLite persistence layer for UI elements.

Schema
------
pages    — one row per crawled or manually-added page
elements — one row per UIElement, FK → pages.page_url

The database is written atomically via WAL-mode and uses
INSERT OR REPLACE so repeated crawls are fully idempotent.
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
from dataclasses import asdict
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, Optional

if TYPE_CHECKING:
    from web_element_crawler import CrawlResult, UIElement

logger = logging.getLogger(__name__)

_DEFAULT_DB = os.path.join("output", "elements.db")

# ---------------------------------------------------------------------------
# DDL
# ---------------------------------------------------------------------------

_CREATE_PAGES = """
CREATE TABLE IF NOT EXISTS pages (
    page_url        TEXT PRIMARY KEY,
    page_name       TEXT,
    page_title      TEXT,
    crawled_at      TEXT,
    element_count   INTEGER DEFAULT 0,
    target_url      TEXT,
    forms_json      TEXT
)
"""

_CREATE_ELEMENTS = """
CREATE TABLE IF NOT EXISTS elements (
    element_id            TEXT PRIMARY KEY,
    page_url              TEXT NOT NULL,
    page_name             TEXT,
    element_type          TEXT,
    tag_name              TEXT,
    css_selector          TEXT,
    xpath                 TEXT,
    text_content          TEXT,
    aria_label            TEXT,
    placeholder           TEXT,
    name_attr             TEXT,
    id_attr               TEXT,
    data_testid           TEXT,
    class_names           TEXT,
    is_required           INTEGER DEFAULT 0,
    input_type            TEXT,
    parent_form_id        TEXT,
    section_heading       TEXT,
    semantic_action_name  TEXT,
    pom_method_name       TEXT,
    captured_manually     INTEGER DEFAULT 0,
    captured_at           TEXT,
    FOREIGN KEY (page_url) REFERENCES pages (page_url)
)
"""

_CREATE_INDEXES = [
    "CREATE INDEX IF NOT EXISTS idx_el_page   ON elements (page_url)",
    "CREATE INDEX IF NOT EXISTS idx_el_type   ON elements (element_type)",
    "CREATE INDEX IF NOT EXISTS idx_el_manual ON elements (captured_manually)",
]


# ---------------------------------------------------------------------------
# ElementDatabase
# ---------------------------------------------------------------------------

class ElementDatabase:
    """SQLite-backed store for UI elements.

    Parameters
    ----------
    db_path:
        Path to the SQLite file.  Created (with parent dirs) if absent.
    """

    def __init__(self, db_path: str = _DEFAULT_DB) -> None:
        self.db_path = db_path
        parent = os.path.dirname(os.path.abspath(db_path))
        os.makedirs(parent, exist_ok=True)
        self._init_db()

    # ------------------------------------------------------------------
    # Connection helpers
    # ------------------------------------------------------------------

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(_CREATE_PAGES)
            conn.execute(_CREATE_ELEMENTS)
            for idx in _CREATE_INDEXES:
                conn.execute(idx)

    # ------------------------------------------------------------------
    # Write operations
    # ------------------------------------------------------------------

    def upsert_crawl_result(self, result: "CrawlResult") -> int:
        """Persist a full CrawlResult (all pages + elements) atomically.

        Returns
        -------
        int
            Number of elements written/updated.
        """
        total = 0
        with self._connect() as conn:
            for page in result.pages:
                conn.execute(
                    """INSERT OR REPLACE INTO pages
                       (page_url, page_name, page_title, crawled_at,
                        element_count, target_url, forms_json)
                       VALUES (?,?,?,?,?,?,?)""",
                    (
                        page.page_url,
                        page.page_name,
                        page.page_title,
                        page.crawled_at,
                        len(page.elements),
                        result.target_url,
                        json.dumps(page.forms),
                    ),
                )
                for el in page.elements:
                    d = asdict(el)
                    conn.execute(
                        """INSERT OR REPLACE INTO elements
                           (element_id, page_url, page_name, element_type, tag_name,
                            css_selector, xpath, text_content, aria_label, placeholder,
                            name_attr, id_attr, data_testid, class_names, is_required,
                            input_type, parent_form_id, section_heading,
                            semantic_action_name, pom_method_name,
                            captured_manually, captured_at)
                           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,0,?)""",
                        (
                            d["element_id"],
                            d["page_url"],
                            d["page_name"],
                            d["element_type"],
                            d["tag_name"],
                            d["css_selector"],
                            d["xpath"],
                            d["text_content"],
                            d["aria_label"],
                            d["placeholder"],
                            d["name_attr"],
                            d["id_attr"],
                            d["data_testid"],
                            d["class_names"],
                            int(d["is_required"]),
                            d["input_type"],
                            d["parent_form_id"],
                            d["section_heading"],
                            d["semantic_action_name"],
                            d["pom_method_name"],
                            datetime.now(timezone.utc).isoformat(),
                        ),
                    )
                    total += 1
        logger.info(f"ElementDatabase: upserted {total} elements from {result.target_url}")
        return total

    def upsert_element(self, el: "UIElement", captured_manually: bool = False) -> None:
        """Upsert a single UIElement, optionally marking it as manually captured.

        Use this from the Visual Element Picker to persist individual clicks.
        """
        d = asdict(el)
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            # Ensure page row exists (may not if picker captures a page not crawled)
            conn.execute(
                """INSERT OR IGNORE INTO pages
                   (page_url, page_name, page_title, crawled_at, element_count,
                    target_url, forms_json)
                   VALUES (?,?,?,?,0,?,?)""",
                (d["page_url"], d["page_name"], d["page_name"], now, d["page_url"], "[]"),
            )
            conn.execute(
                """INSERT OR REPLACE INTO elements
                   (element_id, page_url, page_name, element_type, tag_name,
                    css_selector, xpath, text_content, aria_label, placeholder,
                    name_attr, id_attr, data_testid, class_names, is_required,
                    input_type, parent_form_id, section_heading,
                    semantic_action_name, pom_method_name,
                    captured_manually, captured_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    d["element_id"],
                    d["page_url"],
                    d["page_name"],
                    d["element_type"],
                    d["tag_name"],
                    d["css_selector"],
                    d["xpath"],
                    d["text_content"],
                    d["aria_label"],
                    d["placeholder"],
                    d["name_attr"],
                    d["id_attr"],
                    d["data_testid"],
                    d["class_names"],
                    int(d["is_required"]),
                    d["input_type"],
                    d["parent_form_id"],
                    d["section_heading"],
                    d["semantic_action_name"],
                    d["pom_method_name"],
                    int(captured_manually),
                    now,
                ),
            )
            # Update page element_count
            conn.execute(
                "UPDATE pages SET element_count = (SELECT COUNT(*) FROM elements WHERE page_url = ?) "
                "WHERE page_url = ?",
                (d["page_url"], d["page_url"]),
            )

    # ------------------------------------------------------------------
    # Read operations
    # ------------------------------------------------------------------

    def get_all_elements(self) -> list[dict]:
        """Return every element, ordered by page then type."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM elements ORDER BY page_url, element_type"
            ).fetchall()
            return [dict(r) for r in rows]

    def get_elements_by_page(self, page_url: str) -> list[dict]:
        """Return all elements belonging to *page_url*."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM elements WHERE page_url = ? ORDER BY element_type",
                (page_url,),
            ).fetchall()
            return [dict(r) for r in rows]

    def search_elements(self, query: str) -> list[dict]:
        """Full-text search across selector, action name, labels, id fields."""
        like = f"%{query}%"
        with self._connect() as conn:
            rows = conn.execute(
                """SELECT * FROM elements WHERE
                   css_selector          LIKE ? OR
                   semantic_action_name  LIKE ? OR
                   text_content          LIKE ? OR
                   aria_label            LIKE ? OR
                   placeholder           LIKE ? OR
                   id_attr               LIKE ? OR
                   data_testid           LIKE ? OR
                   name_attr             LIKE ?
                   ORDER BY page_url, element_type""",
                (like,) * 8,
            ).fetchall()
            return [dict(r) for r in rows]

    def get_all_pages(self) -> list[dict]:
        """Return all crawled pages, newest first."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM pages ORDER BY crawled_at DESC"
            ).fetchall()
            return [dict(r) for r in rows]

    def get_stats(self) -> dict:
        """Return high-level statistics about the stored elements."""
        with self._connect() as conn:
            total_el    = conn.execute("SELECT COUNT(*) FROM elements").fetchone()[0]
            total_pages = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
            manual_cnt  = conn.execute(
                "SELECT COUNT(*) FROM elements WHERE captured_manually = 1"
            ).fetchone()[0]
            by_type = conn.execute(
                "SELECT element_type, COUNT(*) cnt "
                "FROM elements GROUP BY element_type ORDER BY cnt DESC"
            ).fetchall()
        return {
            "total_elements": total_el,
            "total_pages": total_pages,
            "manually_captured": manual_cnt,
            "by_type": {r["element_type"]: r["cnt"] for r in by_type},
        }

    def delete_page(self, page_url: str) -> int:
        """Delete a page and all its elements.  Returns number of elements deleted."""
        with self._connect() as conn:
            n = conn.execute(
                "SELECT COUNT(*) FROM elements WHERE page_url = ?", (page_url,)
            ).fetchone()[0]
            conn.execute("DELETE FROM elements WHERE page_url = ?", (page_url,))
            conn.execute("DELETE FROM pages WHERE page_url = ?", (page_url,))
        return n

    def get_as_dataframe(self) -> Any:
        """Return all elements as a pandas DataFrame (requires pandas)."""
        import pandas as pd  # noqa: PLC0415
        rows = self.get_all_elements()
        if not rows:
            return pd.DataFrame(columns=[
                "element_id", "page_url", "page_name", "element_type",
                "css_selector", "xpath", "text_content", "aria_label",
                "placeholder", "id_attr", "data_testid", "name_attr",
                "semantic_action_name", "pom_method_name", "captured_manually",
            ])
        return pd.DataFrame(rows)

    def export_json(self) -> str:
        """Serialise entire database to a JSON string."""
        pages = self.get_all_pages()
        for p in pages:
            p["elements"] = self.get_elements_by_page(p["page_url"])
        return json.dumps(pages, indent=2, default=str)
