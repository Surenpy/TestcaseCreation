"""
JIRA Webhook Endpoint — Phase 4 Closed-Loop Automation
FastAPI sidecar that listens for JIRA issue webhooks and triggers
automatic test case generation when new stories are created.

Usage:
    uvicorn webhook_server:app --host 0.0.0.0 --port 8000 --reload

JIRA Webhook Setup:
    1. Go to JIRA → Settings → System → WebHooks
    2. Name: Q2A Auto-Generate
    3. URL: https://<your-host>:8000/webhook/jira
    4. Events: Issue → created, updated
    5. JQL Filter (optional): issuetype = Story AND project = <YOUR_PROJECT>
"""

import os
import json
import hmac
import hashlib
import logging
from datetime import datetime
from typing import Optional

from dotenv import load_dotenv

load_dotenv()

try:
    from fastapi import FastAPI, Request, HTTPException, BackgroundTasks, Header
    from fastapi.responses import JSONResponse
    from pydantic import BaseModel
    FASTAPI_AVAILABLE = True
except ImportError:
    FASTAPI_AVAILABLE = False

if not FASTAPI_AVAILABLE:
    raise ImportError(
        "FastAPI is required for the webhook server. "
        "Install with: pip install fastapi uvicorn"
    )

from zephyr_testcase_generator import ZephyrTestCaseGenerator

# ── Configuration ─────────────────────────────────────────────────────────────
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "")  # optional HMAC verification
ALLOWED_PROJECTS = [
    p.strip()
    for p in os.getenv("WEBHOOK_ALLOWED_PROJECTS", "").split(",")
    if p.strip()
]
ALLOWED_ISSUE_TYPES = [
    t.strip().lower()
    for t in os.getenv("WEBHOOK_ALLOWED_ISSUE_TYPES", "Story,Task,Bug").split(",")
    if t.strip()
]
AUTO_GENERATE_ON_CREATE = os.getenv("WEBHOOK_AUTO_GENERATE", "true").lower() == "true"

# ── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
)
logger = logging.getLogger("q2a.webhook")

# ── FastAPI App ───────────────────────────────────────────────────────────────
app = FastAPI(
    title="Q2A Webhook Server",
    description="Receives JIRA webhooks and auto-generates Zephyr test cases.",
    version="1.0.0",
)


# ── Models ────────────────────────────────────────────────────────────────────
class WebhookEvent(BaseModel):
    """Parsed JIRA webhook event (minimal)."""
    event_type: str
    issue_key: str
    issue_type: str
    project_key: str
    summary: str
    timestamp: str
    parent_key: Optional[str] = None


class GenerationResult(BaseModel):
    """Background generation result stored for status checks."""
    issue_key: str
    status: str  # "pending" | "running" | "success" | "error"
    test_cases_count: int = 0
    error: Optional[str] = None
    started_at: str = ""
    finished_at: Optional[str] = None


# ── In-memory job tracker (replace with Redis/DB in production) ───────────────
_jobs: dict[str, GenerationResult] = {}


# ── Helpers ───────────────────────────────────────────────────────────────────
def _verify_signature(body: bytes, signature: str) -> bool:
    """Verify HMAC-SHA256 signature from JIRA webhook (if secret configured)."""
    if not WEBHOOK_SECRET:
        return True  # no secret = skip verification
    expected = hmac.new(
        WEBHOOK_SECRET.encode(), body, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature)


def _parse_jira_webhook(payload: dict) -> Optional[WebhookEvent]:
    """Extract relevant fields from a JIRA webhook payload."""
    try:
        event_type = payload.get("webhookEvent", payload.get("issue_event_type_name", ""))
        issue = payload.get("issue", {})
        fields = issue.get("fields", {})
        issue_key = issue.get("key", "")
        issue_type = (fields.get("issuetype") or {}).get("name", "")
        project_key = (fields.get("project") or {}).get("key", "")
        summary = fields.get("summary", "")
        parent_key = None
        if fields.get("parent"):
            parent_key = fields["parent"].get("key")
        elif fields.get("customfield_10014"):
            parent_key = fields["customfield_10014"]

        return WebhookEvent(
            event_type=event_type,
            issue_key=issue_key,
            issue_type=issue_type,
            project_key=project_key,
            summary=summary,
            timestamp=datetime.utcnow().isoformat() + "Z",
            parent_key=parent_key,
        )
    except Exception as exc:
        logger.error("Failed to parse JIRA webhook: %s", exc)
        return None


def _run_generation(event: WebhookEvent):
    """Background task: generate test cases for the parent epic."""
    job = _jobs.get(event.issue_key)
    if not job:
        return
    job.status = "running"
    job.started_at = datetime.utcnow().isoformat() + "Z"
    logger.info("⚙️ Starting TC generation for %s (parent: %s)", event.issue_key, event.parent_key)

    try:
        generator = ZephyrTestCaseGenerator()

        # If we know the parent epic, generate for the full epic; otherwise
        # treat this issue key as the epic itself.
        target_key = event.parent_key or event.issue_key
        result = generator.process_epic_to_test_cases(target_key)

        tc_count = len(result.get("test_cases", []))
        job.status = "success"
        job.test_cases_count = tc_count
        job.finished_at = datetime.utcnow().isoformat() + "Z"
        logger.info("✅ Generated %d test cases for %s", tc_count, target_key)

    except Exception as exc:
        job.status = "error"
        job.error = str(exc)
        job.finished_at = datetime.utcnow().isoformat() + "Z"
        logger.error("❌ Generation failed for %s: %s", event.issue_key, exc)


# ── Routes ────────────────────────────────────────────────────────────────────
@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "ok", "service": "q2a-webhook", "timestamp": datetime.utcnow().isoformat()}


@app.post("/webhook/jira")
async def receive_jira_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_hub_signature: Optional[str] = Header(None, alias="X-Hub-Signature"),
):
    """Receive and process JIRA webhook events.

    Supported events:
    - ``jira:issue_created`` — auto-trigger TC generation for the parent epic
    - ``jira:issue_updated`` — log only (future: re-generate affected TCs)
    """
    body = await request.body()

    # ── Signature verification ────────────────────────────────────────────
    if WEBHOOK_SECRET and not _verify_signature(body, x_hub_signature or ""):
        logger.warning("Webhook signature verification failed.")
        raise HTTPException(status_code=403, detail="Invalid signature")

    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Invalid JSON payload")

    event = _parse_jira_webhook(payload)
    if event is None:
        raise HTTPException(status_code=400, detail="Could not parse webhook payload")

    logger.info(
        "📩 Webhook: %s  issue=%s  type=%s  project=%s",
        event.event_type, event.issue_key, event.issue_type, event.project_key,
    )

    # ── Project filter ────────────────────────────────────────────────────
    if ALLOWED_PROJECTS and event.project_key not in ALLOWED_PROJECTS:
        return {"status": "ignored", "reason": f"Project {event.project_key} not in allowed list"}

    # ── Issue type filter ─────────────────────────────────────────────────
    if event.issue_type.lower() not in ALLOWED_ISSUE_TYPES:
        return {"status": "ignored", "reason": f"Issue type {event.issue_type} not in allowed list"}

    # ── Process create events ─────────────────────────────────────────────
    if "created" in event.event_type.lower() and AUTO_GENERATE_ON_CREATE:
        _jobs[event.issue_key] = GenerationResult(
            issue_key=event.issue_key,
            status="pending",
            started_at=datetime.utcnow().isoformat() + "Z",
        )
        background_tasks.add_task(_run_generation, event)
        return {
            "status": "accepted",
            "issue_key": event.issue_key,
            "message": "TC generation queued in background.",
        }

    # ── Log updates ───────────────────────────────────────────────────────
    return {"status": "acknowledged", "event_type": event.event_type, "issue_key": event.issue_key}


@app.get("/webhook/jobs")
async def list_jobs():
    """List all background generation jobs and their status."""
    return {k: v.model_dump() for k, v in _jobs.items()}


@app.get("/webhook/jobs/{issue_key}")
async def get_job_status(issue_key: str):
    """Get status of a specific generation job."""
    job = _jobs.get(issue_key)
    if not job:
        raise HTTPException(status_code=404, detail=f"No job found for {issue_key}")
    return job.model_dump()
