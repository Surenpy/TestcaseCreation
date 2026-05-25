"""execution_feedback_agent.py — Phase 4: Closed-Loop Execution Feedback.

Parses test execution results from multiple formats and closes the loop between
test generation and execution outcomes:

  1. **Parse** JUnit XML / Allure JSON / Playwright JSON result files
  2. **Match** results back to originally generated test case IDs
  3. **Detect** flaky tests (pass/fail oscillation across runs stored in an
     SQLite history table)
  4. **Recalculate** coverage: design coverage vs execution-verified coverage
  5. **Push** results to Zephyr Scale via REST API (optional)
  6. **File** Jira bugs for consistently failing tests (optional)

Supported input formats
-----------------------
- **JUnit XML**  — pytest, Maven Surefire, any xUnit runner
- **Allure JSON** — allure-pytest results directory (``allure_results/``)
- **Playwright JSON** — ``--reporter=json`` output file

Quick usage::

    from execution_feedback_agent import ExecutionFeedbackAgent, parse_results

    # Parse a junit-xml file
    results = parse_results("test-results/results.xml", fmt="junit")

    # Or let the agent auto-detect format
    agent = ExecutionFeedbackAgent()
    report = agent.run("test-results/", test_cases=my_cases)
    print(report.summary())
"""

from __future__ import annotations

import json
import os
import sqlite3
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional


# ===========================================================================
# Data models
# ===========================================================================

@dataclass
class TestResult:
    """A single test-case execution result."""

    name: str
    """Test name as reported by the runner (class.method or scenario title)."""

    status: str
    """Normalised outcome: ``"passed"`` | ``"failed"`` | ``"skipped"`` | ``"error"``."""

    duration_ms: float = 0.0
    """Wall-clock time in milliseconds."""

    error_message: str = ""
    """Human-readable failure message (empty on pass)."""

    error_type: str = ""
    """Exception class or failure category."""

    tc_id: Optional[str] = None
    """Matched test case ID (e.g. ``"TC-0042"``) — populated by
    :meth:`ExecutionFeedbackAgent.match_to_test_cases`."""

    timestamp: str = ""
    """ISO-8601 start time of the test (if available)."""

    suite: str = ""
    """Test suite / class name."""

    @property
    def passed(self) -> bool:
        return self.status == "passed"

    @property
    def failed(self) -> bool:
        return self.status in ("failed", "error")

    @property
    def skipped(self) -> bool:
        return self.status == "skipped"


@dataclass
class FeedbackReport:
    """Aggregated execution feedback for a single run."""

    run_id: str
    """Unique identifier for this run (timestamp-based by default)."""

    total: int = 0
    passed: int = 0
    failed: int = 0
    skipped: int = 0
    errors: int = 0

    flaky_tests: list[str] = field(default_factory=list)
    """Names of tests that oscillated between pass and fail across recent runs."""

    new_bugs: list[dict] = field(default_factory=list)
    """Jira issues filed for consistently failing tests (populated if Jira enabled)."""

    results: list[TestResult] = field(default_factory=list)

    source_file: str = ""
    source_format: str = ""

    def summary(self) -> str:
        lines = [
            f"Run: {self.run_id}",
            f"Total: {self.total}  Passed: {self.passed}  Failed: {self.failed}"
            f"  Skipped: {self.skipped}  Errors: {self.errors}",
            f"Pass rate: {self.pass_rate:.1f}%",
        ]
        if self.flaky_tests:
            lines.append(f"Flaky tests ({len(self.flaky_tests)}): "
                         + ", ".join(self.flaky_tests[:5]))
        return "\n".join(lines)

    @property
    def pass_rate(self) -> float:
        eligible = self.total - self.skipped
        return (self.passed / eligible * 100) if eligible else 0.0

    def to_dict(self) -> dict:
        return {
            "run_id": self.run_id,
            "total": self.total,
            "passed": self.passed,
            "failed": self.failed,
            "skipped": self.skipped,
            "errors": self.errors,
            "pass_rate": round(self.pass_rate, 2),
            "flaky_tests": self.flaky_tests,
            "new_bugs": self.new_bugs,
            "source_file": self.source_file,
            "source_format": self.source_format,
            "results": [
                {
                    "name": r.name,
                    "status": r.status,
                    "duration_ms": r.duration_ms,
                    "error_message": r.error_message,
                    "error_type": r.error_type,
                    "tc_id": r.tc_id,
                    "suite": r.suite,
                    "timestamp": r.timestamp,
                }
                for r in self.results
            ],
        }


# ===========================================================================
# Parsers
# ===========================================================================

class JUnitXMLParser:
    """Parse JUnit XML test report files.

    Handles both single ``<testsuite>`` documents (pytest default) and
    ``<testsuites>`` wrapper files (Maven Surefire).
    """

    def parse(self, path: str | Path) -> list[TestResult]:
        """Return a list of :class:`TestResult` parsed from *path*."""
        results: list[TestResult] = []
        tree = ET.parse(str(path))
        root = tree.getroot()

        # Support both <testsuites> wrapper and bare <testsuite>
        suites = (
            root.findall("testsuite")
            if root.tag == "testsuites"
            else [root]
        )

        for suite in suites:
            suite_name = suite.get("name", "")
            for tc in suite.findall("testcase"):
                name = tc.get("name", "")
                classname = tc.get("classname", "")
                full_name = f"{classname}.{name}" if classname else name
                duration_s = float(tc.get("time", 0) or 0)

                failure = tc.find("failure")
                error   = tc.find("error")
                skipped = tc.find("skipped")

                if failure is not None:
                    status = "failed"
                    err_msg  = failure.get("message", "") or (failure.text or "")
                    err_type = failure.get("type", "")
                elif error is not None:
                    status = "error"
                    err_msg  = error.get("message", "") or (error.text or "")
                    err_type = error.get("type", "")
                elif skipped is not None:
                    status = "skipped"
                    err_msg  = skipped.get("message", "") or ""
                    err_type = ""
                else:
                    status = "passed"
                    err_msg  = ""
                    err_type = ""

                results.append(TestResult(
                    name=full_name,
                    status=status,
                    duration_ms=duration_s * 1000,
                    error_message=err_msg[:2000],
                    error_type=err_type,
                    suite=suite_name,
                    timestamp=tc.get("timestamp", ""),
                ))

        return results


class AllureJSONParser:
    """Parse an Allure results directory (``allure_results/`` by default).

    Each test produces a ``*-result.json`` file.  Allure's status values
    (``passed``, ``failed``, ``broken``, ``skipped``, ``unknown``) are mapped
    to the normalised set used by :class:`TestResult`.
    """

    _STATUS_MAP = {
        "passed":  "passed",
        "failed":  "failed",
        "broken":  "error",
        "skipped": "skipped",
        "unknown": "skipped",
    }

    def parse(self, results_dir: str | Path) -> list[TestResult]:
        """Parse all ``*-result.json`` files in *results_dir*."""
        results: list[TestResult] = []
        dir_path = Path(results_dir)
        if not dir_path.is_dir():
            raise FileNotFoundError(f"Allure results directory not found: {results_dir}")

        for jf in sorted(dir_path.glob("*-result.json")):
            try:
                data = json.loads(jf.read_text(encoding="utf-8"))
            except Exception:
                continue

            raw_status = data.get("status", "unknown")
            status = self._STATUS_MAP.get(raw_status, "skipped")

            # Extract failure message
            err_msg = ""
            err_type = ""
            sd = data.get("statusDetails", {})
            if sd:
                err_msg  = sd.get("message", "") or ""
                err_type = sd.get("trace", "")[:500] if sd.get("trace") else ""

            # Duration
            start_ms = data.get("start", 0) or 0
            stop_ms  = data.get("stop", 0) or 0
            duration_ms = max(0, stop_ms - start_ms)

            results.append(TestResult(
                name=data.get("fullName", data.get("name", str(jf.name))),
                status=status,
                duration_ms=float(duration_ms),
                error_message=err_msg[:2000],
                error_type=err_type,
                suite=data.get("suiteName", ""),
                timestamp=(
                    datetime.fromtimestamp(start_ms / 1000, tz=timezone.utc).isoformat()
                    if start_ms else ""
                ),
            ))

        return results


class PlaywrightJSONParser:
    """Parse a Playwright JSON reporter output file (``--reporter=json``)."""

    def parse(self, path: str | Path) -> list[TestResult]:
        """Parse *path* (``*.json``) produced by Playwright's JSON reporter."""
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        results: list[TestResult] = []
        self._walk_suites(data.get("suites", []), results)
        return results

    def _walk_suites(self, suites: list[dict], out: list[TestResult]) -> None:
        for suite in suites:
            self._walk_suites(suite.get("suites", []), out)
            for spec in suite.get("specs", []):
                for test in spec.get("tests", []):
                    status_map = {
                        "passed":  "passed",
                        "failed":  "failed",
                        "timedOut": "error",
                        "skipped": "skipped",
                        "interrupted": "error",
                    }
                    for result in test.get("results", []):
                        raw = result.get("status", "skipped")
                        status = status_map.get(raw, "skipped")
                        out.append(TestResult(
                            name=spec.get("title", ""),
                            status=status,
                            duration_ms=float(result.get("duration", 0)),
                            error_message=result.get("error", {}).get("message", "")[:2000]
                            if isinstance(result.get("error"), dict) else "",
                            error_type=result.get("workerIndex", ""),
                            suite=suite.get("title", ""),
                        ))
                        break  # only first retry result


# ===========================================================================
# Format auto-detector
# ===========================================================================

def detect_format(path: str | Path) -> str:
    """Guess the result format from the file/directory at *path*.

    Returns one of ``"junit"``, ``"allure"``, ``"playwright"``, or
    ``"unknown"``.
    """
    p = Path(path)
    if p.is_dir():
        if any(p.glob("*-result.json")):
            return "allure"
        return "unknown"
    suffix = p.suffix.lower()
    if suffix == ".xml":
        return "junit"
    if suffix == ".json":
        # Peek at content
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if "suites" in data and "config" in data:
                return "playwright"
        except Exception:
            pass
        return "allure"
    return "unknown"


def parse_results(path: str | Path, fmt: str = "auto") -> list[TestResult]:
    """Convenience wrapper — parse *path* using the given *fmt*.

    Parameters
    ----------
    path:
        File or directory containing test results.
    fmt:
        ``"junit"`` | ``"allure"`` | ``"playwright"`` | ``"auto"`` (default).
    """
    if fmt == "auto":
        fmt = detect_format(path)
    parsers: dict[str, Any] = {
        "junit": JUnitXMLParser(),
        "allure": AllureJSONParser(),
        "playwright": PlaywrightJSONParser(),
    }
    parser = parsers.get(fmt)
    if parser is None:
        raise ValueError(f"Unknown format '{fmt}'. Choose from: {list(parsers)}")
    return parser.parse(path)


# ===========================================================================
# Execution history (SQLite)
# ===========================================================================

class _HistoryDB:
    """Lightweight SQLite store for cross-run flaky-detection history."""

    _DDL = """
    CREATE TABLE IF NOT EXISTS run_results (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        run_id      TEXT    NOT NULL,
        test_name   TEXT    NOT NULL,
        status      TEXT    NOT NULL,
        recorded_at TEXT    NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_test_name ON run_results(test_name);
    """

    def __init__(self, db_path: str = ".q2a_history.db") -> None:
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.executescript(self._DDL)
        self._conn.commit()

    def record_run(self, run_id: str, results: list[TestResult]) -> None:
        now = datetime.now(tz=timezone.utc).isoformat()
        self._conn.executemany(
            "INSERT INTO run_results (run_id, test_name, status, recorded_at) "
            "VALUES (?, ?, ?, ?)",
            [(run_id, r.name, r.status, now) for r in results],
        )
        self._conn.commit()

    def recent_statuses(self, test_name: str, n: int = 5) -> list[str]:
        """Return the last *n* statuses for *test_name* (newest first)."""
        cur = self._conn.execute(
            "SELECT status FROM run_results WHERE test_name = ? "
            "ORDER BY id DESC LIMIT ?",
            (test_name, n),
        )
        return [row[0] for row in cur.fetchall()]

    def get_all_runs(self) -> list[dict]:
        cur = self._conn.execute(
            "SELECT run_id, COUNT(*) as total, "
            "SUM(CASE WHEN status='passed' THEN 1 ELSE 0 END) as passed, "
            "SUM(CASE WHEN status='failed' OR status='error' THEN 1 ELSE 0 END) as failed, "
            "MIN(recorded_at) as started_at "
            "FROM run_results GROUP BY run_id ORDER BY MIN(id) DESC LIMIT 50"
        )
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]

    def close(self) -> None:
        self._conn.close()


# ===========================================================================
# Main agent
# ===========================================================================

class ExecutionFeedbackAgent:
    """Orchestrates result parsing, matching, flaky detection, and optional
    Zephyr/Jira integration.

    Parameters
    ----------
    db_path:
        SQLite database path for execution history.  Pass ``":memory:"`` for
        an in-process DB (no persistence).
    zephyr_token:
        Zephyr Scale API token.  If ``None`` Zephyr push is skipped.
    jira_token:
        Jira API token.  If ``None`` auto-bug-filing is skipped.
    jira_base_url:
        JIRA instance URL (e.g. ``"https://company.atlassian.net"``).
    jira_project_key:
        Project key for auto-filed bugs (e.g. ``"QA"``).
    flaky_window:
        Number of recent runs to inspect for flakiness (default 5).
    fail_threshold_for_bug:
        If a test has failed in this many of the last *flaky_window* runs,
        a Jira bug is auto-filed (default 3).
    """

    def __init__(
        self,
        db_path: str = ".q2a_history.db",
        zephyr_token: Optional[str] = None,
        jira_token: Optional[str] = None,
        jira_base_url: Optional[str] = None,
        jira_project_key: Optional[str] = None,
        flaky_window: int = 5,
        fail_threshold_for_bug: int = 3,
    ) -> None:
        self._db = _HistoryDB(db_path)
        self._zephyr_token = zephyr_token
        self._jira_token = jira_token
        self._jira_base_url = (jira_base_url or "").rstrip("/")
        self._jira_project_key = jira_project_key or "QA"
        self._flaky_window = flaky_window
        self._fail_threshold_for_bug = fail_threshold_for_bug

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def run(
        self,
        results_path: str | Path,
        fmt: str = "auto",
        test_cases: Optional[list[dict]] = None,
        run_id: Optional[str] = None,
    ) -> FeedbackReport:
        """Full pipeline: parse → match → persist → detect flaky → report.

        Parameters
        ----------
        results_path:
            Path to the result file or directory.
        fmt:
            Format hint.  ``"auto"`` (default) auto-detects.
        test_cases:
            Optional list of generated test case dicts with ``tc_id`` / title
            keys — used for result-to-TC matching.
        run_id:
            Unique label for this run.  Defaults to a UTC timestamp.
        """
        run_id = run_id or f"run_{datetime.now(tz=timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
        raw_fmt = fmt

        results = parse_results(results_path, fmt=fmt)
        if raw_fmt == "auto":
            raw_fmt = detect_format(results_path)

        if test_cases:
            self.match_to_test_cases(results, test_cases)

        self._db.record_run(run_id, results)

        flaky = self.detect_flaky(results)
        bugs: list[dict] = []
        if self._jira_token:
            bugs = self._auto_file_bugs(results, flaky)

        report = self._build_report(run_id, results, flaky, bugs,
                                    str(results_path), raw_fmt)
        return report

    def match_to_test_cases(
        self, results: list[TestResult], cases: list[dict]
    ) -> None:
        """Populate ``result.tc_id`` by fuzzy-matching result names to case titles.

        Matching priority:
        1. Exact ``tc_id`` present in the test name (e.g. ``"TC-0042"``)
        2. Case-insensitive substring match on ``tc_title``
        3. No match → ``tc_id`` left as ``None``
        """
        import re as _re
        tc_id_pattern = _re.compile(r"\b(TC[-_]\d+)\b", _re.IGNORECASE)

        for result in results:
            # Priority 1: tc_id embedded in name
            m = tc_id_pattern.search(result.name)
            if m:
                result.tc_id = m.group(1).upper().replace("_", "-")
                continue

            # Priority 2: fuzzy title match
            name_lower = result.name.lower()
            best_score = 0
            best_id = None
            for tc in cases:
                words = (tc.get("tc_title", "") or "").lower().split()
                if not words:
                    continue
                overlap = sum(1 for w in words if w in name_lower)
                score = overlap / len(words)
                if score > best_score and score >= 0.5:
                    best_score = score
                    best_id = tc.get("tc_id")
            result.tc_id = best_id

    def detect_flaky(self, current_results: list[TestResult]) -> list[str]:
        """Return test names that are flaky based on recent run history.

        A test is considered flaky if it has *both* passed and failed within
        the last ``flaky_window`` runs.
        """
        flaky: list[str] = []
        seen: set[str] = set()
        for r in current_results:
            if r.name in seen:
                continue
            seen.add(r.name)
            history = self._db.recent_statuses(r.name, n=self._flaky_window)
            if not history:
                continue
            has_pass = any(s == "passed" for s in history)
            has_fail = any(s in ("failed", "error") for s in history)
            if has_pass and has_fail:
                flaky.append(r.name)
        return flaky

    def get_run_history(self) -> list[dict]:
        """Return aggregated history of all stored runs (for trend charts)."""
        return self._db.get_all_runs()

    def calculate_verified_coverage(
        self,
        test_cases: list[dict],
        results: list[TestResult],
    ) -> dict:
        """Return coverage metrics distinguishing *design* from *execution-verified*.

        Returns
        -------
        dict with keys:
            ``total_tcs``, ``design_covered``, ``execution_verified``,
            ``failing``, ``skipped``, ``unrun``, ``verified_rate``
        """
        id_to_status: dict[str, str] = {}
        for r in results:
            if r.tc_id:
                # Keep the most severe status
                existing = id_to_status.get(r.tc_id, "")
                if r.status in ("failed", "error"):
                    id_to_status[r.tc_id] = r.status
                elif not existing:
                    id_to_status[r.tc_id] = r.status

        total = len(test_cases)
        verified = sum(1 for tc in test_cases
                       if id_to_status.get(tc.get("tc_id", "")) == "passed")
        failing  = sum(1 for tc in test_cases
                       if id_to_status.get(tc.get("tc_id", "")) in ("failed", "error"))
        skipped  = sum(1 for tc in test_cases
                       if id_to_status.get(tc.get("tc_id", "")) == "skipped")
        unrun    = total - len(id_to_status)

        return {
            "total_tcs": total,
            "design_covered": total,
            "execution_verified": verified,
            "failing": failing,
            "skipped": skipped,
            "unrun": unrun,
            "verified_rate": round(verified / total * 100, 1) if total else 0.0,
        }

    # ------------------------------------------------------------------
    # Optional: Zephyr push
    # ------------------------------------------------------------------

    def push_to_zephyr(
        self,
        results: list[TestResult],
        project_key: str,
        test_cycle_name: Optional[str] = None,
        zephyr_base_url: str = "https://api.zephyrscale.smartbear.com/v2",
    ) -> dict:
        """POST execution results to Zephyr Scale.

        Requires :pypi:`requests`.  Returns the API response body as a dict.
        Only results with a matched ``tc_id`` are pushed.
        """
        if not self._zephyr_token:
            raise RuntimeError("zephyr_token is required to push results.")

        try:
            import requests
        except ImportError as exc:
            raise RuntimeError("Install 'requests' to use Zephyr push.") from exc

        headers = {
            "Authorization": f"Bearer {self._zephyr_token}",
            "Content-Type": "application/json",
        }

        cycle_name = test_cycle_name or (
            f"Q2A Run {datetime.now(tz=timezone.utc).strftime('%Y-%m-%d %H:%M')}"
        )

        status_map = {
            "passed": "Pass",
            "failed": "Fail",
            "error":  "Fail",
            "skipped": "Not Executed",
        }

        executions = [
            {
                "testCaseKey": r.tc_id,
                "statusName": status_map.get(r.status, "Not Executed"),
                "comment": r.error_message[:500] if r.error_message else "",
                "actualEndDate": datetime.now(tz=timezone.utc).isoformat(),
                "executionTime": int(r.duration_ms),
            }
            for r in results if r.tc_id
        ]

        payload = {
            "projectKey": project_key,
            "name": cycle_name,
            "executions": executions,
        }

        resp = requests.post(
            f"{zephyr_base_url}/testexecutions",
            headers=headers,
            json=payload,
            timeout=30,
        )
        resp.raise_for_status()
        return resp.json()

    # ------------------------------------------------------------------
    # Optional: Jira auto-bug-filing
    # ------------------------------------------------------------------

    def _auto_file_bugs(
        self, results: list[TestResult], flaky: list[str]
    ) -> list[dict]:
        """File Jira bugs for tests that consistently fail (not just flaky)."""
        if not self._jira_token or not self._jira_base_url:
            return []

        try:
            import requests
        except ImportError:
            return []

        filed: list[dict] = []
        headers = {
            "Authorization": f"Bearer {self._jira_token}",
            "Content-Type": "application/json",
        }
        flaky_set = set(flaky)

        for r in results:
            if r.name in flaky_set:
                continue  # flaky — not a consistent failure
            if not r.failed:
                continue

            # Check history for consistent failure
            history = self._db.recent_statuses(r.name, n=self._flaky_window)
            fail_count = sum(1 for s in history if s in ("failed", "error"))
            if fail_count < self._fail_threshold_for_bug:
                continue

            summary = f"[AUTO] Consistent test failure: {r.name[:80]}"
            body = {
                "fields": {
                    "project": {"key": self._jira_project_key},
                    "issuetype": {"name": "Bug"},
                    "summary": summary,
                    "description": {
                        "version": 1,
                        "type": "doc",
                        "content": [
                            {
                                "type": "paragraph",
                                "content": [
                                    {"type": "text", "text": (
                                        f"The test '{r.name}' has failed in "
                                        f"{fail_count} of the last {self._flaky_window} runs.\n\n"
                                        f"Last error:\n{r.error_message[:500]}"
                                    )}
                                ],
                            }
                        ],
                    },
                    "labels": ["auto-generated", "test-failure"],
                }
            }

            try:
                resp = requests.post(
                    f"{self._jira_base_url}/rest/api/3/issue",
                    headers=headers,
                    json=body,
                    timeout=15,
                )
                if resp.status_code in (200, 201):
                    issue_data = resp.json()
                    filed.append({
                        "key": issue_data.get("key", ""),
                        "test_name": r.name,
                        "summary": summary,
                    })
            except Exception:
                pass  # Don't let bug-filing failures break the main flow

        return filed

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _build_report(
        self,
        run_id: str,
        results: list[TestResult],
        flaky: list[str],
        bugs: list[dict],
        source_file: str,
        source_format: str,
    ) -> FeedbackReport:
        total   = len(results)
        passed  = sum(1 for r in results if r.status == "passed")
        failed  = sum(1 for r in results if r.status == "failed")
        errors  = sum(1 for r in results if r.status == "error")
        skipped = sum(1 for r in results if r.status == "skipped")

        return FeedbackReport(
            run_id=run_id,
            total=total,
            passed=passed,
            failed=failed,
            skipped=skipped,
            errors=errors,
            flaky_tests=flaky,
            new_bugs=bugs,
            results=results,
            source_file=source_file,
            source_format=source_format,
        )

    def __del__(self) -> None:
        try:
            self._db.close()
        except Exception:
            pass


# ===========================================================================
# CLI
# ===========================================================================

if __name__ == "__main__":
    import argparse
    import sys

    parser = argparse.ArgumentParser(
        description="Parse test results and generate an execution feedback report."
    )
    parser.add_argument("results_path", help="Path to results file or allure directory")
    parser.add_argument("--format", "-f", default="auto",
                        choices=["auto", "junit", "allure", "playwright"],
                        help="Result format (default: auto-detect)")
    parser.add_argument("--test-cases", "-tc", default=None,
                        help="Path to generated test cases JSON (for TC matching)")
    parser.add_argument("--output", "-o", default=None,
                        help="Write feedback report to this JSON file")
    parser.add_argument("--db", default=".q2a_history.db",
                        help="SQLite history database path")
    args = parser.parse_args()

    cases: list[dict] = []
    if args.test_cases:
        with open(args.test_cases, encoding="utf-8") as fh:
            data = json.load(fh)
            cases = data if isinstance(data, list) else data.get("test_cases", [])

    agent = ExecutionFeedbackAgent(db_path=args.db)
    report = agent.run(args.results_path, fmt=args.format, test_cases=cases or None)

    print(report.summary())
    print()

    failed_tests = [r for r in report.results if r.failed]
    if failed_tests:
        print(f"Failed tests ({len(failed_tests)}):")
        for r in failed_tests[:20]:
            tc_tag = f" [{r.tc_id}]" if r.tc_id else ""
            print(f"  ✗ {r.name}{tc_tag}: {r.error_message[:100]}")

    if report.flaky_tests:
        print(f"\nFlaky tests detected: {', '.join(report.flaky_tests[:10])}")

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report.to_dict(), indent=2), encoding="utf-8")
        print(f"\nReport written to: {out_path}")

    sys.exit(0 if report.failed == 0 else 1)
