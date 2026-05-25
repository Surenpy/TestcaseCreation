"""
Interactive Web Application for Zephyr Test Case Generation
Streamlit-based UI for epic test case generation with image support
"""

import streamlit as st
import os
import re
import json
import pandas as pd
from datetime import datetime
from pathlib import Path
import base64
from io import BytesIO
from PIL import Image
import time

# Import the generator
from zephyr_testcase_generator import ZephyrTestCaseGenerator

# V2.0 Imports — graceful fallback if modules not yet installed
try:
    from web_element_crawler import WebElementCrawler, PLAYWRIGHT_AVAILABLE
    WEB_CRAWLER_AVAILABLE = True
except ImportError:
    WEB_CRAWLER_AVAILABLE = False
    PLAYWRIGHT_AVAILABLE = False

try:
    from api_discovery_agent import APIDiscoveryAgent
    API_DISCOVERY_AVAILABLE = True
except ImportError:
    API_DISCOVERY_AVAILABLE = False

try:
    from test_step_enhancer import TestStepEnhancer
    ENHANCER_AVAILABLE = True
except ImportError:
    ENHANCER_AVAILABLE = False

try:
    from script_generator import ScriptGenerator, GeneratorConfig
    SCRIPT_GEN_AVAILABLE = True
except ImportError:
    SCRIPT_GEN_AVAILABLE = False

try:
    from element_db import ElementDatabase
    ELEMENT_DB_AVAILABLE = True
except ImportError:
    ELEMENT_DB_AVAILABLE = False

try:
    from visual_element_picker import (
        capture_page_snapshot,
        find_element_at,
        highlight_element_in_screenshot,
        element_dict_to_ui_element,
        parse_cookie_string,
        BrowserWorker,
    )
    VISUAL_PICKER_AVAILABLE = True
except ImportError:
    VISUAL_PICKER_AVAILABLE = False

try:
    from execution_feedback_agent import (
        ExecutionFeedbackAgent,
        parse_results,
        detect_format,
        JUnitXMLParser,
        AllureJSONParser,
        PlaywrightJSONParser,
    )
    FEEDBACK_AVAILABLE = True
except ImportError:
    FEEDBACK_AVAILABLE = False

try:
    from settings_manager import (
        load_settings,
        save_settings,
        clear_settings,
        get_setting,
        apply_to_env,
        get_all_effective,
        mask,
        connection_status_indicator,
    )
    SETTINGS_AVAILABLE = True
except ImportError:
    SETTINGS_AVAILABLE = False
    def get_setting(key, default=None): return os.getenv(key.upper(), default)   # type: ignore[misc]
    def apply_to_env(*a, **kw): pass  # type: ignore[misc]

try:
    from confluence_agent import ConfluenceAgent, ConfluenceRequirement, agent_from_settings
    CONFLUENCE_AVAILABLE = True
except ImportError:
    CONFLUENCE_AVAILABLE = False

try:
    import streamlit_authenticator as stauth
    import yaml
    AUTH_AVAILABLE = True
except ImportError:
    AUTH_AVAILABLE = False

try:
    from audit_logger import audit as _audit
    AUDIT_AVAILABLE = True
except ImportError:
    AUDIT_AVAILABLE = False
    class _AuditStub:
        def log(self, *a, **kw): pass
        def get_events(self, **kw): return []
        def count_events(self, **kw): return 0
    _audit = _AuditStub()  # type: ignore[assignment]

try:
    from streamlit_image_coordinates import streamlit_image_coordinates
    IMAGE_COORDS_AVAILABLE = True
except ImportError:
    IMAGE_COORDS_AVAILABLE = False

# Page configuration
st.set_page_config(
    page_title="Q2A with AI",
    page_icon="🧪",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS — Q2A with AI V2.0
st.markdown("""
<style>
  /* ── Global ── */
  .main-header {
    font-size: 2.2rem; font-weight: 800;
    background: linear-gradient(135deg, #1a1a2e 0%, #16213e 60%, #0f3460 100%);
    -webkit-background-clip: text; -webkit-text-fill-color: transparent;
    text-align: center; margin-bottom: 0.25rem;
  }
  .main-subheader {
    text-align: center; color: #6c757d; font-size: 0.95rem; margin-bottom: 1.5rem;
  }
  /* ── Approval status badges ── */
  .badge-approved {
    background:#d4edda; color:#155724; padding:2px 10px;
    border-radius:12px; font-size:12px; font-weight:600;
    border:1px solid #b8dfc5; display:inline-block;
  }
  .badge-rejected {
    background:#f8d7da; color:#721c24; padding:2px 10px;
    border-radius:12px; font-size:12px; font-weight:600;
    border:1px solid #f1aeb5; display:inline-block;
  }
  .badge-pending {
    background:#fff3cd; color:#856404; padding:2px 10px;
    border-radius:12px; font-size:12px; font-weight:600;
    border:1px solid #ffe69c; display:inline-block;
  }
  /* ── Priority badges ── */
  .pri-critical { background:#dc3545; color:#fff; padding:2px 8px; border-radius:4px; font-size:11px; font-weight:600; }
  .pri-high     { background:#fd7e14; color:#fff; padding:2px 8px; border-radius:4px; font-size:11px; font-weight:600; }
  .pri-medium   { background:#ffc107; color:#212529; padding:2px 8px; border-radius:4px; font-size:11px; font-weight:600; }
  .pri-low      { background:#198754; color:#fff; padding:2px 8px; border-radius:4px; font-size:11px; font-weight:600; }
  /* ── Step mapping chips ── */
  .el-chip {
    background:#e8f4fd; color:#0d6efd; border:1px solid #b6d4fe;
    padding:2px 8px; border-radius:10px; font-size:11px;
    font-family:monospace; display:inline-block; margin:1px 2px;
  }
  .api-chip {
    background:#f0f9f0; color:#198754; border:1px solid #b2dfcc;
    padding:2px 8px; border-radius:10px; font-size:11px;
    font-family:monospace; display:inline-block; margin:1px 2px;
  }
  /* ── Section headers ── */
  .section-header {
    background:linear-gradient(90deg,#1a1a2e,#16213e);
    color:#fff; padding:8px 16px; border-radius:6px;
    font-size:14px; font-weight:600; margin:12px 0 8px;
  }
  /* ── Form card ── */
  .form-card {
    background:#f8f9fa; border:1px solid #e9ecef;
    border-radius:8px; padding:16px; margin-bottom:12px;
  }
  /* ── Metric strip ── */
  .metric-strip {
    display:flex; gap:8px; flex-wrap:wrap; margin-bottom:12px;
  }
  .metric-chip {
    background:#fff; border:1px solid #dee2e6; border-radius:8px;
    padding:8px 14px; text-align:center; min-width:80px;
    box-shadow:0 1px 3px rgba(0,0,0,.06);
  }
  .metric-chip .num { font-size:22px; font-weight:700; color:#1a1a2e; }
  .metric-chip .lbl { font-size:10px; color:#6c757d; text-transform:uppercase; letter-spacing:.4px; }
  /* ── Info/success boxes ── */
  .success-box { background:#d4edda; color:#155724; padding:12px 16px; border-radius:6px; border-left:4px solid #28a745; }
  .warning-box { background:#fff3cd; color:#856404; padding:12px 16px; border-radius:6px; border-left:4px solid #ffc107; }
  .error-box   { background:#f8d7da; color:#721c24; padding:12px 16px; border-radius:6px; border-left:4px solid #dc3545; }
  /* ── Element attribute row ── */
  .attr-row { font-family:monospace; font-size:11px; color:#444; }
  /* ── Sidebar tweaks ── */
  [data-testid="stSidebar"] { background:#f8f9fa; }
</style>
""", unsafe_allow_html=True)

# Initialize session state
if 'generated' not in st.session_state:
    st.session_state.generated = False
if 'test_cases' not in st.session_state:
    st.session_state.test_cases = None
if 'reports' not in st.session_state:
    st.session_state.reports = {}
if 'uploaded_images' not in st.session_state:
    st.session_state.uploaded_images = []
# V2.0 session state
if 'crawl_result' not in st.session_state:
    st.session_state.crawl_result = None
if 'api_inventory' not in st.session_state:
    st.session_state.api_inventory = None
if 'api_test_cases' not in st.session_state:
    st.session_state.api_test_cases = None
if 'enhanced_cases' not in st.session_state:
    st.session_state.enhanced_cases = None
if 'generated_scripts' not in st.session_state:
    st.session_state.generated_scripts = {}   # {rel_path: abs_path}
# Visual element picker state
if 'picker_screenshot' not in st.session_state:
    st.session_state.picker_screenshot = None
if 'picker_snapshot' not in st.session_state:
    st.session_state.picker_snapshot = None
if 'picker_last_click' not in st.session_state:
    st.session_state.picker_last_click = None
if 'picker_dims' not in st.session_state:
    st.session_state.picker_dims = (1280, 800)
if 'picker_element' not in st.session_state:
    st.session_state.picker_element = None
if 'picker_url' not in st.session_state:
    st.session_state.picker_url = ""
if 'browser_worker' not in st.session_state:
    st.session_state.browser_worker = None      # BrowserWorker instance
if 'crawl_url_last' not in st.session_state:
    st.session_state.crawl_url_last = ""
if 'v2_crawl_outputs' not in st.session_state:
    st.session_state.v2_crawl_outputs = {}
if 'v2_api_outputs' not in st.session_state:
    st.session_state.v2_api_outputs = {}
# Review & Approve session state
if 'tc_status' not in st.session_state:
    st.session_state.tc_status = {}   # {tc_id: 'approved' | 'rejected' | 'pending'}
if 'tc_edits' not in st.session_state:
    st.session_state.tc_edits  = {}   # {tc_id: {field: edited_value}}
# Execution Feedback session state
if 'feedback_report' not in st.session_state:
    st.session_state.feedback_report = None
if 'feedback_agent' not in st.session_state:
    st.session_state.feedback_agent = None
# Confluence session state
if 'confluence_requirements' not in st.session_state:
    st.session_state.confluence_requirements = []   # list of ConfluenceRequirement dicts
if 'confluence_pages' not in st.session_state:
    st.session_state.confluence_pages = []
if 'confluence_spaces' not in st.session_state:
    st.session_state.confluence_spaces = []
# Cost / token tracking
if 'token_usage' not in st.session_state:
    st.session_state.token_usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "api_calls": 0}
# Settings
if SETTINGS_AVAILABLE:
    apply_to_env()   # merge .q2a_settings.json → os.environ on every reload

def get_effective_tc(tc: dict, edits: dict) -> dict:
    """Return tc dict merged with any saved edits."""
    merged = dict(tc)
    merged.update(edits)
    return merged


def _validate_url(url: str) -> bool:
    """Validate URL is safe to crawl (blocks private/internal IPs for SSRF prevention)."""
    from urllib.parse import urlparse as _up
    try:
        parsed = _up(url.strip())
        if parsed.scheme not in ("http", "https"):
            return False
        host = (parsed.hostname or "").lower()
        blocked = ["localhost", "127.0.0.1", "::1", "0.0.0.0", "169.254.169.254"]
        if host in blocked:
            return False
        # Block common private ranges
        for prefix in ("192.168.", "10.", "172.16.", "172.17.", "172.18.", "172.19.",
                        "172.20.", "172.21.", "172.22.", "172.23.", "172.24.", "172.25.",
                        "172.26.", "172.27.", "172.28.", "172.29.", "172.30.", "172.31."):
            if host.startswith(prefix):
                return False
        return True
    except Exception:
        return False


def save_uploaded_images(uploaded_files, output_dir="./images"):
    """Save uploaded images to the images folder (path-traversal safe)"""
    output_path = Path(output_dir).resolve()
    os.makedirs(output_path, exist_ok=True)
    saved_paths = []
    
    for uploaded_file in uploaded_files:
        # Sanitize filename — strip directory components to prevent path traversal
        safe_name = Path(uploaded_file.name).name
        # Remove any remaining path separator characters
        safe_name = safe_name.replace("/", "_").replace("\\", "_")
        file_path = (output_path / safe_name).resolve()
        
        # Verify resolved path is still within the output directory
        if not str(file_path).startswith(str(output_path)):
            continue  # skip malicious filename
        
        with open(file_path, "wb") as f:
            f.write(uploaded_file.getbuffer())
        
        saved_paths.append(str(file_path))
    
    return saved_paths

def load_test_cases(json_file):
    """Load test cases from JSON file"""
    with open(json_file, 'r', encoding='utf-8') as f:
        return json.load(f)

def load_coverage_report(json_file):
    """Load coverage analysis from JSON file"""
    with open(json_file, 'r', encoding='utf-8') as f:
        return json.load(f)

# ─────────────────────────────────────────────────────────────────────────────
# Helper utilities
# ─────────────────────────────────────────────────────────────────────────────

def _priority_badge(p: str) -> str:
    cls = {"Critical": "pri-critical", "High": "pri-high",
           "Medium": "pri-medium", "Low": "pri-low"}.get(p, "pri-medium")
    return f'<span class="{cls}">{p}</span>'


def _status_badge(s: str) -> str:
    if s == "approved": return '<span class="badge-approved">✅ Approved</span>'
    if s == "rejected": return '<span class="badge-rejected">❌ Rejected</span>'
    return '<span class="badge-pending">🟡 Pending</span>'


def _effective(tc: dict) -> dict:
    """Return tc dict merged with any saved inline edits."""
    edits = st.session_state.tc_edits.get(tc.get("tc_id", ""), {})
    return {**tc, **edits}


def _steps_as_list(raw) -> list:
    """Normalise test_steps to list-of-dicts: [{step, expected_result}].
    Handles legacy list-of-strings, plain strings, and the new dict format.
    """
    if not raw:
        return []
    if isinstance(raw, str):
        return [{"step": s.strip(), "expected_result": ""} for s in raw.split("\n") if s.strip()]
    if isinstance(raw, list):
        normalised = []
        for item in raw:
            if isinstance(item, dict):
                normalised.append({
                    "step": item.get("step", ""),
                    "expected_result": item.get("expected_result", ""),
                })
            elif isinstance(item, str):
                normalised.append({"step": item, "expected_result": ""})
        return normalised
    return []


def _step_text(step_item) -> str:
    """Extract the action text from a step (dict or str)."""
    if isinstance(step_item, dict):
        return step_item.get("step", "")
    return str(step_item)


# ─────────────────────────────────────────────────────────────────────────────
def display_html_report(html_file):
    """Display HTML coverage report in iframe"""
    if os.path.exists(html_file):
        with open(html_file, 'r', encoding='utf-8') as f:
            html_content = f.read()
        st.components.v1.html(html_content, height=800, scrolling=True)
    else:
        st.error(f"HTML report not found: {html_file}")


# =============================================================================
# TAB 1 — Generate
# =============================================================================
def _render_generate_tab():
    tcs = st.session_state.test_cases or []

    if not tcs:
        # ── Welcome screen ──────────────────────────────────────────────────
        c_left, c_right = st.columns([1.3, 1])
        with c_left:
            st.markdown("""
### 👋 Welcome to Q2A with AI — V2.0

Transform JIRA Epics into fully-enriched, automation-ready test cases with **minimal manual effort**.

| # | Action | Your effort |
|---|--------|------------|
| 1️⃣ | Enter Epic Key in sidebar | Type key |
| 2️⃣ | Upload UI screenshots *(optional)* | Drag & drop |
| 3️⃣ | Click **Generate Test Cases** | One click |
| 4️⃣ | Review & approve on the **✅ Review** tab | Minor edits only |
| 5️⃣ | Crawl UI on the **🔍 Elements** tab | Enter URL + creds |
| 6️⃣ | Import API spec on the **🔌 APIs** tab | Paste URL |
| 7️⃣ | Map steps on the **⚡ Step Mapping** tab | Auto-mapped |
| 8️⃣ | Download Playwright / Gherkin scripts | One click |
""")
        with c_right:
            st.markdown("""
### ✨ What gets auto-generated
- 📋 **Test cases** with steps, expected results & test data
- 🧪 **API test cases** (happy path, auth, validation)
- 🎭 **Playwright Python** scripts (executable)
- 🥒 **Gherkin `.feature`** files (BDD / Cucumber)
- 🏗️ **Page Object Models** per page (Python or TypeScript)
- 📊 **Coverage reports** (HTML + Excel + Traceability Matrix)
""")
            with st.expander("📖 Example output"):
                st.markdown("""
**Epic:** `CS-1` *(Car Sales)*
- 35 test cases, 4 E2E, 18 positive, 13 negative
- 96% requirement coverage
- POM: `LoginPage.py`, `BrowsePage.py`, `CheckoutPage.py`
- 12 API test cases for auth + inventory
""")
        return

    # ── Post-generation summary ───────────────────────────────────────────
    st.markdown("### 📋 Generation Summary")
    approved = sum(1 for tc in tcs if st.session_state.tc_status.get(tc.get("tc_id")) == "approved")
    rejected = sum(1 for tc in tcs if st.session_state.tc_status.get(tc.get("tc_id")) == "rejected")
    pending  = len(tcs) - approved - rejected

    # ── Build type counts dynamically ─────────────────────────────────────
    _type_counts: dict = {}
    for tc in tcs:
        tt = tc.get("test_type", "Unknown")
        _type_counts[tt] = _type_counts.get(tt, 0) + 1

    # Fixed columns: Total, Approved, Rejected, Pending + dynamic type columns
    _n_fixed = 4
    _n_types = len(_type_counts)
    _ncols = _n_fixed + _n_types
    cols = st.columns(_ncols)
    cols[0].metric("📋 Total TCs", len(tcs))
    cols[1].metric("✅ Approved", approved)
    cols[2].metric("❌ Rejected", rejected)
    cols[3].metric("🟡 Pending", pending)
    for idx, (ttype, tcount) in enumerate(_type_counts.items()):
        _label_map = {
            "Ui": "🖥️ UI", "Api": "🔌 API", "Integration": "🔗 Integration",
            "E2E": "🔗 E2E", "Positive": "✅ Positive", "Negative": "❌ Negative",
        }
        cols[_n_fixed + idx].metric(_label_map.get(ttype, ttype), tcount)

    st.info("👉 Switch to **✅ Review & Approve** to edit, approve or reject each test case.")
    st.markdown("---")

    # Distribution charts
    st.markdown("### 📊 Distribution")
    src_dist: dict = {}
    typ_dist: dict = {}
    for tc in tcs:
        src_dist[tc.get("source_jira_key", "Unknown")] = src_dist.get(tc.get("source_jira_key", "Unknown"), 0) + 1
        typ_dist[tc.get("test_type", "Unknown")] = typ_dist.get(tc.get("test_type", "Unknown"), 0) + 1

    dc1, dc2 = st.columns(2)
    with dc1:
        st.markdown("**By Story**")
        st.bar_chart(pd.DataFrame(list(src_dist.items()), columns=["Story", "Count"]).set_index("Story"))
    with dc2:
        st.markdown("**By Type**")
        st.bar_chart(pd.DataFrame(list(typ_dist.items()), columns=["Type", "Count"]).set_index("Type"))

    st.markdown("---")
    st.markdown("### 📋 Test Case Overview")
    rows = []
    for tc in tcs:
        e = _effective(tc)
        tid = tc.get("tc_id", "")
        rows.append({
            "ID": tid,
            "Title": e.get("tc_title", ""),
            "Type": e.get("test_type", ""),
            "Priority": e.get("priority", ""),
            "Story": e.get("source_jira_key", ""),
            "Tags": ", ".join(e.get("tags", []) if isinstance(e.get("tags", []), list) else []),
            "Status": st.session_state.tc_status.get(tid, "pending").capitalize(),
            "Steps": len(_steps_as_list(e.get("test_steps", []))),
        })
    df = pd.DataFrame(rows)
    fc1, fc2, fc3 = st.columns(3)
    t_f = fc1.multiselect("Type",     df["Type"].unique().tolist(),     df["Type"].unique().tolist(),     key="gen_ftype")
    p_f = fc2.multiselect("Priority", df["Priority"].unique().tolist(), df["Priority"].unique().tolist(), key="gen_fpri")
    s_f = fc3.multiselect("Story",    df["Story"].unique().tolist(),    df["Story"].unique().tolist(),    key="gen_fsrc")
    fdf = df[df["Type"].isin(t_f) & df["Priority"].isin(p_f) & df["Story"].isin(s_f)]
    st.dataframe(fdf, use_container_width=True, height=420)

    # ── Cost / Token Usage Dashboard ──────────────────────────────────────
    _usage = st.session_state.get("token_usage", {})
    if _usage and _usage.get("total_tokens", 0) > 0:
        st.markdown("---")
        with st.expander("💰 Token Usage & Estimated Cost", expanded=False):
            _prompt_tk  = _usage.get("prompt_tokens", 0)
            _compl_tk   = _usage.get("completion_tokens", 0)
            _total_tk   = _usage.get("total_tokens", 0)
            _api_calls  = _usage.get("api_calls", 0)

            # Pricing per 1K tokens (GPT-4o-mini defaults; adjust as needed)
            _model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
            _pricing = {
                "gpt-4o-mini":  {"input": 0.00015, "output": 0.0006},
                "gpt-4o":       {"input": 0.0025,  "output": 0.01},
                "gpt-4-turbo":  {"input": 0.01,    "output": 0.03},
                "gpt-3.5-turbo":{"input": 0.0005,  "output": 0.0015},
            }
            _prices = _pricing.get(_model, _pricing["gpt-4o-mini"])
            _cost_input  = (_prompt_tk / 1000) * _prices["input"]
            _cost_output = (_compl_tk / 1000) * _prices["output"]
            _cost_total  = _cost_input + _cost_output

            tc1, tc2, tc3, tc4 = st.columns(4)
            tc1.metric("API Calls", _api_calls)
            tc2.metric("Prompt Tokens", f"{_prompt_tk:,}")
            tc3.metric("Completion Tokens", f"{_compl_tk:,}")
            tc4.metric("Total Tokens", f"{_total_tk:,}")

            ec1, ec2, ec3, ec4 = st.columns(4)
            ec1.metric("Model", _model)
            ec2.metric("Input Cost", f"${_cost_input:.4f}")
            ec3.metric("Output Cost", f"${_cost_output:.4f}")
            ec4.metric("Total Cost", f"${_cost_total:.4f}")

            st.caption(f"Pricing based on {_model}: ${_prices['input']}/1K input, ${_prices['output']}/1K output tokens")


# =============================================================================
# TAB 2 — Review & Approve
# =============================================================================
def _render_review_tab():
    tcs = st.session_state.test_cases or []
    if not tcs:
        st.info("👈 Generate test cases first using the sidebar.")
        return

    # ── Metrics banner ────────────────────────────────────────────────────
    approved = sum(1 for tc in tcs if st.session_state.tc_status.get(tc.get("tc_id")) == "approved")
    rejected = sum(1 for tc in tcs if st.session_state.tc_status.get(tc.get("tc_id")) == "rejected")
    pending  = len(tcs) - approved - rejected
    mc1, mc2, mc3, mc4 = st.columns(4)
    mc1.metric("Total",       len(tcs))
    mc2.metric("✅ Approved", approved)
    mc3.metric("❌ Rejected", rejected)
    mc4.metric("🟡 Pending",  pending)

    # ── Bulk actions + Export ─────────────────────────────────────────────
    ba1, ba2, ba3, ba4 = st.columns([1, 1, 1, 2])
    if ba1.button("✅ Approve All", key="approve_all"):
        for tc in tcs:
            st.session_state.tc_status[tc.get("tc_id", "")] = "approved"
        _audit.log("tc_bulk_approved", user=st.session_state.get("username", ""), tc_count=len(tcs))
        st.rerun()
    if ba2.button("❌ Reject All", key="reject_all"):
        for tc in tcs:
            st.session_state.tc_status[tc.get("tc_id", "")] = "rejected"
        _audit.log("tc_bulk_rejected", user=st.session_state.get("username", ""), tc_count=len(tcs))
        st.rerun()
    if ba3.button("🔄 Reset All", key="reset_all"):
        st.session_state.tc_status = {}
        st.session_state.tc_edits  = {}
        st.rerun()

    if approved > 0:
        import io, csv as _csv
        buf = io.StringIO()
        approved_list = [_effective(tc) for tc in tcs
                         if st.session_state.tc_status.get(tc.get("tc_id")) == "approved"]
        fields = ["tc_id", "tc_title", "tc_description", "test_steps",
                  "expected_result", "test_type", "priority", "tags", "source_jira_key"]
        w = _csv.DictWriter(buf, fieldnames=fields)
        w.writeheader()
        for tc in approved_list:
            steps = _steps_as_list(tc.get("test_steps", []))
            steps_str = " | ".join(
                f"{s.get('step', '')} [Expected: {s.get('expected_result', '')}]" if isinstance(s, dict) else str(s)
                for s in steps
            )
            tags_str  = ", ".join(tc.get("tags", []) if isinstance(tc.get("tags", []), list) else [])
            w.writerow({f: (steps_str if f == "test_steps" else tags_str if f == "tags" else tc.get(f, ""))
                        for f in fields})
        ba4.download_button(
            f"💾 Export {approved} Approved TCs (CSV)",
            buf.getvalue().encode(),
            file_name=f"approved_tc_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
            mime="text/csv", key="export_approved_dl",
        )

    st.markdown("---")

    # ── Filters ───────────────────────────────────────────────────────────
    _f1, _f2, _f3, _f4 = st.columns(4)
    all_types    = sorted(set(tc.get("test_type", "")        for tc in tcs))
    all_pris     = sorted(set(tc.get("priority", "")         for tc in tcs))
    all_stories  = sorted(set(tc.get("source_jira_key", "")  for tc in tcs))
    all_statuses = ["pending", "approved", "rejected"]
    filt_types    = _f1.multiselect("Type",     all_types,    all_types,    key="rv_ftype")
    filt_pris     = _f2.multiselect("Priority", all_pris,     all_pris,     key="rv_fpri")
    filt_stories  = _f3.multiselect("Story",    all_stories,  all_stories,  key="rv_fstory")
    filt_statuses = _f4.multiselect("Status",   all_statuses, all_statuses, key="rv_fstatus")

    visible = [
        tc for tc in tcs
        if tc.get("test_type", "")       in filt_types
        and tc.get("priority", "")        in filt_pris
        and tc.get("source_jira_key", "") in filt_stories
        and st.session_state.tc_status.get(tc.get("tc_id", ""), "pending") in filt_statuses
    ]
    if not visible:
        st.warning("No test cases match the current filters.")
        return

    st.markdown(f"**Showing {len(visible)} of {len(tcs)} test cases**")
    st.markdown("---")

    # ── Per-TC cards ──────────────────────────────────────────────────────
    for tc in visible:
        tc_id  = tc.get("tc_id", "")
        eff    = _effective(tc)
        status = st.session_state.tc_status.get(tc_id, "pending")
        steps  = _steps_as_list(eff.get("test_steps", []))

        # Card header row
        hc1, hc2, hc3 = st.columns([5, 1, 1])
        with hc1:
            st.markdown(
                f"{_status_badge(status)} &nbsp; "
                f"{_priority_badge(eff.get('priority', 'Medium'))} &nbsp; "
                f"**{tc_id}** — {eff.get('tc_title', '(no title)')}",
                unsafe_allow_html=True,
            )
            st.caption(
                f"📌 {eff.get('source_jira_key', '')} &nbsp;|&nbsp; "
                f"{eff.get('test_type', '')} &nbsp;|&nbsp; "
                f"{len(steps)} steps"
            )
        if hc2.button("✅", key=f"appr_{tc_id}", help="Approve"):
            st.session_state.tc_status[tc_id] = "approved"
            st.rerun()
        if hc3.button("❌", key=f"rejt_{tc_id}", help="Reject"):
            st.session_state.tc_status[tc_id] = "rejected"
            st.rerun()

        # Expandable inline editor
        with st.expander(f"✏️ View / Edit — {tc_id}", expanded=False):
            e1, e2 = st.columns([3, 1])
            with e1:
                new_title = st.text_input("Title *", value=eff.get("tc_title", ""), key=f"ed_title_{tc_id}")
                new_desc  = st.text_area("Description", value=eff.get("tc_description", ""),
                                         height=80, key=f"ed_desc_{tc_id}")
            with e2:
                pri_opts = ["Critical", "High", "Medium", "Low"]
                new_priority = st.selectbox(
                    "Priority", pri_opts,
                    index=pri_opts.index(eff.get("priority", "Medium")) if eff.get("priority", "Medium") in pri_opts else 2,
                    key=f"ed_pri_{tc_id}",
                )
                type_opts = ["Positive", "Negative", "E2E", "Performance", "Security", "Usability"]
                new_type = st.selectbox(
                    "Type", type_opts,
                    index=type_opts.index(eff.get("test_type", "Positive")) if eff.get("test_type", "Positive") in type_opts else 0,
                    key=f"ed_type_{tc_id}",
                )
                tags_raw = eff.get("tags", [])
                new_tags = st.text_input(
                    "Tags (comma-separated)",
                    value=", ".join(tags_raw if isinstance(tags_raw, list) else []),
                    key=f"ed_tags_{tc_id}",
                )

            # ── Test Steps inline editor ──────────────────────────────────
            st.markdown("**🪜 Test Steps** — edit each step and its expected result")
            edited_steps = []
            for si, step_obj in enumerate(steps):
                step_text_val = step_obj.get("step", "") if isinstance(step_obj, dict) else str(step_obj)
                step_exp_val  = step_obj.get("expected_result", "") if isinstance(step_obj, dict) else ""
                sc1, sc2, sc3 = st.columns([5, 5, 1])
                sv = sc1.text_input(
                    f"Step {si + 1}", value=step_text_val,
                    key=f"ed_step_{tc_id}_{si}", label_visibility="collapsed",
                    placeholder=f"Step {si + 1} action…",
                )
                ev = sc2.text_input(
                    f"Expected {si + 1}", value=step_exp_val,
                    key=f"ed_exp_step_{tc_id}_{si}", label_visibility="collapsed",
                    placeholder=f"Expected result…",
                )
                edited_steps.append({"step": sv, "expected_result": ev})
                if sc3.button("🗑️", key=f"del_step_{tc_id}_{si}", help="Remove step"):
                    edited_steps[-1] = {"step": "", "expected_result": ""}

            if st.button("➕ Add Step", key=f"add_step_{tc_id}"):
                edited_steps.append({"step": "", "expected_result": ""})
                st.session_state.tc_edits.setdefault(tc_id, {})["test_steps"] = \
                    [s for s in edited_steps if s.get("step", "").strip()] + [{"step": "", "expected_result": ""}]
                st.rerun()

            # ── Expected Result + Test Data ───────────────────────────────
            r1, r2 = st.columns(2)
            new_expected = r1.text_area(
                "Expected Result", value=eff.get("expected_result", ""),
                height=90, key=f"ed_exp_{tc_id}",
            )
            td = eff.get("test_data", {})
            td_str = json.dumps(td, indent=2) if isinstance(td, dict) else str(td)
            new_td_str = r2.text_area(
                "Test Data (JSON)", value=td_str,
                height=90, key=f"ed_td_{tc_id}",
            )

            # ── Save / Approve / Reject row ───────────────────────────────
            s1, s2, s3, _ = st.columns([1, 1.5, 1, 2])
            if s1.button("💾 Save", key=f"save_{tc_id}"):
                try:
                    new_td = json.loads(new_td_str)
                except Exception:
                    new_td = new_td_str
                st.session_state.tc_edits[tc_id] = {
                    "tc_title":        new_title,
                    "tc_description":  new_desc,
                    "priority":        new_priority,
                    "test_type":       new_type,
                    "tags":            [t.strip() for t in new_tags.split(",") if t.strip()],
                    "test_steps":      [s for s in edited_steps if s.get("step", "").strip()],
                    "expected_result": new_expected,
                    "test_data":       new_td,
                }
                st.success("✅ Saved!")
                st.rerun()

            if s2.button("✅ Save & Approve", key=f"sava_{tc_id}"):
                try:
                    new_td = json.loads(new_td_str)
                except Exception:
                    new_td = new_td_str
                st.session_state.tc_edits[tc_id] = {
                    "tc_title":        new_title,
                    "tc_description":  new_desc,
                    "priority":        new_priority,
                    "test_type":       new_type,
                    "tags":            [t.strip() for t in new_tags.split(",") if t.strip()],
                    "test_steps":      [s for s in edited_steps if s.get("step", "").strip()],
                    "expected_result": new_expected,
                    "test_data":       new_td,
                }
                st.session_state.tc_status[tc_id] = "approved"
                st.rerun()

            if s3.button("❌ Reject", key=f"rej2_{tc_id}"):
                st.session_state.tc_status[tc_id] = "rejected"
                st.rerun()

        st.markdown('<div style="border-bottom:1px solid #e9ecef;margin:2px 0 10px"></div>',
                    unsafe_allow_html=True)


# =============================================================================
# TAB 3 — Coverage
# =============================================================================
def _render_coverage_tab():
    st.markdown("## 📊 Coverage Analysis")
    if not st.session_state.reports:
        st.info("👈 Generate test cases first.")
        return
    reports = st.session_state.reports
    cov = reports.get("coverage_reports", {})
    trad   = cov.get("traditional_analysis", {}) if isinstance(cov.get("traditional_analysis"), dict) else {}
    hybrid = cov.get("hybrid_analysis", {})       if isinstance(cov.get("hybrid_analysis"), dict)       else {}
    cov_file = trad.get("json") or hybrid.get("json")

    if cov_file and os.path.exists(cov_file):
        try:
            data = load_coverage_report(cov_file)
            metrics = data.get("coverage_metrics", {})
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Requirements",    metrics.get("total_requirements", 0))
            c2.metric("Test Cases",      metrics.get("total_test_cases", 0))
            c3.metric("Total Coverage",  f"{metrics.get('coverage_percentage', 0):.1f}%")
            c4.metric("Fully Covered",   metrics.get("fully_covered_requirements", 0))
            req_cov = data.get("requirement_coverage", [])
            if req_cov:
                st.markdown("### 📊 Coverage by Requirement")
                df = pd.DataFrame(req_cov)
                chart = df[["requirement_id", "coverage_percentage"]].copy()
                chart.columns = ["Requirement", "Coverage %"]
                st.bar_chart(chart.set_index("Requirement"))
                cols_to_show = [c for c in
                    ["requirement_id", "requirement_title", "test_cases_generated",
                     "coverage_percentage", "missing_coverage"] if c in df.columns]
                st.dataframe(df[cols_to_show], use_container_width=True)
            gaps = data.get("coverage_gaps", [])
            if gaps:
                st.markdown("### ⚠️ Coverage Gaps")
                for g in gaps:
                    st.warning(f"**{g.get('requirement_id')}**: {g.get('gap_description')}")
            recs = data.get("recommendations", [])
            if recs:
                st.markdown("### 💡 Recommendations")
                for r in recs:
                    st.info(r)
        except Exception as exc:
            st.error(f"Error loading coverage: {exc}")
    else:
        st.warning("⚠️ Coverage report not yet available.")
        with st.expander("Debug"):
            st.json(reports)


# =============================================================================
# TAB 4 — HTML Report
# =============================================================================
def _render_html_tab():
    st.markdown("## 📄 HTML Coverage Report")
    if not st.session_state.reports:
        st.info("👈 Generate test cases first.")
        return
    cov = st.session_state.reports.get("coverage_reports", {})
    trad   = cov.get("traditional_analysis", {}) if isinstance(cov.get("traditional_analysis"), dict) else {}
    hybrid = cov.get("hybrid_analysis", {})       if isinstance(cov.get("hybrid_analysis"), dict) else {}
    html_file = trad.get("html") or hybrid.get("html")
    if not html_file or not os.path.exists(html_file):
        output_dir = "./output"
        if os.path.exists(output_dir):
            hfiles = sorted([f for f in os.listdir(output_dir)
                             if f.startswith("coverage_report_") and f.endswith(".html")], reverse=True)
            if hfiles:
                html_file = os.path.join(output_dir, hfiles[0])
    if html_file and os.path.exists(html_file):
        st.success(f"📊 {os.path.basename(html_file)}")
        display_html_report(html_file)
    else:
        st.warning("⚠️ HTML coverage report not available yet.")


# =============================================================================
# TAB 5 — Downloads
# =============================================================================
def _render_downloads_tab():
    st.markdown("## 💾 Downloads")
    tcs     = st.session_state.test_cases or []
    reports = st.session_state.reports or {}

    # Approved export (top of page)
    approved_tcs = [_effective(tc) for tc in tcs
                    if st.session_state.tc_status.get(tc.get("tc_id")) == "approved"]
    if approved_tcs:
        import io, csv as _csv
        buf = io.StringIO()
        fields = ["tc_id", "tc_title", "tc_description", "test_steps",
                  "expected_result", "test_type", "priority", "tags", "source_jira_key"]
        w = _csv.DictWriter(buf, fieldnames=fields)
        w.writeheader()
        for tc in approved_tcs:
            steps = _steps_as_list(tc.get("test_steps", []))
            steps_str = " | ".join(
                f"{s.get('step', '')} [Expected: {s.get('expected_result', '')}]" if isinstance(s, dict) else str(s)
                for s in steps
            )
            tags_str  = ", ".join(tc.get("tags", []) if isinstance(tc.get("tags", []), list) else [])
            w.writerow({f: (steps_str if f == "test_steps" else tags_str if f == "tags" else tc.get(f, ""))
                        for f in fields})
        st.download_button(
            f"✅ Download {len(approved_tcs)} Approved TCs (CSV)",
            buf.getvalue().encode(),
            file_name=f"approved_tc_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
            mime="text/csv", key="dl_approved_main",
        )
        st.markdown("---")

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("### Test Cases")
        for label, key, mime in [
            ("📄 All TCs (CSV)",  "test_cases_csv",  "text/csv"),
            ("📄 All TCs (JSON)", "test_cases_file", "application/json"),
        ]:
            fp = reports.get(key, "")
            if fp and os.path.exists(fp):
                with open(fp, "rb") as f:
                    st.download_button(label, f, os.path.basename(fp), mime, key=f"dl_{key}")

    with col2:
        st.markdown("### Coverage Reports")
        cov  = reports.get("coverage_reports", {})
        trad = cov.get("traditional_analysis", {}) if isinstance(cov.get("traditional_analysis"), dict) else {}
        for label, pk, mime in [
            ("📊 HTML Report",          "html",  "text/html"),
            ("📊 Excel Workbook",       "excel", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
            ("📄 Traceability Matrix",  "csv",   "text/csv"),
        ]:
            fp = trad.get(pk, "")
            if fp and os.path.exists(fp):
                with open(fp, "rb") as f:
                    st.download_button(label, f, os.path.basename(fp), mime, key=f"dl_trad_{pk}")
        hyb = cov.get("hybrid_analysis", {}) if isinstance(cov.get("hybrid_analysis"), dict) else {}
        for label, pk, mime in [
            ("📊 Hybrid (JSON)", "json", "application/json"),
            ("📊 Hybrid (CSV)",  "csv",  "text/csv"),
        ]:
            fp = hyb.get(pk, "")
            if fp and os.path.exists(fp):
                with open(fp, "rb") as f:
                    st.download_button(label, f, os.path.basename(fp), mime, key=f"dl_hyb_{pk}")

    # V2 outputs
    st.markdown("---")
    st.markdown("### V2 Outputs")
    vc1, vc2, vc3 = st.columns(3)
    v2c = st.session_state.v2_crawl_outputs
    v2a = st.session_state.v2_api_outputs

    def _dlbtn(col, label, path, mime, k):
        if path and os.path.exists(path):
            with open(path, "rb") as f:
                col.download_button(label, f, os.path.basename(path), mime, key=k)

    _dlbtn(vc1, "🔍 Element Inventory JSON", v2c.get("element_inventory", ""), "application/json", "dl_v2_inv")
    _dlbtn(vc1, "🔍 Element Catalog HTML",   v2c.get("element_catalog", ""),   "text/html",        "dl_v2_cat")
    _dlbtn(vc2, "🔌 API TCs CSV",            v2a.get("api_test_cases_csv", ""), "text/csv",         "dl_v2_api_csv")
    _dlbtn(vc2, "🐍 pytest Script",          v2a.get("pytest_script", ""),      "text/plain",       "dl_v2_pytest")
    _dlbtn(vc3, "📊 API Coverage HTML",      v2a.get("api_coverage_html", ""),  "text/html",        "dl_v2_api_html")

    enh_dir = os.path.join(os.getenv("OUTPUT_DIR", "./output"), "enhanced")
    if os.path.exists(enh_dir):
        for fname in sorted(os.listdir(enh_dir), reverse=True)[:10]:
            fpath = os.path.join(enh_dir, fname)
            if fname.startswith("test_playwright_") and fname.endswith(".py"):
                _dlbtn(vc1, f"🎭 {fname}", fpath, "text/plain", f"dl_enh_{fname}")
            elif fname.startswith("test_selenium_") and fname.endswith(".py"):
                _dlbtn(vc2, f"🐍 {fname}", fpath, "text/plain", f"dl_enh_{fname}")
            elif fname.endswith(".cy.ts"):
                _dlbtn(vc3, f"🌲 {fname}", fpath, "text/plain", f"dl_enh_{fname}")
            elif fname.endswith(".feature"):
                _dlbtn(vc1, f"🥒 {fname}", fpath, "text/plain", f"dl_enh_{fname}")
            elif fname.endswith(".json"):
                _dlbtn(vc2, f"📄 {fname}", fpath, "application/json", f"dl_enh_{fname}")


# =============================================================================
# TAB 6 — Elements  (inline auth form + rich attribute display)
# =============================================================================
def _render_elements_tab():
    st.markdown("## 🔍 UI Element Discovery")
    st.markdown(
        "Crawl your web application to auto-discover every interactive element. "
        "Results show the **page title**, **section heading**, and all key attributes "
        "(CSS, XPath, id, name, data-testid, aria-label, placeholder). "
        "Page Object Models are generated automatically."
    )

    if not WEB_CRAWLER_AVAILABLE:
        st.warning(
            "⚠️ Dependencies missing — install and then restart:\n\n"
            "```\npip install playwright beautifulsoup4 lxml\nplaywright install chromium\n```"
        )
        return

    # ── Connection & Auth form ────────────────────────────────────────────
    with st.form("crawl_form"):
        st.markdown('<div class="section-header">🔗 Target Application</div>', unsafe_allow_html=True)
        fc1, fc2, fc3 = st.columns([3, 1, 1])
        crawl_url     = fc1.text_input("Target App URL *", placeholder="https://your-app.com")
        crawl_depth   = fc2.slider("Crawl Depth", 1, 5, 2)
        crawl_lang    = fc3.selectbox("POM Language", ["python", "typescript", "java"])
        crawl_exclude = st.text_input(
            "Exclude URL paths (comma-separated)",
            placeholder="/logout, /admin, /swagger",
            help="Paths to skip during crawl",
        )

        st.markdown('<div class="section-header">🔐 Authentication (optional)</div>', unsafe_allow_html=True)
        auth_type = st.radio(
            "How does the app require login?",
            ["None — public / no login",
             "Username & Password (Login Form)",
             "Bearer Token (inject into headers)",
             "Cookie String",
             "API Key Header"],
            horizontal=False,
        )

        aa1, aa2 = st.columns(2)
        if "Username & Password" in auth_type:
            login_url_field = aa1.text_input("Login Page URL", placeholder="https://your-app.com/login",
                                              key="cf_login_url")
            login_user_field = aa1.text_input("Username / Email", key="cf_user")
            login_pass_field = aa2.text_input("Password", type="password", key="cf_pass")
        elif "Bearer Token" in auth_type:
            token_field = aa1.text_input("Bearer Token", type="password", key="cf_token",
                                          help="Will be set as Authorization: Bearer <token>")
        elif "Cookie String" in auth_type:
            cookie_field = aa1.text_area("Cookie String", placeholder="session=abc123; csrf=xyz",
                                          height=60, key="cf_cookie")
        elif "API Key Header" in auth_type:
            apikey_name_field = aa1.text_input("Header Name", placeholder="X-API-Key", key="cf_apikey_name")
            apikey_val_field  = aa2.text_input("Header Value", type="password", key="cf_apikey_val")

        st.markdown('<div class="section-header">🤖 AI Enrichment</div>', unsafe_allow_html=True)
        use_ai_naming = st.checkbox(
            "Use GPT to assign semantic action names to elements",
            value=True,
            help="Requires OPENAI_API_KEY in .env",
        )

        crawl_submitted = st.form_submit_button("🔍 Crawl & Discover Elements", type="primary")

    if crawl_submitted:
        if not crawl_url.strip():
            st.error("❌ Target App URL is required.")
        elif not _validate_url(crawl_url):
            st.error("❌ Invalid URL. Must be a valid http/https URL (private/internal IPs are blocked).")
        else:
            exclude_list = [p.strip() for p in crawl_exclude.split(",") if p.strip()]
            output_dir   = os.path.join(os.getenv("OUTPUT_DIR", "./output"), "pom")
            db_path      = os.path.join(os.getenv("OUTPUT_DIR", "./output"), "elements.db")
            requires_auth = "None" not in auth_type

            # Build auth kwargs depending on type
            login_url_v  = st.session_state.get("cf_login_url", "") if "Username" in auth_type else ""
            login_user_v = st.session_state.get("cf_user", "")      if "Username" in auth_type else ""
            login_pass_v = st.session_state.get("cf_pass", "")      if "Username" in auth_type else ""

            extra_headers: dict = {}
            extra_cookies: list = []

            if "Bearer Token" in auth_type:
                token = st.session_state.get("cf_token", "").strip()
                if token:
                    extra_headers["Authorization"] = f"Bearer {token}"

            elif "Cookie String" in auth_type:
                raw_cookie = st.session_state.get("cf_cookie", "").strip()
                if raw_cookie:
                    from visual_element_picker import parse_cookie_string
                    from urllib.parse import urlparse as _urlparse
                    _domain = _urlparse(crawl_url.strip()).netloc
                    extra_cookies = parse_cookie_string(raw_cookie, domain=_domain)

            elif "API Key Header" in auth_type:
                hname = st.session_state.get("cf_apikey_name", "").strip()
                hval  = st.session_state.get("cf_apikey_val", "").strip()
                if hname and hval:
                    extra_headers[hname] = hval

            ai_key = os.getenv("OPENAI_API_KEY") if use_ai_naming else None
            st.session_state.crawl_url_last = crawl_url.strip()

            with st.spinner(f"🔍 Crawling {crawl_url.strip()} (depth={crawl_depth})…"):
                try:
                    from web_element_crawler import WebElementCrawler
                    crawler = WebElementCrawler(
                        target_url=crawl_url.strip(),
                        max_depth=crawl_depth,
                        language=crawl_lang,
                        output_dir=output_dir,
                        requires_auth=requires_auth,
                        login_url=login_url_v,
                        login_username=login_user_v,
                        login_password=login_pass_v,
                        extra_headers=extra_headers,
                        extra_cookies=extra_cookies,
                        exclude_patterns=exclude_list,
                        openai_api_key=ai_key,
                        use_playwright=PLAYWRIGHT_AVAILABLE,
                        db_path=db_path if ELEMENT_DB_AVAILABLE else None,
                    )
                    cr   = crawler.crawl()
                    outs = crawler.save_outputs(cr)
                    st.session_state.crawl_result     = cr
                    st.session_state.v2_crawl_outputs = outs
                    st.success(
                        f"✅ Crawl complete — **{cr.total_elements}** elements across "
                        f"**{cr.pages_crawled}** pages."
                    )
                    if cr.total_elements == 0:
                        st.warning(
                            "⚠️ No interactive elements were found.  "
                            "Common causes: JavaScript-rendered app (ensure Playwright is active), "
                            "authentication failed, or the crawl depth is too shallow. "
                            "Try the **Visual Element Picker** below to manually capture elements."
                        )
                except Exception as exc:
                    st.error(f"❌ Crawl failed: {exc}")
                    st.exception(exc)

    # ── Results ───────────────────────────────────────────────────────────
    cr = st.session_state.crawl_result
    if not cr:
        st.info("Configure the connection above and click **Crawl & Discover Elements** to start.")
        st.markdown("""
**What you'll discover:**
- 🏷️ Page title and URL for every page crawled
- 🗂️ Section heading above each element (nearest h1/h2/h3)
- 🔲 Every button, input, dropdown, link, textarea, checkbox
- 📋 All locator attributes: `CSS`, `XPath`, `id`, `name`, `data-testid`, `aria-label`, `placeholder`
- 🏗️ Auto-generated POM code per page (Python, TypeScript, or Java)
""")
        return

    st.markdown("---")
    mc1, mc2, mc3, mc4, mc5 = st.columns(5)
    mc1.metric("Pages",   cr.pages_crawled)
    mc2.metric("Elements", cr.total_elements)
    mc3.metric("Buttons", sum(1 for p in cr.pages for e in p.elements if e.element_type == "button"))
    mc4.metric("Inputs",  sum(1 for p in cr.pages for e in p.elements if e.element_type == "input"))
    mc5.metric("Links",   sum(1 for p in cr.pages for e in p.elements if e.element_type == "link"))

    # Per-page tabs (max 10)
    visible_pages = cr.pages[:10]
    if not visible_pages:
        st.info("No pages found.")
        return

    page_tab_labels = [p.page_name for p in visible_pages]
    page_tabs = st.tabs(page_tab_labels)

    for pi, (page, ptab) in enumerate(zip(visible_pages, page_tabs)):
        with ptab:
            # Page-level info
            info_c1, info_c2 = st.columns([2, 1])
            info_c1.markdown(f"**📄 Page Title:** `{page.page_title}`")
            info_c1.markdown(f"**🔗 URL:** `{page.page_url}`")
            if page.forms:
                info_c2.markdown(f"**Forms found:** {len(page.forms)}")
                for fm in page.forms:
                    info_c2.caption(
                        f"  {fm.get('method','GET')} → {fm.get('action','') or '(self)'}"
                    )

            # Element table — full attributes per element
            el_rows = []
            for el in page.elements:
                el_rows.append({
                    "Section Heading":  el.section_heading[:55] if el.section_heading else "—",
                    "Type":             el.element_type,
                    "Semantic Name":    el.semantic_action_name or "—",
                    "CSS Selector":     el.css_selector,
                    "XPath":            el.xpath,
                    "id":               el.id_attr or "—",
                    "name":             el.name_attr or "—",
                    "data-testid":      el.data_testid or "—",
                    "aria-label":       el.aria_label or "—",
                    "placeholder":      el.placeholder or "—",
                    "input type":       el.input_type or "—",
                    "Required":         "✅" if el.is_required else "",
                    "POM Method":       el.pom_method_name or "—",
                    "Parent Form":      el.parent_form_id or "—",
                })
            if el_rows:
                st.markdown(f"**{len(el_rows)} interactive elements**")
                st.dataframe(pd.DataFrame(el_rows), use_container_width=True, height=350)
            else:
                st.caption("No interactive elements found on this page.")

            # POM code viewer & download
            ext = ".py" if crawl_lang == "python" else ".ts" if crawl_lang == "typescript" else ".java"
            pom_key = f"{page.page_name}{ext}"
            if pom_key in cr.pom_files:
                with st.expander(f"📄 {pom_key} — Page Object Model"):
                    lang_map = {"python": "python", "typescript": "typescript", "java": "java"}
                    st.code(cr.pom_files[pom_key], language=lang_map.get(crawl_lang, "python"))
                    st.download_button(
                        f"⬇️ Download {pom_key}",
                        cr.pom_files[pom_key].encode(),
                        file_name=pom_key,
                        mime="text/plain",
                        key=f"pom_dl_{pi}",
                    )

    # Global downloads
    st.markdown("---")
    gd1, gd2 = st.columns(2)
    inv = st.session_state.v2_crawl_outputs.get("element_inventory", "")
    cat = st.session_state.v2_crawl_outputs.get("element_catalog", "")
    if inv and os.path.exists(inv):
        with open(inv, "rb") as f:
            gd1.download_button("📄 Element Inventory (JSON)", f, os.path.basename(inv),
                                 "application/json", key="dl_inv_g")
    if cat and os.path.exists(cat):
        with open(cat, "rb") as f:
            gd2.download_button("📊 Element Catalog (HTML)", f, os.path.basename(cat),
                                 "text/html", key="dl_cat_g")

    # ── SQLite Element Database Browser ──────────────────────────────────────
    st.markdown("---")
    st.markdown("### 🗄️ Element Database")

    _db_path = os.path.join(os.getenv("OUTPUT_DIR", "./output"), "elements.db")
    if not ELEMENT_DB_AVAILABLE or not os.path.exists(_db_path):
        st.info("No element database found yet.  Run a crawl first.")
    else:
        from element_db import ElementDatabase as _EDB
        _db = _EDB(db_path=_db_path)
        _stats = _db.get_stats()
        ds1, ds2, ds3, ds4 = st.columns(4)
        ds1.metric("Total Elements", _stats["total_elements"])
        ds2.metric("Pages Crawled",  _stats["total_pages"])
        ds3.metric("Manually Captured", _stats["manually_captured"])
        ds4.metric(
            "Most Common Type",
            next(iter(_stats["by_type"]), "—") if _stats["by_type"] else "—",
        )

        with st.expander("🔎 Search & Browse Elements Database", expanded=False):
            srch = st.text_input("Search elements (CSS, label, id, name, text…)", key="db_search")
            if srch:
                rows = _db.search_elements(srch)
            else:
                rows = _db.get_all_elements()

            if rows:
                import pandas as _pd
                _df = _pd.DataFrame(rows)[[
                    "page_name", "element_type", "css_selector", "xpath",
                    "text_content", "aria_label", "placeholder",
                    "id_attr", "data_testid", "semantic_action_name",
                    "captured_manually",
                ]]
                _df.columns = [
                    "Page", "Type", "CSS Selector", "XPath",
                    "Text", "Aria Label", "Placeholder",
                    "id", "data-testid", "Semantic Name",
                    "Manual",
                ]
                _df["Manual"] = _df["Manual"].map({1: "✅", 0: ""})
                st.dataframe(_df, use_container_width=True, height=360)
                # Export
                _json_export = _db.export_json()
                st.download_button(
                    "⬇️ Export All Elements (JSON)",
                    _json_export.encode(),
                    "elements_export.json",
                    "application/json",
                    key="db_export",
                )
            else:
                st.caption("No elements match your search.")

        with st.expander("🗑️ Delete a Page from DB", expanded=False):
            _pages = _db.get_all_pages()
            if _pages:
                _del_opts = {p["page_url"]: f"{p['page_name']}  ({p['element_count']} elements)" for p in _pages}
                _del_url  = st.selectbox("Page to delete", list(_del_opts.keys()),
                                          format_func=lambda u: _del_opts[u], key="db_del_sel")
                if st.button("🗑️ Delete page and its elements", key="db_del_btn"):
                    n = _db.delete_page(_del_url)
                    st.success(f"Deleted {n} elements for {_del_url}")
                    st.rerun()

    # ── Visual Element Picker ─────────────────────────────────────────────────
    st.markdown("---")
    st.markdown("### 🖱️ Visual Element Picker")
    st.markdown(
        "Launches a **real visible browser** on your desktop.  Navigate to any page, "
        "log in manually (or use auto-login), then click **📸 Capture Current Page** "
        "to snapshot all interactive elements.  Click on any element in the screenshot "
        "below to identify and save it."
    )

    if not PLAYWRIGHT_AVAILABLE:
        st.warning("⚠️ Playwright not installed.  Run: `pip install playwright && playwright install chromium`")
    elif not ELEMENT_DB_AVAILABLE:
        st.warning("⚠️ `element_db.py` not found.")
    else:
        # ── Live browser status + controls ────────────────────────────────────
        _worker = st.session_state.browser_worker
        _browser_alive = _worker is not None and _worker.is_alive()

        bc1, bc2, bc3, bc4 = st.columns([3, 1.2, 1.2, 1.2])
        _start_nav = bc1.text_input(
            "Start URL",
            value=st.session_state.crawl_url_last or "",
            placeholder="https://your-app.com/",
            key="vp_start_url",
            label_visibility="collapsed",
        )

        if not _browser_alive:
            if bc2.button("🚀 Launch Browser", key="vp_launch", type="primary"):
                if not _start_nav.strip():
                    st.error("Enter a Start URL first.")
                else:
                    with st.spinner("Launching browser window…"):
                        try:
                            _bw = BrowserWorker(start_url=_start_nav.strip())
                            st.session_state.browser_worker     = _bw
                            st.session_state.picker_url         = _start_nav.strip()
                            st.session_state.picker_snapshot    = None
                            st.session_state.picker_element     = None
                            st.session_state.picker_last_click  = None
                            st.success("✅ Browser launched — navigate and log in, then capture the page.")
                            st.rerun()
                        except Exception as _exc:
                            st.error(f"❌ Failed to launch browser: {_exc}")
        else:
            bc2.success("🟢 Browser open")
            try:
                _cur_url = _worker.current_url()
                bc1.caption(f"Browser: `{_cur_url}`")
            except Exception:
                pass

            if bc3.button("📸 Capture Page", key="vp_capture", type="primary"):
                with st.spinner("Extracting elements and taking screenshot…"):
                    try:
                        _snap = _worker.capture_snapshot()
                        st.session_state.picker_snapshot = {
                            "page_url":       _snap.page_url,
                            "page_title":     _snap.page_title,
                            "page_width":     _snap.page_width,
                            "page_height":    _snap.page_height,
                            "screenshot_b64": _snap.screenshot_b64,
                            "elements":       _snap.elements,
                        }
                        st.session_state.picker_screenshot  = _snap.screenshot_b64
                        st.session_state.picker_dims        = (_snap.page_width, _snap.page_height)
                        st.session_state.picker_url         = _snap.page_url
                        st.session_state.picker_element     = None
                        st.session_state.picker_last_click  = None
                        st.success(
                            f"✅ Captured **{len(_snap.elements)}** elements "
                            f"from `{_snap.page_url}`"
                        )
                        st.rerun()
                    except Exception as _exc:
                        st.error(f"❌ Capture failed: {_exc}")

            if bc4.button("🔴 Close Browser", key="vp_close"):
                try:
                    _worker.close()
                except Exception:
                    pass
                st.session_state.browser_worker    = None
                st.session_state.picker_snapshot   = None
                st.session_state.picker_screenshot = None
                st.session_state.picker_element    = None
                st.rerun()

        if _browser_alive:
            # ── Navigation + auto-login ───────────────────────────────────────
            with st.expander("🧭 Navigate / Auto-Login", expanded=False):
                _nav_c1, _nav_c2 = st.columns([4, 1])
                _nav_url = _nav_c1.text_input(
                    "Navigate to URL",
                    placeholder="https://your-app.com/dashboard",
                    key="vp_nav_url",
                )
                if _nav_c2.button("Go →", key="vp_go"):
                    if _nav_url.strip():
                        with st.spinner("Navigating…"):
                            try:
                                _dest = _worker.navigate(_nav_url.strip())
                                st.success(f"Navigated → `{_dest}`")
                            except Exception as _exc:
                                st.error(f"Navigation failed: {_exc}")

                st.markdown("**Auto-login** — fills and submits a login form automatically:")
                _li_c1, _li_c2, _li_c3, _li_c4 = st.columns([2, 2, 2, 1])
                _li_url  = _li_c1.text_input("Login page URL",     key="vp_login_url",
                                               placeholder="https://…/login")
                _li_user = _li_c2.text_input("Username / Email",   key="vp_login_user")
                _li_pass = _li_c3.text_input("Password",           type="password", key="vp_login_pass")
                if _li_c4.button("🔑 Login", key="vp_login_btn"):
                    if _li_url.strip() and _li_user.strip():
                        with st.spinner("Logging in…"):
                            try:
                                _after = _worker.auto_login(
                                    _li_url.strip(), _li_user.strip(), _li_pass
                                )
                                st.success(f"Login attempted → browser is now at `{_after}`")
                            except Exception as _exc:
                                st.error(f"Auto-login failed: {_exc}")
                    else:
                        st.warning("Enter Login URL and username first.")

        # ── Screenshot display + click detection ──────────────────────────────
        if st.session_state.picker_snapshot:
            import io as _io
            import base64 as _b64
            from PIL import Image as _PILImage  # type: ignore[import]

            _snap = st.session_state.picker_snapshot
            st.caption(
                f"**{_snap.get('page_title', '')}** — `{_snap['page_url']}` — "
                f"{len(_snap['elements'])} interactive elements"
            )

            _img_bytes = _b64.b64decode(st.session_state.picker_screenshot)
            _pil_img   = _PILImage.open(_io.BytesIO(_img_bytes))

            if IMAGE_COORDS_AVAILABLE:
                st.markdown("**Click on any element** in the screenshot to identify it:")
                _coords = streamlit_image_coordinates(_pil_img, key="picker_img_click")

                if _coords and _coords != st.session_state.picker_last_click:
                    st.session_state.picker_last_click = _coords
                    _cx = int(_coords["x"])
                    _cy = int(_coords["y"])
                    _el_dict = find_element_at(_snap["elements"], _cx, _cy)
                    if _el_dict:
                        _hl_b64 = highlight_element_in_screenshot(
                            st.session_state.picker_screenshot, _el_dict
                        )
                        st.session_state.picker_screenshot = _hl_b64
                        _snap["screenshot_b64"] = _hl_b64
                        st.session_state.picker_element = _el_dict
                    else:
                        st.session_state.picker_element = None
                        st.info(f"No interactive element found at ({_cx}, {_cy}).")
                    st.rerun()
            else:
                st.image(_pil_img, use_column_width=True)
                _nat_w, _nat_h = _pil_img.size
                _xc, _yc, _btn_col = st.columns([2, 2, 2])
                _cx = _xc.number_input("X (pixels)", 0, _nat_w, _nat_w // 2, key="pick_x")
                _cy = _yc.number_input("Y (pixels)", 0, _nat_h, _nat_h // 2, key="pick_y")
                if _btn_col.button("🔍 Identify Element", key="pick_identify"):
                    _el_dict = find_element_at(_snap["elements"], int(_cx), int(_cy))
                    if _el_dict:
                        _hl_b64 = highlight_element_in_screenshot(
                            st.session_state.picker_screenshot, _el_dict
                        )
                        st.session_state.picker_screenshot = _hl_b64
                        _snap["screenshot_b64"] = _hl_b64
                        st.session_state.picker_element = _el_dict
                    else:
                        st.session_state.picker_element = None
                        st.info(f"No interactive element found at ({int(_cx)}, {int(_cy)}).")
                    st.rerun()

            # ── Identified element details + Save ─────────────────────────────
            if st.session_state.picker_element:
                _eld = st.session_state.picker_element
                st.markdown("#### 🔲 Identified Element")
                ec1, ec2, ec3 = st.columns(3)
                ec1.markdown(
                    f"**Type:** `{_eld.get('element_type','—')}`  \n"
                    f"**Tag:** `{_eld.get('tag_name','—')}`"
                )
                ec1.markdown(f"**Input type:** `{_eld.get('input_type','—') or '—'}`")
                ec2.markdown(f"**CSS:** `{_eld.get('css_selector','—')}`")
                ec2.markdown(f"**XPath:** `{_eld.get('xpath','—')}`")
                ec3.markdown(
                    f"**id:** `{_eld.get('id_attr','—') or '—'}`  \n"
                    f"**name:** `{_eld.get('name_attr','—') or '—'}`"
                )
                ec3.markdown(f"**data-testid:** `{_eld.get('data_testid','—') or '—'}`")
                if _eld.get("aria_label"):
                    st.caption(f"aria-label: {_eld['aria_label']}")
                if _eld.get("text_content"):
                    st.caption(f"Text: {_eld['text_content']}")
                bx, by, bw, bh = (
                    _eld.get("rect_x", 0), _eld.get("rect_y", 0),
                    _eld.get("rect_width", 0), _eld.get("rect_height", 0),
                )
                st.caption(f"Bounding box: x={bx} y={by} w={bw} h={bh}")

                _sem_name = st.text_input(
                    "Semantic action name (optional)",
                    value=_eld.get("semantic_action_name", "") or "",
                    key="pick_sem_name",
                )
                if _sem_name:
                    _eld["semantic_action_name"] = _sem_name
                    _eld["pom_method_name"] = re.sub(r"(?<!^)(?=[A-Z])", "_", _sem_name).lower()

                if st.button("💾 Save Element to Database", type="primary", key="pick_save"):
                    from element_db import ElementDatabase as _EDB2
                    _db2 = _EDB2(db_path=_db_path)
                    _ui_el = element_dict_to_ui_element(_eld)
                    _db2.upsert_element(_ui_el, captured_manually=True)
                    st.success(
                        f"✅ Saved **{_eld.get('element_type','element')}** "
                        f"`{_eld.get('css_selector','')}` "
                        f"from `{_eld.get('page_name','')}` to database."
                    )
                    st.session_state.picker_element = None


# =============================================================================
# TAB 7 — APIs  (inline auth form + discovery)
# =============================================================================
def _render_apis_tab():
    st.markdown("## 🔌 API Discovery & Test Mapping")
    st.markdown(
        "Import an OpenAPI / Swagger spec, Postman collection, or HAR file to auto-discover "
        "endpoints, map them to acceptance criteria, and generate API test cases + pytest scripts."
    )

    if not API_DISCOVERY_AVAILABLE:
        st.warning("⚠️ Install: `pip install pyyaml faker jsonschema` then restart.")
        return

    # ── API Source + Auth form ────────────────────────────────────────────
    with st.form("api_form"):
        st.markdown('<div class="section-header">📂 API Source</div>', unsafe_allow_html=True)
        af1, af2 = st.columns([3, 1])
        spec_url     = af1.text_input("OpenAPI / Swagger Spec URL",
                                       placeholder="https://api.example.com/openapi.json",
                                       help="JSON or YAML. Supports Swagger 2 and OpenAPI 3.x")
        base_url_inp = af2.text_input("API Base URL override",
                                       placeholder="https://api.example.com",
                                       help="Leave blank to use servers[0].url from the spec")
        up_file = st.file_uploader(
            "Or upload a file (OpenAPI JSON/YAML, Postman Collection v2.1, HAR)",
            type=["json", "yaml", "yml", "har"],
        )

        st.markdown('<div class="section-header">🔐 API Authentication</div>', unsafe_allow_html=True)
        ap1, ap2 = st.columns(2)
        api_auth_type = ap1.selectbox(
            "Auth type used by this API",
            ["None", "Bearer Token", "Basic Auth (username + password)",
             "API Key Header", "OAuth2 Client Credentials"],
        )
        if "Bearer" in api_auth_type:
            ap2.text_input("Bearer Token", type="password", key="af_bearer",
                           help="Used when generating test case request headers")
        elif "Basic" in api_auth_type:
            ap1.text_input("Username", key="af_basic_user")
            ap2.text_input("Password", type="password", key="af_basic_pass")
        elif "API Key" in api_auth_type:
            ap1.text_input("Header Name", placeholder="X-API-Key", key="af_apikey_hdr")
            ap2.text_input("Header Value", type="password", key="af_apikey_val")

        st.markdown('<div class="section-header">🤖 AI Mapping</div>', unsafe_allow_html=True)
        map_to_stories = st.checkbox(
            "Map endpoints to JIRA acceptance criteria (GPT)",
            value=True,
            help="Requires OPENAI_API_KEY in .env and generated test cases",
        )

        api_submitted = st.form_submit_button("🔌 Discover APIs", type="primary")

    if api_submitted:
        if not spec_url.strip() and not up_file:
            st.error("❌ Provide either an OpenAPI spec URL or upload a file.")
        elif spec_url.strip() and not _validate_url(spec_url):
            st.error("❌ Invalid spec URL. Must be a valid http/https URL (private/internal IPs are blocked).")
        else:
            api_out_dir = os.path.join(os.getenv("OUTPUT_DIR", "./output"), "api")
            os.makedirs(api_out_dir, exist_ok=True)
            saved_path = ""
            if up_file:
                safe_api_name = Path(up_file.name).name.replace("/", "_").replace("\\", "_")
                saved_path = os.path.join(api_out_dir, safe_api_name)
                with open(saved_path, "wb") as _f:
                    _f.write(up_file.getbuffer())

            stories = []
            if map_to_stories and st.session_state.test_cases:
                stories = [
                    {"key": tc.get("source_jira_key", ""),
                     "summary": tc.get("tc_title", ""),
                     "acceptance_criteria": tc.get("tc_description", "")}
                    for tc in st.session_state.test_cases
                ]

            postman_path = spec_file_path = har_path = ""
            if saved_path:
                fn = (up_file.name if up_file else "").lower()
                if fn.endswith(".har"):
                    har_path = saved_path
                elif "postman" in fn:
                    postman_path = saved_path
                else:
                    spec_file_path = saved_path

            with st.spinner("🔌 Discovering APIs…"):
                try:
                    from api_discovery_agent import APIDiscoveryAgent
                    agent = APIDiscoveryAgent(
                        spec_url=spec_url.strip(),
                        spec_file_path=spec_file_path,
                        postman_collection_path=postman_path,
                        har_file_path=har_path,
                        base_url=base_url_inp.strip(),
                        stories=stories,
                        output_dir=api_out_dir,
                        openai_api_key=os.getenv("OPENAI_API_KEY") if map_to_stories else None,
                    )
                    _inv, _tcs = agent.discover()
                    _outs = agent.save_outputs(_inv, _tcs)
                    st.session_state.api_inventory  = _inv
                    st.session_state.api_test_cases = _tcs
                    st.session_state.v2_api_outputs = _outs
                    st.success(
                        f"✅ Discovered **{_inv.total_endpoints}** endpoints, "
                        f"generated **{len(_tcs)}** API test cases."
                    )
                except Exception as exc:
                    st.error(f"❌ Discovery failed: {exc}")

    # ── Results ───────────────────────────────────────────────────────────
    _inv = st.session_state.api_inventory
    _tcs = st.session_state.api_test_cases or []
    if not _inv:
        st.info("Configure the API source above and click **Discover APIs**.")
        return

    st.markdown("---")
    mc1, mc2, mc3, mc4 = st.columns(4)
    mc1.metric("Endpoints",         _inv.total_endpoints)
    mc2.metric("API Test Cases",    len(_tcs))
    mc3.metric("Mapped to Stories", sum(1 for ep in _inv.endpoints if ep.matched_story_key))
    mc4.metric("Auth-Required",     sum(1 for ep in _inv.endpoints if ep.auth_required))

    st.markdown("### 📋 Endpoint Inventory")
    ep_rows = [
        {
            "Method":       ep.method,
            "Path":         ep.path,
            "Operation":    ep.semantic_name or ep.summary,
            "Tags":         ", ".join(ep.tags[:3]),
            "Mapped Story": ep.matched_story_key or "—",
            "Auth":         "🔐" if ep.auth_required else "🔓",
            "Test Count":   len(ep.test_scenarios),
            "Deprecated":   "⚠️" if ep.deprecated else "",
        }
        for ep in _inv.endpoints
    ]
    if ep_rows:
        st.dataframe(pd.DataFrame(ep_rows), use_container_width=True, height=320)

    st.markdown("### 🧪 Generated API Test Cases")
    fc_col, _ = st.columns([1, 3])
    show_type = fc_col.selectbox("Filter by scenario type", ["All", "positive", "negative"], key="api_filt")
    tc_rows = [
        {"ID": tc.tc_id, "Title": tc.tc_title, "Method": tc.method,
         "Path": tc.endpoint_path, "Status": tc.expected_status,
         "Scenario": tc.scenario, "Priority": tc.priority,
         "Story": tc.mapped_story_key or "—"}
        for tc in _tcs if (show_type == "All" or tc.test_type == show_type)
    ]
    if tc_rows:
        st.dataframe(pd.DataFrame(tc_rows), use_container_width=True, height=320)

    st.markdown("---")
    dc1, dc2, dc3 = st.columns(3)
    outs = st.session_state.v2_api_outputs
    for col, label, key_name, mime in [
        (dc1, "📄 API TCs (CSV)",      "api_test_cases_csv", "text/csv"),
        (dc2, "🐍 pytest Script",      "pytest_script",       "text/plain"),
        (dc3, "📊 API Coverage HTML",  "api_coverage_html",   "text/html"),
    ]:
        fp = outs.get(key_name, "")
        if fp and os.path.exists(fp):
            with open(fp, "rb") as f:
                col.download_button(label, f, os.path.basename(fp), mime, key=f"dl_api_{key_name}")


# =============================================================================
# TAB 8 — Step Mapping
# =============================================================================
def _render_step_mapping_tab():
    st.markdown("## ⚡ Step Mapping — Enrich Tests with Elements & APIs")
    st.markdown(
        "Each test step is automatically matched to the closest **UI element** "
        "(page title, section, CSS, XPath, id, data-testid) and **API endpoint** "
        "(method, path, expected status). Review the mapping and download executable scripts."
    )

    if not ENHANCER_AVAILABLE:
        st.warning("⚠️ `test_step_enhancer.py` missing from workspace.")
        return

    tcs     = st.session_state.test_cases or []
    has_tcs = bool(tcs)
    has_el  = bool(st.session_state.crawl_result)
    has_api = bool(st.session_state.api_inventory)

    sm1, sm2, sm3 = st.columns(3)
    sm1.metric("Test Cases",   len(tcs) if has_tcs else 0,
               delta="✅ Ready" if has_tcs else "❌ Generate first")
    sm2.metric("UI Elements",  st.session_state.crawl_result.total_elements if has_el else 0,
               delta="✅ Crawled" if has_el else "⬜ Optional — use Elements tab")
    sm3.metric("API Endpoints",st.session_state.api_inventory.total_endpoints if has_api else 0,
               delta="✅ Discovered" if has_api else "⬜ Optional — use APIs tab")

    if not has_tcs:
        st.info("👈 Generate test cases first, then return here.")
        return

    st.markdown("---")
    oc1, oc2 = st.columns(2)
    gen_gherkin    = oc1.checkbox("Generate Gherkin `.feature` file",  value=True, key="sm_gherkin")
    gen_playwright = oc2.checkbox("Generate Playwright Python script", value=True, key="sm_pw")

    if st.button("⚡ Map Steps → Elements & APIs", type="primary", key="sm_run"):
        with st.spinner("⚡ Matching steps to elements and API endpoints…"):
            try:
                from test_step_enhancer import TestStepEnhancer
                el_inv  = st.session_state.v2_crawl_outputs.get("element_inventory", "")
                api_inv = st.session_state.v2_api_outputs.get("api_inventory", "")
                out_dir = os.path.join(os.getenv("OUTPUT_DIR", "./output"), "enhanced")
                enhancer = TestStepEnhancer(
                    element_inventory_path=el_inv,
                    api_inventory_path=api_inv,
                    output_dir=out_dir,
                    openai_api_key=os.getenv("OPENAI_API_KEY"),
                    generate_gherkin=gen_gherkin,
                    generate_playwright=gen_playwright,
                )
                enhanced = enhancer.enhance(tcs)
                enhancer.save_outputs(enhanced)
                st.session_state.enhanced_cases = enhanced
                total_steps  = sum(len(e.steps) for e in enhanced)
                el_matched   = sum(1 for e in enhanced for s in e.steps if s.ui_css_selector)
                api_matched  = sum(1 for e in enhanced for s in e.steps if s.api_path)
                st.success(
                    f"✅ Mapped **{len(enhanced)}** test cases | "
                    f"**{el_matched}/{total_steps}** steps → UI element | "
                    f"**{api_matched}/{total_steps}** steps → API endpoint"
                )
                st.rerun()
            except Exception as exc:
                st.error(f"❌ Mapping failed: {exc}")

    enhanced = st.session_state.enhanced_cases
    if not enhanced:
        st.info("Click **Map Steps** above to enrich test steps.")
        return

    # Downloads
    out_dir = os.path.join(os.getenv("OUTPUT_DIR", "./output"), "enhanced")
    dl1, dl2, dl3, dl4, dl5 = st.columns(5)
    if os.path.exists(out_dir):
        # Playwright Python
        pw_f   = sorted([f for f in os.listdir(out_dir) if re.match(r"test_playwright_\.+\.py$", f)],  reverse=True)
        # Gherkin
        feat_f = sorted([f for f in os.listdir(out_dir) if f.endswith(".feature")], reverse=True)
        # Cypress TypeScript
        cy_f   = sorted([f for f in os.listdir(out_dir) if f.endswith(".cy.ts")],   reverse=True)
        # Selenium Python
        sel_f  = sorted([f for f in os.listdir(out_dir) if re.match(r"test_selenium_\.+\.py$", f)], reverse=True)
        # Enriched JSON
        json_f = sorted([f for f in os.listdir(out_dir) if f.endswith(".json")],    reverse=True)
        # Fallback for Playwright if pattern has no match
        if not pw_f:
            pw_f = sorted([f for f in os.listdir(out_dir) if f.endswith(".py") and "playwright" in f], reverse=True)
        if not sel_f:
            sel_f = sorted([f for f in os.listdir(out_dir) if f.endswith(".py") and "selenium" in f], reverse=True)
        def _sm_dl(col, label, files, mime, key):
            if files:
                fp = os.path.join(out_dir, files[0])
                with open(fp, "rb") as _f:
                    col.download_button(label, _f, files[0], mime, key=key)
        _sm_dl(dl1, "🎭 Playwright",        pw_f,   "text/plain",        "sm_dl_pw")
        _sm_dl(dl2, "🥒 Gherkin",           feat_f, "text/plain",        "sm_dl_gherkin")
        _sm_dl(dl3, "🌲 Cypress (TS)",      cy_f,   "text/plain",        "sm_dl_cy")
        _sm_dl(dl4, "🐍 Selenium (Python)", sel_f,  "text/plain",        "sm_dl_sel")
        _sm_dl(dl5, "📄 Enhanced JSON",     json_f, "application/json",  "sm_dl_json")

    # ── Full test-suite generator (Phase 2) ──────────────────────────────────
    st.markdown("---")
    st.markdown("### 🚀 Generate Full Test Suites")
    st.markdown(
        "Produce **complete, runnable** test suites from all enriched test cases — "
        "not just per-step snippets but full project structures you can run immediately."
    )

    if not SCRIPT_GEN_AVAILABLE:
        st.warning("⚠️ `script_generator.py` or `jinja2` not available.  "
                   "Run `pip install jinja2` and ensure `script_generator.py` is present.")
    else:
        sg_base_url = st.text_input(
            "Base URL for generated scripts",
            value=st.session_state.get("crawl_url", "http://localhost:3000"),
            key="sg_base_url",
        )
        sg_app_name = st.text_input("App / project name", value="MyApp", key="sg_app_name")
        _fw_options = [
            "playwright_python", "playwright_typescript", "gherkin",
            "cypress_typescript", "selenium_python", "github_actions", "k6",
        ]
        sg_frameworks = st.multiselect(
            "Frameworks to generate",
            options=_fw_options,
            default=_fw_options,
            key="sg_frameworks",
        )

        if st.button("🚀 Generate Full Test Suites", type="primary", key="sg_run"):
            with st.spinner("Generating full test suites…"):
                try:
                    sg_out = os.path.join(os.getenv("OUTPUT_DIR", "./output"), "scripts")
                    cfg = GeneratorConfig(
                        base_url=sg_base_url,
                        app_name=sg_app_name,
                        output_dir=sg_out,
                        frameworks=sg_frameworks,
                    )
                    gen = ScriptGenerator(config=cfg)
                    written = gen.save_all(enhanced, output_dir=sg_out)
                    st.session_state.generated_scripts = {
                        os.path.relpath(p, sg_out): p for p in written
                    }
                    st.success(
                        f"✅ Generated **{len(written)}** files in `{sg_out}`"
                    )
                    st.rerun()
                except Exception as exc:
                    st.error(f"❌ Script generation failed: {exc}")

        if st.session_state.generated_scripts:
            st.markdown("#### 📦 Download Generated Suites")
            sg_files = st.session_state.generated_scripts
            # Group into at most 4 columns
            file_items = list(sg_files.items())
            cols = st.columns(min(4, len(file_items)))
            for idx, (rel, abs_path) in enumerate(file_items):
                col = cols[idx % len(cols)]
                if os.path.exists(abs_path):
                    fname = os.path.basename(rel)
                    ext = os.path.splitext(fname)[1]
                    mime = "application/yaml" if ext in (".yml", ".yaml") else "text/plain"
                    with open(abs_path, "rb") as _f:
                        col.download_button(
                            label=f"⬇ {fname}",
                            data=_f,
                            file_name=fname,
                            mime=mime,
                            key=f"sg_dl_{idx}",
                        )
            # Summary table
            rows = [
                {"File": rel, "Size": f"{os.path.getsize(p):,} B"}
                for rel, p in sg_files.items()
                if os.path.exists(p)
            ]
            if rows:
                st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    st.markdown("---")
    st.markdown("### 🗺️ Step Mapping Detail")
    tc_labels = [f"{e.tc_id} — {e.tc_title[:60]}" for e in enhanced]
    sel_idx   = st.selectbox("Select test case to inspect", range(len(tc_labels)),
                              format_func=lambda i: tc_labels[i], key="sm_tc_sel")
    sel_etc   = enhanced[sel_idx]

    sv1, sv2, sv3, sv4, sv5 = st.tabs([
        "🗺️ Step Mapping", "🎭 Playwright", "🥒 Gherkin", "🌲 Cypress", "🐍 Selenium"
    ])

    with sv1:
        st.markdown(
            f"**{sel_etc.tc_id}** — {sel_etc.tc_title}  \n"
            f"Priority: `{sel_etc.priority}` | Type: `{sel_etc.test_type}` | "
            f"Story: `{sel_etc.source_story_key or '—'}`"
        )
        for step in sel_etc.steps:
            # Determine match quality indicators
            has_ui  = bool(step.ui_css_selector)
            has_api = bool(step.api_path)
            ai_used = getattr(step, "ai_matched", False)
            badge = "🟢" if (has_ui or has_api) else "🟡"
            ai_tag = " ⚡AI" if ai_used else ""
            with st.expander(
                f"{badge}{ai_tag} **Step {step.step_number}** — {step.original_text[:90]}",
                expanded=False
            ):
                # Per-step expected result
                if getattr(step, "expected_result", ""):
                    st.markdown(f"✅ **Expected:** {step.expected_result}")

                sc1, sc2, sc3 = st.columns(3)

                # UI Element column
                with sc1:
                    st.markdown("**🔲 UI Element**")
                    if has_ui:
                        st.markdown(
                            f'<span class="el-chip">{step.ui_css_selector}</span>',
                            unsafe_allow_html=True,
                        )
                        st.markdown(f"**Page:** `{step.ui_page_name}`")
                        st.markdown(f"**Semantic:** `{step.ui_semantic_name or '—'}`")
                        if step.ui_xpath:
                            st.markdown(f"**XPath:** `{step.ui_xpath}`")
                        if step.ui_target_url:
                            st.caption(f"URL: {step.ui_target_url}")
                    else:
                        st.caption("No UI element matched")
                        st.caption(f"Action type: `{step.action_type}`")

                # API Endpoint column
                with sc2:
                    st.markdown("**🔌 API Endpoint**")
                    if has_api:
                        st.markdown(
                            f'<span class="api-chip">{step.api_method} {step.api_path}</span>',
                            unsafe_allow_html=True,
                        )
                        st.markdown(f"**Expected status:** `{step.api_expected_status}`")
                        if step.api_request_body:
                            with st.expander("Request body"):
                                st.json(step.api_request_body)
                    else:
                        st.caption("No API endpoint matched")
                    if step.data_variable:
                        st.markdown(f"**Data var:** `{step.data_variable}` = `{step.data_value}`")

                # Generated code column
                with sc3:
                    st.markdown("**🎭 Generated Code**")
                    if step.playwright_python:
                        st.code(step.playwright_python, language="python")
                    else:
                        st.caption("No snippet generated")

    with sv2:
        st.code(sel_etc.playwright_script or "# Not generated — run mapping first", language="python")

    with sv3:
        st.code(sel_etc.gherkin_scenario or "# Not generated — run mapping first", language="gherkin")

    with sv4:
        # Build Cypress snippet inline from step data
        cy_lines = [
            f"// {sel_etc.tc_id}: {sel_etc.tc_title}",
            f"describe('{sel_etc.tc_title}', () => {{",
            f"  it('should complete scenario', () => {{",
        ]
        for step in sel_etc.steps:
            cy_lines.append(f"    // Step {step.step_number}: {step.original_text}")
            snippet = getattr(step, "cypress_typescript", "") or f"    // TODO: {step.original_text}"
            cy_lines.append(snippet)
        cy_lines += ["  });", "});", ""]
        st.code("\n".join(cy_lines), language="javascript")

    with sv5:
        # Build Selenium snippet inline from step data
        func_name = f"test_{re.sub(r'[^a-z0-9]+', '_', sel_etc.tc_id.lower())}"
        sel_lines = [
            f"def {func_name}(driver, auth_headers):",
            f'    """',
            f"    {sel_etc.tc_title}",
            f'    """',
        ]
        for step in sel_etc.steps:
            sel_lines.append(f"    # Step {step.step_number}: {step.original_text}")
            snippet = getattr(step, "selenium_python", "") or f"    # TODO: {step.original_text}"
            sel_lines.append(snippet)
        st.code("\n".join(sel_lines), language="python")

    if sel_etc.test_data_table:
        st.markdown("### 🗂️ Test Data Variables")
        st.dataframe(
            pd.DataFrame(list(sel_etc.test_data_table.items()), columns=["Variable", "Default Value"]),
            use_container_width=True,
        )


# =============================================================================
# TAB 10 — Settings
# =============================================================================
def _render_settings_tab():
    st.markdown("## ⚙️ Settings & Integrations")
    st.info(
        "Credentials entered here are saved to **`.q2a_settings.json`** in the workspace "
        "and override `.env` values.  Add `.q2a_settings.json` to `.gitignore` — "
        "**never commit credentials to source control.**"
    )

    if not SETTINGS_AVAILABLE:
        st.warning("⚠️ `settings_manager.py` not found.  Ensure it is in the workspace root.")
        return

    current = get_all_effective()

    # ── Connection status strip ───────────────────────────────────────────
    conn_c1, conn_c2, conn_c3, conn_c4 = st.columns(4)
    conn_c1.markdown(f"**JIRA** {connection_status_indicator('jira_token')}")
    conn_c2.markdown(f"**Zephyr** {connection_status_indicator('zephyr_pass')}")
    conn_c3.markdown(f"**AI / OpenAI** {connection_status_indicator('openai_api_key')}")
    conn_c4.markdown(f"**Confluence** {connection_status_indicator('confluence_token')}")

    st.markdown("---")

    # ── Inner tabs ────────────────────────────────────────────────────────
    t_jira, t_zephyr, t_ai, t_confluence = st.tabs([
        "🔑 JIRA",
        "🧪 Zephyr Scale",
        "🤖 AI / OpenAI",
        "📖 Confluence _(optional)_",
    ])

    # ── JIRA ─────────────────────────────────────────────────────────────
    with t_jira:
        st.markdown("#### 🔑 JIRA Configuration")
        st.caption("Used for fetching epics, stories, and acceptance criteria.")
        j1, j2 = st.columns(2)
        jira_base  = j1.text_input("JIRA Base URL",  value=current.get("jira_base", ""),
                                    placeholder="https://yourorg.atlassian.net", key="set_jira_base")
        jira_user  = j1.text_input("JIRA User Email", value=current.get("jira_user", ""),
                                    placeholder="you@email.com", key="set_jira_user")
        jira_token = j2.text_input("JIRA API Token", value=current.get("jira_token", ""),
                                    type="password",
                                    placeholder="Atlassian API token",
                                    help="Generate at https://id.atlassian.com/manage-profile/security/api-tokens",
                                    key="set_jira_token")
        if current.get("jira_token"):
            j2.caption(f"Stored: {mask(current['jira_token'])}")

        if st.button("🔌 Test JIRA Connection", key="set_jira_test"):
            base  = st.session_state.get("set_jira_base", "").strip()
            user  = st.session_state.get("set_jira_user", "").strip()
            token = st.session_state.get("set_jira_token", "").strip()
            if not base or not user or not token:
                st.error("Fill in Base URL, User Email, and API Token first.")
            else:
                with st.spinner("Testing JIRA connection…"):
                    try:
                        import requests
                        resp = requests.get(
                            f"{base.rstrip('/')}/rest/api/3/myself",
                            auth=(user, token), timeout=10,
                            headers={"Accept": "application/json"},
                        )
                        if resp.status_code == 200:
                            display_name = resp.json().get("displayName", "")
                            st.success(f"✅ Connected as **{display_name}** ({resp.json().get('emailAddress','')})")
                        elif resp.status_code == 401:
                            st.error("❌ Authentication failed — check email and API token.")
                        else:
                            st.error(f"❌ HTTP {resp.status_code}: {resp.text[:200]}")
                    except Exception as exc:
                        st.error(f"❌ Connection failed: {exc}")

    # ── Zephyr ───────────────────────────────────────────────────────────
    with t_zephyr:
        st.markdown("#### 🧪 Zephyr Scale Configuration")
        st.caption("Used for creating test cycles and pushing execution results.")
        z1, z2 = st.columns(2)
        zephyr_base     = z1.text_input("Zephyr Base URL",   value=current.get("zephyr_base", ""),
                                         placeholder="https://yourorg.atlassian.net", key="set_zephyr_base")
        zephyr_user     = z1.text_input("Zephyr Username",   value=current.get("zephyr_user", ""),
                                         placeholder="you@email.com", key="set_zephyr_user")
        zephyr_pass     = z2.text_input("Zephyr Password / Token", value=current.get("zephyr_pass", ""),
                                         type="password", placeholder="Password or PAT",
                                         key="set_zephyr_pass")
        zephyr_api_tok  = z2.text_input("Zephyr Scale API Token _(if Cloud)_",
                                         value=current.get("zephyr_api_token", ""),
                                         type="password",
                                         placeholder="Used by Execution Feedback push",
                                         key="set_zephyr_api_token")
        za1, za2 = st.columns(2)
        zephyr_folder   = za1.text_input("Default Test Folder ID", value=current.get("zephyr_folder_id", ""),
                                          placeholder="100", key="set_zephyr_folder_id")
        zephyr_release  = za2.text_input("Default Release ID",    value=current.get("zephyr_release_id", ""),
                                          placeholder="1", key="set_zephyr_release_id")

        if st.button("🔌 Test Zephyr Connection", key="set_zephyr_test"):
            base = st.session_state.get("set_zephyr_base", "").strip()
            user = st.session_state.get("set_zephyr_user", "").strip()
            pwd  = st.session_state.get("set_zephyr_pass", "").strip()
            if not base or not user or not pwd:
                st.error("Fill in Base URL, Username, and Password/Token first.")
            else:
                with st.spinner("Testing Zephyr connection…"):
                    try:
                        import requests
                        resp = requests.get(
                            f"{base.rstrip('/')}/rest/atm/1.0/testcase/search",
                            auth=(user, pwd), timeout=10,
                            headers={"Accept": "application/json"},
                            params={"maxResults": 1},
                        )
                        if resp.status_code in (200, 206):
                            st.success("✅ Zephyr connection successful!")
                        elif resp.status_code == 401:
                            st.error("❌ Authentication failed — check credentials.")
                        elif resp.status_code == 404:
                            st.warning("⚠️ Connected but endpoint not found — check base URL (Zephyr Scale vs Squad).")
                        else:
                            st.error(f"❌ HTTP {resp.status_code}: {resp.text[:200]}")
                    except Exception as exc:
                        st.error(f"❌ Connection failed: {exc}")

    # ── AI / OpenAI ───────────────────────────────────────────────────────
    with t_ai:
        st.markdown("#### 🤖 AI / OpenAI Configuration")
        st.caption("Used for test case generation, semantic element naming, and step enrichment.")
        ai1, ai2 = st.columns(2)
        openai_key    = ai1.text_input("OpenAI API Key",   value=current.get("openai_api_key", ""),
                                        type="password",
                                        placeholder="sk-proj-…",
                                        help="Generate at https://platform.openai.com/api-keys",
                                        key="set_openai_api_key")
        openai_model  = ai2.text_input("Primary Model",   value=current.get("openai_model", "gpt-4o-mini"),
                                        placeholder="gpt-4o-mini",
                                        key="set_openai_model")
        openai_vision = ai2.text_input("Vision Model",    value=current.get("openai_vision_model", "gpt-4o"),
                                        placeholder="gpt-4o",
                                        help="Vision-capable model for image screenshot analysis",
                                        key="set_openai_vision_model")
        if current.get("openai_api_key"):
            ai1.caption(f"Stored: {mask(current['openai_api_key'])}")

        if st.button("🔌 Test OpenAI Connection", key="set_ai_test"):
            key = st.session_state.get("set_openai_api_key", "").strip()
            if not key:
                st.error("Enter an OpenAI API key first.")
            else:
                with st.spinner("Testing OpenAI connection…"):
                    try:
                        import requests
                        resp = requests.get(
                            "https://api.openai.com/v1/models",
                            headers={"Authorization": f"Bearer {key}"},
                            timeout=10,
                        )
                        if resp.status_code == 200:
                            model_count = len(resp.json().get("data", []))
                            st.success(f"✅ OpenAI connected — {model_count} models accessible.")
                        elif resp.status_code == 401:
                            st.error("❌ Invalid API key.")
                        else:
                            st.error(f"❌ HTTP {resp.status_code}: {resp.text[:200]}")
                    except Exception as exc:
                        st.error(f"❌ Connection failed: {exc}")

    # ── Confluence ────────────────────────────────────────────────────────
    with t_confluence:
        st.markdown("#### 📖 Confluence Integration")
        st.markdown(
            "Connect to Confluence to import requirements from pages, spaces, and labels.  "
            "This is **optional** — test cases can still be generated from JIRA alone."
        )
        cf1, cf2 = st.columns(2)
        conf_base  = cf1.text_input("Confluence Base URL",  value=current.get("confluence_base", ""),
                                     placeholder="https://yourorg.atlassian.net",
                                     help="Same Atlassian URL as JIRA for Cloud. Suffix /wiki added automatically.",
                                     key="set_confluence_base")
        conf_user  = cf1.text_input("Confluence User Email", value=current.get("confluence_user", ""),
                                     placeholder="you@email.com", key="set_confluence_user")
        conf_tok   = cf2.text_input("Confluence API Token",  value=current.get("confluence_token", ""),
                                     type="password",
                                     placeholder="Atlassian API token (same as JIRA token for Cloud)",
                                     key="set_confluence_token")
        conf_space = cf2.text_input("Default Space Key",     value=current.get("confluence_default_space", ""),
                                     placeholder="TEAM, PROJ, QA…  (optional)",
                                     key="set_confluence_default_space")
        if current.get("confluence_token"):
            cf2.caption(f"Stored: {mask(current['confluence_token'])}")

        if st.button("🔌 Test Confluence Connection", key="set_conf_test"):
            base  = st.session_state.get("set_confluence_base", "").strip()
            user  = st.session_state.get("set_confluence_user", "").strip()
            token = st.session_state.get("set_confluence_token", "").strip()
            if not base or not user or not token:
                st.error("Fill in Base URL, User Email, and API Token first.")
            elif not CONFLUENCE_AVAILABLE:
                st.error("⚠️ `confluence_agent.py` not found.")
            else:
                with st.spinner("Testing Confluence connection…"):
                    try:
                        cf_agent = ConfluenceAgent(base_url=base, user=user, api_token=token)
                        result   = cf_agent.test_connection()
                        if result["ok"]:
                            st.success(f"✅ {result['message']}")
                        else:
                            st.error(f"❌ {result['message']}")
                    except Exception as exc:
                        st.error(f"❌ {exc}")

        # ── Browse & Import ────────────────────────────────────────────────
        st.markdown("---")
        with st.expander("📖 Browse & Import Requirements from Confluence", expanded=False):
            if not CONFLUENCE_AVAILABLE:
                st.warning("⚠️ `confluence_agent.py` not in workspace.")
            else:
                bbase  = st.session_state.get("set_confluence_base", "") or current.get("confluence_base", "")
                buser  = st.session_state.get("set_confluence_user", "") or current.get("confluence_user", "")
                btoken = st.session_state.get("set_confluence_token", "") or current.get("confluence_token", "")

                if not (bbase and buser and btoken):
                    st.info("Configure and save Confluence credentials above, then expand this section.")
                else:
                    # Space browser
                    if st.button("📂 Load Spaces", key="cf_load_spaces"):
                        with st.spinner("Fetching spaces…"):
                            try:
                                cf_agent = ConfluenceAgent(bbase, buser, btoken)
                                spaces = cf_agent.get_spaces(limit=50)
                                st.session_state.confluence_spaces = [
                                    {"key": s.key, "name": s.name, "url": s.url} for s in spaces
                                ]
                                st.success(f"✅ Found {len(spaces)} spaces.")
                                st.rerun()
                            except Exception as exc:
                                st.error(f"❌ {exc}")

                    if st.session_state.confluence_spaces:
                        space_opts = {s["key"]: f"{s['key']} — {s['name']}"
                                      for s in st.session_state.confluence_spaces}
                        sel_space = st.selectbox(
                            "Select space",
                            options=list(space_opts.keys()),
                            format_func=lambda k: space_opts[k],
                            key="cf_sel_space",
                        )
                    else:
                        sel_space = st.text_input("Space Key", placeholder="PROJ",
                                                   value=conf_space, key="cf_sel_space_manual")

                    page_search = st.text_input("Search pages by title or keyword", key="cf_page_search")

                    if st.button("🔍 Search Pages", key="cf_search_pages"):
                        with st.spinner("Searching pages…"):
                            try:
                                cf_agent = ConfluenceAgent(bbase, buser, btoken)
                                pages = (
                                    cf_agent.search_pages(page_search, space_key=sel_space, limit=30)
                                    if page_search
                                    else cf_agent.get_pages_in_space(sel_space, limit=30)
                                )
                                st.session_state.confluence_pages = [
                                    {"id": p.page_id, "title": p.title,
                                     "url": p.url, "modified": p.last_modified}
                                    for p in pages
                                ]
                                st.success(f"✅ Found {len(pages)} pages.")
                                st.rerun()
                            except Exception as exc:
                                st.error(f"❌ {exc}")

                    if st.session_state.confluence_pages:
                        import pandas as _pd2
                        page_df = _pd2.DataFrame(st.session_state.confluence_pages)
                        st.dataframe(page_df[["id", "title", "modified"]],
                                     use_container_width=True, hide_index=True)

                        page_opts = {p["id"]: f"[{p['id']}] {p['title']}"
                                     for p in st.session_state.confluence_pages}
                        sel_page = st.selectbox(
                            "Select page to import requirements from",
                            options=list(page_opts.keys()),
                            format_func=lambda k: page_opts[k],
                            key="cf_sel_page",
                        )
                        req_prefix = st.text_input("Requirement ID prefix", value="REQ", key="cf_prefix")

                        if st.button("📥 Import Requirements from this Page", type="primary",
                                     key="cf_import_reqs"):
                            with st.spinner("Extracting requirements…"):
                                try:
                                    cf_agent = ConfluenceAgent(bbase, buser, btoken)
                                    reqs = cf_agent.extract_requirements(sel_page, prefix=req_prefix)
                                    st.session_state.confluence_requirements = [
                                        r.to_story_dict() for r in reqs
                                    ]
                                    st.success(
                                        f"✅ Imported **{len(reqs)}** requirements from "
                                        f"**{page_opts[sel_page]}** into session.  "
                                        f"They will be included as additional context when generating test cases."
                                    )
                                    st.rerun()
                                except Exception as exc:
                                    st.error(f"❌ {exc}")

                    if st.session_state.confluence_requirements:
                        st.markdown(
                            f"**📋 {len(st.session_state.confluence_requirements)} requirement(s) "
                            f"imported and ready to use in generation.**"
                        )
                        req_rows = [
                            {"ID": r.get("key", ""), "Title": r.get("summary", ""),
                             "Has AC": "✅" if r.get("acceptance_criteria") else "—"}
                            for r in st.session_state.confluence_requirements
                        ]
                        st.dataframe(pd.DataFrame(req_rows),
                                     use_container_width=True, hide_index=True)
                        if st.button("🗑️ Clear Imported Requirements", key="cf_clear_reqs"):
                            st.session_state.confluence_requirements = []
                            st.rerun()

    st.markdown("---")

    # ── Save / Clear / Reload buttons ─────────────────────────────────────
    sc1, sc2, sc3 = st.columns([2, 1, 1])

    if sc1.button("💾 Save All Settings", type="primary", key="settings_save"):
        new_settings: dict[str, str] = {
            # JIRA
            "jira_base":                st.session_state.get("set_jira_base", ""),
            "jira_user":                st.session_state.get("set_jira_user", ""),
            "jira_token":               st.session_state.get("set_jira_token", ""),
            # Zephyr
            "zephyr_base":              st.session_state.get("set_zephyr_base", ""),
            "zephyr_user":              st.session_state.get("set_zephyr_user", ""),
            "zephyr_pass":              st.session_state.get("set_zephyr_pass", ""),
            "zephyr_api_token":         st.session_state.get("set_zephyr_api_token", ""),
            "zephyr_folder_id":         st.session_state.get("set_zephyr_folder_id", ""),
            "zephyr_release_id":        st.session_state.get("set_zephyr_release_id", ""),
            # AI
            "openai_api_key":           st.session_state.get("set_openai_api_key", ""),
            "openai_model":             st.session_state.get("set_openai_model", ""),
            "openai_vision_model":      st.session_state.get("set_openai_vision_model", ""),
            # Confluence
            "confluence_base":          st.session_state.get("set_confluence_base", ""),
            "confluence_user":          st.session_state.get("set_confluence_user", ""),
            "confluence_token":         st.session_state.get("set_confluence_token", ""),
            "confluence_default_space": st.session_state.get("set_confluence_default_space", ""),
        }
        # Only save non-empty values (don't overwrite populated .env settings with blanks)
        filtered = {k: v for k, v in new_settings.items() if v.strip()}
        save_settings(filtered)
        apply_to_env(filtered)
        st.success(f"✅ Settings saved to `.q2a_settings.json` ({len(filtered)} values)")
        st.rerun()

    if sc2.button("↺ Reload from .env", key="settings_reload"):
        clear_settings()
        apply_to_env()
        st.info("🔄 Settings cleared — `.env` values are now active.")
        st.rerun()

    if sc3.button("🗑️ Clear All Settings", key="settings_clear"):
        clear_settings()
        st.warning("⚠️ Settings file deleted.  `.env` values remain active.")
        st.rerun()

    # ── Settings file path ─────────────────────────────────────────────────
    from settings_manager import SETTINGS_FILE as _SF
    st.caption(f"📁 Settings file: `{_SF.resolve()}`  |  Exists: {'✅' if _SF.exists() else '❌'}")
    if _SF.exists():
        with st.expander("📄 View raw `.q2a_settings.json`", expanded=False):
            raw = load_settings()
            # Mask secrets before display
            display = {}
            for k, v in raw.items():
                if any(s in k for s in ("token", "pass", "key", "secret")):
                    display[k] = mask(v)
                else:
                    display[k] = v
            st.json(display)

    # ── Cost / Usage History (admin only) ──────────────────────────────────
    st.markdown("---")
    st.markdown("### 💰 OpenAI Usage History")
    try:
        _cost_events = _audit.get_events(event_type="openai_usage", limit=200)
        if _cost_events:
            _total_prompt = sum(e["details"].get("prompt_tokens", 0) for e in _cost_events)
            _total_compl  = sum(e["details"].get("completion_tokens", 0) for e in _cost_events)
            _total_all    = sum(e["details"].get("total_tokens", 0) for e in _cost_events)
            _total_calls  = len(_cost_events)

            # Estimate cost
            _model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
            _pricing = {
                "gpt-4o-mini":  {"input": 0.00015, "output": 0.0006},
                "gpt-4o":       {"input": 0.0025,  "output": 0.01},
                "gpt-4-turbo":  {"input": 0.01,    "output": 0.03},
                "gpt-3.5-turbo":{"input": 0.0005,  "output": 0.0015},
            }
            _prices = _pricing.get(_model, _pricing["gpt-4o-mini"])
            _est_cost = (_total_prompt / 1000) * _prices["input"] + (_total_compl / 1000) * _prices["output"]

            hc1, hc2, hc3, hc4 = st.columns(4)
            hc1.metric("Total API Calls", f"{_total_calls:,}")
            hc2.metric("Total Tokens", f"{_total_all:,}")
            hc3.metric("Est. Total Cost", f"${_est_cost:.4f}")
            hc4.metric("Avg Tokens/Call", f"{_total_all // max(_total_calls, 1):,}")

            with st.expander("📋 Recent API Calls", expanded=False):
                _rows = []
                for ev in _cost_events[:50]:
                    d = ev["details"]
                    _rows.append({
                        "Timestamp": ev["timestamp"][:19].replace("T", " "),
                        "Model": d.get("model", ""),
                        "Prompt Tokens": d.get("prompt_tokens", 0),
                        "Completion Tokens": d.get("completion_tokens", 0),
                        "Total Tokens": d.get("total_tokens", 0),
                    })
                st.dataframe(pd.DataFrame(_rows), use_container_width=True, height=300)
        else:
            st.info("No OpenAI usage recorded yet. Generate test cases to see usage data.")
    except Exception as _cost_err:
        st.warning(f"⚠️ Could not load usage history: {_cost_err}")


# =============================================================================
# TAB 9 — Execution Feedback
# =============================================================================
def _render_feedback_tab():
    st.markdown("### 📊 Execution Feedback")
    st.markdown(
        "Import test execution results (JUnit XML, Allure, or Playwright JSON) to close the "
        "loop: see pass/fail rates, detect flaky tests, and compare design coverage vs "
        "execution-verified coverage."
    )

    if not FEEDBACK_AVAILABLE:
        st.warning("⚠️ `execution_feedback_agent.py` not found.  "
                   "Ensure the file exists in the project root.")
        return

    # ── Upload section ────────────────────────────────────────────────────
    st.markdown("#### 📂 Upload Results File")
    uc1, uc2 = st.columns([3, 1])
    uploaded = uc1.file_uploader(
        "JUnit XML, Playwright JSON, or Allure results file",
        type=["xml", "json"],
        key="fb_upload",
    )
    fmt_choice = uc2.selectbox(
        "Format", ["auto", "junit", "playwright", "allure"], key="fb_fmt"
    )

    if uploaded is not None:
        # Save to temp location
        import tempfile
        suffix = Path(uploaded.name).suffix
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp.write(uploaded.read())
            tmp_path = tmp.name

        if st.button("🔍 Parse & Analyse", type="primary", key="fb_parse"):
            with st.spinner("Parsing results…"):
                try:
                    db_path = os.path.join(
                        os.getenv("OUTPUT_DIR", "./output"), ".q2a_history.db"
                    )
                    agent = ExecutionFeedbackAgent(db_path=db_path)
                    tcs = st.session_state.get("test_cases") or []
                    report = agent.run(
                        tmp_path,
                        fmt=fmt_choice,
                        test_cases=tcs,
                    )
                    st.session_state.feedback_report = report
                    st.session_state.feedback_agent = agent
                    st.success(f"✅ Parsed **{report.total}** results from `{uploaded.name}`")
                    st.rerun()
                except Exception as exc:
                    st.error(f"❌ {exc}")
                    st.exception(exc)
                finally:
                    try:
                        os.unlink(tmp_path)
                    except Exception:
                        pass

    report = st.session_state.get("feedback_report")
    if not report:
        st.info("👆 Upload a results file and click **Parse & Analyse** to begin.")
        return

    st.markdown("---")

    # ── Metrics banner ────────────────────────────────────────────────────
    mc1, mc2, mc3, mc4, mc5 = st.columns(5)
    mc1.metric("Total",     report.total)
    mc2.metric("✅ Passed", report.passed,  delta=None)
    mc3.metric("❌ Failed", report.failed,  delta=None)
    mc4.metric("⏭ Skipped", report.skipped)
    mc5.metric("🔄 Flaky",  len(report.flaky_tests))

    pass_pct = report.pass_rate
    colour = "green" if pass_pct >= 90 else "orange" if pass_pct >= 70 else "red"
    st.markdown(
        f'<div style="font-size:1.3rem;font-weight:700;color:{colour};">'
        f'Pass rate: {pass_pct:.1f}%</div>',
        unsafe_allow_html=True,
    )

    # ── Execution-verified coverage ───────────────────────────────────────
    tcs = st.session_state.get("test_cases") or []
    if tcs:
        agent = st.session_state.get("feedback_agent")
        if agent:
            cov = agent.calculate_verified_coverage(tcs, report.results)
            st.markdown("#### 🏆 Coverage: Design vs Execution-Verified")
            cv1, cv2, cv3, cv4 = st.columns(4)
            cv1.metric("Design Coverage", f"{cov['design_covered']}/{cov['total_tcs']}")
            cv2.metric("Execution Verified", f"{cov['execution_verified']}/{cov['total_tcs']}")
            cv3.metric("Verified Rate", f"{cov['verified_rate']}%")
            cv4.metric("Unrun TCs", cov["unrun"])

    # ── Flaky tests ───────────────────────────────────────────────────────
    if report.flaky_tests:
        st.markdown("#### 🔄 Flaky Tests Detected")
        st.warning(
            f"{len(report.flaky_tests)} test(s) showed both pass and fail in recent runs."
        )
        flaky_df = pd.DataFrame({"Flaky Test Name": report.flaky_tests})
        st.dataframe(flaky_df, use_container_width=True, hide_index=True)

    # ── Results table with sub-tabs ───────────────────────────────────────
    st.markdown("---")
    fb1, fb2, fb3 = st.tabs(["📋 All Results", "❌ Failures", "📈 Run History"])

    all_rows = [
        {
            "TC ID": r.tc_id or "—",
            "Test Name": r.name[:80],
            "Suite": r.suite[:40] if r.suite else "—",
            "Status": r.status,
            "Duration (ms)": round(r.duration_ms),
            "Error": r.error_message[:120] if r.error_message else "",
        }
        for r in report.results
    ]

    with fb1:
        filt_statuses = st.multiselect(
            "Filter by status",
            ["passed", "failed", "error", "skipped"],
            default=["passed", "failed", "error", "skipped"],
            key="fb_filt_status",
        )
        filtered = [r for r in all_rows if r["Status"] in filt_statuses]
        if filtered:
            df = pd.DataFrame(filtered)
            # Colour Status column
            def _colour_status(v):
                c = {"passed": "#d4edda", "failed": "#f8d7da",
                     "error": "#f5c6cb", "skipped": "#fff3cd"}.get(v, "")
                return f"background-color:{c}" if c else ""
            st.dataframe(
                df.style.applymap(_colour_status, subset=["Status"]),
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("No results match the current filter.")

    with fb2:
        failed_rows = [r for r in all_rows if r["Status"] in ("failed", "error")]
        if failed_rows:
            for row in failed_rows:
                with st.expander(f"❌ {row['Test Name']}", expanded=False):
                    st.markdown(f"**TC ID:** {row['TC ID']}  |  "
                                f"**Suite:** {row['Suite']}  |  "
                                f"**Duration:** {row['Duration (ms)']} ms")
                    if row["Error"]:
                        st.code(row["Error"], language="text")
        else:
            st.success("🎉 No failures in this run!")

    with fb3:
        agent = st.session_state.get("feedback_agent")
        if agent:
            history = agent.get_run_history()
            if history:
                hist_df = pd.DataFrame(history)
                st.dataframe(hist_df, use_container_width=True, hide_index=True)
                # Trend chart
                if len(history) > 1:
                    chart_data = pd.DataFrame({
                        "Run": [h["run_id"][-15:] for h in reversed(history)],
                        "Passed": [h["passed"] for h in reversed(history)],
                        "Failed": [h["failed"] for h in reversed(history)],
                    }).set_index("Run")
                    st.bar_chart(chart_data)
            else:
                st.info("No run history yet — this is the first run.")

    # ── Export ────────────────────────────────────────────────────────────
    st.markdown("---")
    ec1, ec2 = st.columns(2)

    report_json = json.dumps(report.to_dict(), indent=2)
    ec1.download_button(
        "💾 Download Report (JSON)",
        data=report_json.encode(),
        file_name=f"feedback_report_{datetime.now().strftime('%Y%m%dT%H%M%S')}.json",
        mime="application/json",
        key="fb_dl_json",
    )

    import io, csv as _csv
    buf = io.StringIO()
    fields = ["TC ID", "Test Name", "Suite", "Status", "Duration (ms)", "Error"]
    writer = _csv.DictWriter(buf, fieldnames=fields)
    writer.writeheader()
    writer.writerows(all_rows)
    ec2.download_button(
        "💾 Download Results (CSV)",
        data=buf.getvalue().encode(),
        file_name=f"feedback_results_{datetime.now().strftime('%Y%m%dT%H%M%S')}.csv",
        mime="text/csv",
        key="fb_dl_csv",
    )

    # ── Zephyr push (optional) ────────────────────────────────────────────
    with st.expander("🚀 Push to Zephyr Scale (optional)", expanded=False):
        zc1, zc2 = st.columns(2)
        zephyr_token = zc1.text_input(
            "Zephyr Scale API Token", type="password", key="fb_zephyr_token"
        )
        zephyr_project = zc2.text_input(
            "Zephyr Project Key", value="", placeholder="PROJ", key="fb_zephyr_proj"
        )
        cycle_name = st.text_input(
            "Test Cycle Name",
            value=f"Q2A Run {datetime.now().strftime('%Y-%m-%d')}",
            key="fb_cycle_name",
        )
        if st.button("📤 Push Results to Zephyr", key="fb_zephyr_push"):
            if not zephyr_token or not zephyr_project:
                st.error("Please enter both Zephyr API token and project key.")
            else:
                with st.spinner("Pushing to Zephyr…"):
                    try:
                        push_agent = ExecutionFeedbackAgent(
                            db_path=":memory:",
                            zephyr_token=zephyr_token,
                        )
                        resp = push_agent.push_to_zephyr(
                            report.results,
                            project_key=zephyr_project,
                            test_cycle_name=cycle_name,
                        )
                        st.success(f"✅ Pushed! Response: {resp}")
                    except Exception as exc:
                        st.error(f"❌ Zephyr push failed: {exc}")


# =============================================================================
# AUTHENTICATION
# =============================================================================
_AUTH_CONFIG_PATH = Path(__file__).parent / "auth_config.yaml"


def _load_auth_config() -> dict:
    """Load auth_config.yaml; return empty dict if missing."""
    if not _AUTH_CONFIG_PATH.exists():
        return {}
    with open(_AUTH_CONFIG_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def _get_user_role(username: str, config: dict) -> str:
    """Return role string for a user (default 'user')."""
    return (
        config.get("credentials", {})
        .get("usernames", {})
        .get(username, {})
        .get("role", "user")
    )


# =============================================================================
# MAIN
# =============================================================================
def main():
    # ── Authentication gate ───────────────────────────────────────────────
    auth_enabled = AUTH_AVAILABLE and _AUTH_CONFIG_PATH.exists()
    user_role = "admin"  # default when auth is off

    if auth_enabled:
        config = _load_auth_config()
        cookie_cfg = config.get("cookie", {})
        authenticator = stauth.Authenticate(
            config["credentials"],
            cookie_name=cookie_cfg.get("name", "q2a_auth"),
            cookie_key=cookie_cfg.get("key", "q2a-secret-key"),
            cookie_expiry_days=cookie_cfg.get("expiry_days", 30),
        )
        # v0.4.x: login() renders the form and stores results in session_state
        authenticator.login(location="sidebar")

        authentication_status = st.session_state.get("authentication_status")
        name     = st.session_state.get("name")
        username = st.session_state.get("username")

        if authentication_status is False:
            st.error("❌ Username / password incorrect.")
            return
        if not authentication_status:
            st.info("👤 Please log in using the sidebar.")
            return

        # Authenticated — store role + render logout
        user_role = _get_user_role(username, config)
        with st.sidebar:
            st.markdown(f"👤 **{name}** (`{user_role}`)")
            authenticator.logout("Logout", "sidebar")
            st.markdown("---")

    st.markdown('<p class="main-header">🧪 Q2A with AI</p>', unsafe_allow_html=True)
    st.markdown(
        '<p class="main-subheader">'
        'JIRA Epic → AI Test Cases → Review &amp; Approve → Element &amp; API Mapping → Automation Scripts'
        ' | V2.0 Enterprise'
        '</p>',
        unsafe_allow_html=True,
    )

    # ── Sidebar ───────────────────────────────────────────────────────────
    with st.sidebar:
        # Connection status indicators
        jira_ok = bool(get_setting("jira_token") or os.getenv("JIRA_TOKEN", ""))
        ai_ok   = bool(get_setting("openai_api_key") or os.getenv("OPENAI_API_KEY", ""))
        if not ai_ok:
            missing = []
            if not jira_ok: missing.append("JIRA")
            if not ai_ok:   missing.append("OpenAI")
            st.warning(f"⚙️ Configure **{' & '.join(missing)}** in the **Settings** tab first.")

        st.markdown("## ⚙️ Generate Test Cases")

        # ── Requirements source selector ──────────────────────────────────
        _SOURCE_OPTIONS = [
            "🏷️ JIRA Epic",
            "📄 Confluence Only",
            "🔗 Both (JIRA + Confluence)",
        ]
        req_source = st.radio(
            "Requirements source",
            _SOURCE_OPTIONS,
            index=0,
            help=(
                "**JIRA Epic** — fetch stories from a JIRA epic key.\n"
                "**Confluence Only** — use requirements imported from Confluence (Settings → Confluence).\n"
                "**Both** — JIRA stories + Confluence requirements combined."
            ),
        )
        _use_jira       = req_source in (_SOURCE_OPTIONS[0], _SOURCE_OPTIONS[2])
        _use_confluence = req_source in (_SOURCE_OPTIONS[1], _SOURCE_OPTIONS[2])

        # ── JIRA epic key (shown only when JIRA is involved) ──────────────
        epic_key = ""
        if _use_jira:
            epic_key = st.text_input(
                "Epic Key *", placeholder="CS-1 / PROJ-42", help="Your JIRA epic key"
            )

        # ── Confluence requirements panel ─────────────────────────────────
        if _use_confluence:
            st.markdown("---")
            n_reqs = len(st.session_state.confluence_requirements)
            if n_reqs:
                st.success(f"📖 **{n_reqs}** Confluence requirement(s) loaded.")
                if st.button("🗑️ Clear Confluence reqs", key="sb_clear_conf_reqs"):
                    st.session_state.confluence_requirements = []
                    st.rerun()
            else:
                st.info(
                    "No Confluence requirements loaded yet.  \n"
                    "Go to **⚙️ Settings → Confluence** to browse and import requirements."
                )

        st.markdown("---")
        st.markdown("### 🧪 Test Type")
        test_type_selection = st.multiselect(
            "Select test type(s) to generate",
            ["🖥️ UI Testing", "🔌 API Testing", "🔗 Integration Testing"],
            default=["🖥️ UI Testing"],
            help="Choose which types of test cases to generate. Multiple types will generate separate test cases for each.",
        )

        st.markdown("---")
        st.markdown("### 📸 Images _(optional)_")
        uploaded_images = st.file_uploader(
            "UI screenshots / mockups",
            type=["png", "jpg", "jpeg", "gif", "webp"],
            accept_multiple_files=True,
        )
        if uploaded_images:
            st.success(f"✅ {len(uploaded_images)} image(s) ready")

        st.markdown("---")
        with st.expander("🔧 Advanced Options"):
            enable_images = st.checkbox("Image Analysis",  value=True)
            enable_e2e    = st.checkbox("E2E Tests",        value=True)
            enable_hybrid = st.checkbox("Hybrid Coverage",  value=True)
            ai_weight     = st.slider("AI Weight %", 0, 100, 30) / 100
            token_budget  = st.number_input(
                "Token Budget (0 = unlimited)",
                min_value=0, max_value=1_000_000, value=0, step=10000,
                help="Max total tokens per generation run. 0 means no limit.",
            )

        st.markdown("---")
        generate_btn = st.button("🚀 Generate Test Cases", type="primary", use_container_width=True)

        # Status strip
        if st.session_state.test_cases:
            tc_list  = st.session_state.test_cases
            approved = sum(1 for tc in tc_list if st.session_state.tc_status.get(tc.get("tc_id")) == "approved")
            rejected = sum(1 for tc in tc_list if st.session_state.tc_status.get(tc.get("tc_id")) == "rejected")
            pending  = len(tc_list) - approved - rejected
            st.markdown("---")
            st.caption(f"📋 **{len(tc_list)}** TCs generated")
            st.caption(f"✅ {approved} approved  ❌ {rejected} rejected  🟡 {pending} pending")
            # Show test type breakdown
            _sb_types: dict = {}
            for _tc in tc_list:
                _tt = _tc.get("test_type", "Unknown")
                _sb_types[_tt] = _sb_types.get(_tt, 0) + 1
            if _sb_types:
                _sb_label_map = {"Ui": "🖥️UI", "Api": "🔌API", "Integration": "🔗Intg", "E2E": "🔗E2E", "Positive": "✅Pos", "Negative": "❌Neg"}
                _parts = [f"{_sb_label_map.get(k,k)} {v}" for k, v in _sb_types.items()]
                st.caption("  ".join(_parts))
            if st.session_state.crawl_result:
                st.caption(f"🔍 {st.session_state.crawl_result.total_elements} elements crawled")
            if st.session_state.api_inventory:
                st.caption(f"🔌 {st.session_state.api_inventory.total_endpoints} API endpoints")

    # ── Generation handler ────────────────────────────────────────────────
    if generate_btn:
        # ── Validation ────────────────────────────────────────────────────
        _conf_reqs = st.session_state.confluence_requirements
        if _use_jira and not epic_key:
            st.error("❌ Please enter a JIRA Epic Key (or switch source to **Confluence Only**).")
        elif _use_confluence and not _conf_reqs:
            st.error(
                "❌ No Confluence requirements loaded. "
                "Go to **⚙️ Settings → Confluence** to import requirements first."
            )
        else:
            if uploaded_images:
                with st.spinner("📸 Saving images…"):
                    st.session_state.uploaded_images = save_uploaded_images(uploaded_images)
            os.environ["ENABLE_IMAGE_ANALYSIS"]  = str(enable_images).lower()
            os.environ["GENERATE_E2E_TESTS"]     = str(enable_e2e).lower()
            os.environ["ENABLE_HYBRID_COVERAGE"] = str(enable_hybrid).lower()
            os.environ["HYBRID_AI_WEIGHT"]       = str(ai_weight)
            os.environ["TOKEN_BUDGET_PER_SESSION"] = str(token_budget)

            # Map UI labels to internal test type keys
            _type_map = {
                "🖥️ UI Testing": "ui",
                "🔌 API Testing": "api",
                "🔗 Integration Testing": "integration",
            }
            selected_test_types = [_type_map[t] for t in test_type_selection if t in _type_map] or ["ui"]
            os.environ["TEST_TYPES"] = ",".join(selected_test_types)

            # ── Label shown in spinner / success message ───────────────────
            if _use_jira and _use_confluence:
                _gen_label = f"{epic_key} + {len(_conf_reqs)} Confluence req(s)"
            elif _use_jira:
                _gen_label = epic_key
            else:
                _gen_label = f"{len(_conf_reqs)} Confluence requirement(s)"

            with st.spinner(f"🤖 Generating test cases for **{_gen_label}**… this may take a few minutes."):
                try:
                    generator = ZephyrTestCaseGenerator()

                    # ── Route to the right generation path ──────────────────
                    if _use_jira:
                        # JIRA (with optional Confluence augmentation)
                        extra = _conf_reqs if _use_confluence else []
                        result = generator.process_epic_to_test_cases(
                            epic_key, extra_stories=extra
                        )
                    else:
                        # Confluence only — no JIRA epic needed
                        result = generator.process_confluence_requirements(
                            _conf_reqs, label="CONF"
                        )

                    st.session_state.generated = True
                    st.session_state.reports   = result
                    st.session_state.tc_status = {}
                    st.session_state.tc_edits  = {}

                    # Capture token usage for cost dashboard
                    st.session_state.token_usage = generator.get_session_usage()

                    raw_tcs = result.get("test_cases") or []
                    tcs = []
                    for tc in raw_tcs:
                        if hasattr(tc, "__dict__"):
                            d = {
                                "tc_id":           getattr(tc, "tc_id",           ""),
                                "tc_title":        getattr(tc, "tc_title",        ""),
                                "tc_description":  getattr(tc, "tc_description",  ""),
                                "test_data":       getattr(tc, "test_data",       {}),
                                "test_steps":      getattr(tc, "test_steps",      []),
                                "expected_result": getattr(tc, "expected_result", ""),
                                "test_type":       getattr(tc, "test_type",       ""),
                                "tags":            getattr(tc, "tags",            []),
                                "source_jira_key": getattr(tc, "source_jira_key",""),
                                "priority":        getattr(tc, "priority",        "Medium"),
                            }
                            if isinstance(d["test_data"], str):
                                try:
                                    d["test_data"] = json.loads(d["test_data"])
                                except Exception:
                                    pass
                            tcs.append(d)
                        else:
                            tcs.append(tc)

                    if not tcs and "test_cases_file" in result:
                        tf = result["test_cases_file"]
                        if os.path.exists(tf):
                            tcs = load_test_cases(tf)

                    st.session_state.test_cases = tcs
                    _audit.log(
                        "tc_generated",
                        user=st.session_state.get("username", ""),
                        label=_gen_label,
                        tc_count=len(tcs),
                        source="jira" if _use_jira else "confluence",
                    )
                    st.success(f"✅ Generated **{len(tcs)}** test cases for **{_gen_label}**!")
                    st.rerun()
                except Exception as exc:
                    st.error(f"❌ {exc}")
                    st.exception(exc)


    # ── Always-visible tab layout (role-aware) ──────────────────────────
    _tab_names = [
        "🚀 Generate",
        "✅ Review & Approve",
        "📊 Coverage",
        "📄 HTML Report",
        "💾 Downloads",
        "🔍 Elements",
        "🔌 APIs",
        "⚡ Step Mapping",
        "📊 Execution Feedback",
    ]
    if user_role == "admin":
        _tab_names.append("⚙️ Settings")

    tabs = st.tabs(_tab_names)

    with tabs[0]: _render_generate_tab()
    with tabs[1]: _render_review_tab()
    with tabs[2]: _render_coverage_tab()
    with tabs[3]: _render_html_tab()
    with tabs[4]: _render_downloads_tab()
    with tabs[5]: _render_elements_tab()
    with tabs[6]: _render_apis_tab()
    with tabs[7]: _render_step_mapping_tab()
    with tabs[8]: _render_feedback_tab()
    if user_role == "admin":
        with tabs[9]: _render_settings_tab()


if __name__ == "__main__":
    main()
