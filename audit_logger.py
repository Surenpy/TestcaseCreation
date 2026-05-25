"""
Audit Logger — Phase 5 Enterprise Hardening
Structured audit trail for all generation, approval, and push events.
Stores events in SQLite (local) and writes JSON lines to audit.log.

Usage:
    from audit_logger import audit
    audit.log("tc_generated", user="admin", epic_key="CS-1", tc_count=12)
    audit.log("tc_approved", user="admin", tc_id="TC_CS_1_001")
    audit.log("zephyr_push", user="admin", tc_ids=["TC_CS_1_001"], cycle="Sprint-42")
"""

import json
import logging
import os
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

_AUDIT_DB = Path(os.getenv("AUDIT_DB", str(Path(__file__).parent / ".q2a_audit.db")))
_AUDIT_LOG = Path(os.getenv("AUDIT_LOG", str(Path(__file__).parent / "audit.log")))

_lock = threading.Lock()

# ── File logger (JSON Lines) ─────────────────────────────────────────────────
_file_logger = logging.getLogger("q2a.audit")
_file_logger.setLevel(logging.INFO)
_file_logger.propagate = False

if not _file_logger.handlers:
    _handler = logging.FileHandler(_AUDIT_LOG, encoding="utf-8")
    _handler.setFormatter(logging.Formatter("%(message)s"))
    _file_logger.addHandler(_handler)


class AuditLogger:
    """Thread-safe audit logger backed by SQLite + JSON log file."""

    def __init__(self, db_path: Path = _AUDIT_DB):
        self._db_path = db_path
        self._init_db()

    # ── DB setup ──────────────────────────────────────────────────────────
    def _init_db(self):
        with _lock, sqlite3.connect(self._db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS audit_events (
                    id         INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp  TEXT    NOT NULL,
                    event_type TEXT    NOT NULL,
                    user       TEXT    DEFAULT '',
                    details    TEXT    DEFAULT '{}',
                    ip_address TEXT    DEFAULT ''
                )
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_audit_ts
                ON audit_events(timestamp)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_audit_type
                ON audit_events(event_type)
            """)

    # ── Log an event ──────────────────────────────────────────────────────
    def log(
        self,
        event_type: str,
        user: str = "",
        ip_address: str = "",
        **details: Any,
    ):
        """Record an audit event.

        Args:
            event_type: e.g. ``tc_generated``, ``tc_approved``, ``zephyr_push``, ``login``, ``settings_changed``.
            user:       Username or 'system'.
            ip_address: Client IP (when available).
            **details:  Arbitrary key-value pairs stored as JSON.
        """
        ts = datetime.now(timezone.utc).isoformat()
        detail_json = json.dumps(details, default=str)

        # SQLite
        with _lock, sqlite3.connect(self._db_path) as conn:
            conn.execute(
                "INSERT INTO audit_events (timestamp, event_type, user, details, ip_address) "
                "VALUES (?, ?, ?, ?, ?)",
                (ts, event_type, user, detail_json, ip_address),
            )

        # JSON Lines file
        record = {
            "timestamp": ts,
            "event_type": event_type,
            "user": user,
            "ip_address": ip_address,
            **details,
        }
        _file_logger.info(json.dumps(record, default=str))

    # ── Query helpers ─────────────────────────────────────────────────────
    def get_events(
        self,
        event_type: Optional[str] = None,
        user: Optional[str] = None,
        limit: int = 100,
        since: Optional[str] = None,
    ) -> list[dict]:
        """Fetch recent audit events with optional filters."""
        clauses = []
        params: list[Any] = []

        if event_type:
            clauses.append("event_type = ?")
            params.append(event_type)
        if user:
            clauses.append("user = ?")
            params.append(user)
        if since:
            clauses.append("timestamp >= ?")
            params.append(since)

        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        query = f"SELECT id, timestamp, event_type, user, details, ip_address FROM audit_events {where} ORDER BY id DESC LIMIT ?"
        params.append(limit)

        with _lock, sqlite3.connect(self._db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(query, params).fetchall()

        return [
            {
                "id": r["id"],
                "timestamp": r["timestamp"],
                "event_type": r["event_type"],
                "user": r["user"],
                "details": json.loads(r["details"]),
                "ip_address": r["ip_address"],
            }
            for r in rows
        ]

    def count_events(self, event_type: Optional[str] = None) -> int:
        """Count total events, optionally filtered by type."""
        if event_type:
            query = "SELECT COUNT(*) FROM audit_events WHERE event_type = ?"
            params: tuple = (event_type,)
        else:
            query = "SELECT COUNT(*) FROM audit_events"
            params = ()

        with _lock, sqlite3.connect(self._db_path) as conn:
            return conn.execute(query, params).fetchone()[0]


# ── Module-level singleton ────────────────────────────────────────────────────
audit = AuditLogger()
