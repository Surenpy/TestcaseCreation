# Q2A with AI — Enterprise V2.0 Roadmap
## QA Architect Vision: Next Major Version

---

## Executive Summary

The current platform (V1.x) successfully automates **JIRA Epic → AI Test Case → Zephyr** with formula + AI hybrid coverage analysis. V2.0 transforms it from a test-case generation tool into a **full-spectrum, enterprise-grade Intelligent QA Platform** that auto-discovers UI elements, maps API contracts, generates executable automation scripts, and closes the loop between requirements, test design, execution, and reporting.

---

## Current State (V1.x) vs Target State (V2.0)

| Capability | V1.x | V2.0 |
|---|---|---|
| Test case sourcing | JIRA Epics only | JIRA + ADO + Linear + Notion |
| UI element knowledge | Manual / image upload | Auto-crawled POM from live app |
| API knowledge | None | OpenAPI/Postman/HAR auto-import |
| Test steps granularity | High-level narrative | Executable steps with exact locators |
| Coverage analysis | Formula + AI blend | Risk-based + AI + execution history |
| Export | CSV/JSON/HTML/Excel | + Playwright, Pytest, Cypress, Gherkin |
| Execution integration | None | GitHub Actions, Jenkins, Azure DevOps |
| Collaboration | Single user | Role-based multi-tenant workspaces |
| Auth | .env credentials | SSO / OAuth2 / SAML |
| Review workflow | Basic CSV review | Inline editor + approval workflow |

---

## V2.0 Feature Pillars

### Pillar 1 — Intelligent UI Element Discovery (Web Crawler)
### Pillar 2 — API Contract Discovery & Test Mapping
### Pillar 3 — AI-Enhanced Test Step Enrichment
### Pillar 4 — Automated Script Generation (Code-Gen)
### Pillar 5 — Enterprise UI / Collaboration Platform
### Pillar 6 — Closed-Loop Execution & Feedback

---

## Pillar 1: Web Element Crawler → Page Object Model

### Problem
Test steps today say "click the Submit button" — but there is no machine-readable reference to what `Submit` means in the actual DOM, so automation engineers must re-discover every element manually.

### Solution: `web_element_crawler.py`

**Flow:**
```
Target URL (or sitemap)
        │
        ▼
Playwright headless browser (JS-rendered SPA support)
  + BeautifulSoup fallback (static HTML)
        │
        ├─► Extract all interactive elements:
        │     buttons, inputs, selects, links, checkboxes, radios,
        │     textareas, modals, alerts, data tables, file uploads
        │
        ├─► Build element inventory:
        │     {locator_id, locator_css, locator_xpath, locator_text,
        │      element_type, page_section, aria_label, placeholder,
        │      is_required, associated_form}
        │
        ├─► AI semantic naming:
        │     GPT maps element → human-readable action name
        │     e.g. "#submit-btn" → "SubmitLoginForm"
        │
        └─► Generate Page Object Model (POM):
              Python (Playwright / Selenium)
              TypeScript (Playwright / Cypress)
              Java (Selenium WebDriver)
```

**Key Modules:**
- `web_element_crawler.py` — Core crawler with Playwright + BS4
- `pom_generator.py` — POM code generation in multiple languages
- `element_test_mapper.py` — Semantic mapping: element ↔ test step

**Configuration:**
```env
# Add to .env
CRAWL_TARGET_URL=https://your-app.com
CRAWL_MAX_DEPTH=3
CRAWL_AUTH_SCRIPT=./auth/login_sequence.json   # optional pre-auth steps
CRAWL_LANGUAGE=python                           # python|typescript|java
CRAWL_EXCLUDE_PATTERNS=/logout,/admin          # comma-separated URL patterns to skip
```

**Output:**
```
output/
  pom/
    LoginPage.py
    DashboardPage.py
    CheckoutPage.py
  element_inventory_<timestamp>.json
  element_map_<timestamp>.html     ← visual element catalog
```

---

## Pillar 2: API Discovery Agent

### Problem
Test cases that cover API behavior today contain no actual endpoint, method, payload schema, or response validations — leaving QA engineers to hand-code all API tests from scratch.

### Solution: `api_discovery_agent.py`

**Supported Input Formats:**
| Format | Import Method |
|---|---|
| OpenAPI / Swagger 3.x | URL or file upload (JSON/YAML) |
| Postman Collection v2.1 | File upload (JSON) |
| HAR archive | Browser export (Chrome DevTools / Charles Proxy) |
| GraphQL schema | Introspection endpoint or SDL file |

**Flow:**
```
API Source (OpenAPI / Postman / HAR / GraphQL)
        │
        ▼
api_discovery_agent.py
        │
        ├─► Parse all endpoints:
        │     {method, path, summary, tags, parameters,
        │      request_body_schema, response_schemas,
        │      auth_required, rate_limit_headers}
        │
        ├─► AI semantic tagging:
        │     Map each endpoint to JIRA user story AC keywords
        │     e.g. POST /auth/login ↔ "User can log in with valid credentials"
        │
        ├─► Build API Test Cases:
        │     - Happy path (200/201/204)
        │     - Validation errors (400/422)
        │     - Auth failures (401/403)
        │     - Not found (404)
        │     - Rate limiting (429)
        │     - Contract validation (schema drift detection)
        │
        ├─► Generate request/response fixtures from schemas
        │     → Faker-powered realistic test data
        │
        └─► Export:
              pytest + requests test scripts
              Postman collection with assertions
              Newman CLI config
              k6 load test script (skeleton)
```

**Configuration:**
```env
# Add to .env
API_SPEC_URL=https://your-api.com/openapi.json
API_BASE_URL=https://your-api.com
API_AUTH_TYPE=bearer                       # bearer|basic|oauth2|apikey
API_AUTH_TOKEN=${JIRA_API_TOKEN}           # reuse existing token
POSTMAN_COLLECTION_PATH=./api/collection.json
```

**Output:**
```
output/
  api/
    api_inventory_<timestamp>.json      ← all discovered endpoints
    api_test_cases_<timestamp>.csv      ← formatted for Zephyr import
    tests_api_<epic_key>.py             ← runnable pytest suite
    postman_with_assertions.json        ← enriched Postman collection
    api_coverage_map_<timestamp>.html   ← endpoint ↔ story matrix
```

---

## Pillar 3: AI-Enhanced Test Step Enrichment

### Problem
current test steps are narrative-level (e.g., _"Navigate to login page and enter credentials"_). For automation, QA engineers need step-level precision with:
- Exact URLs
- Exact element locators (CSS / XPath / ARIA)
- Exact API endpoints and expected response codes
- Exact test data values

### Solution: `test_step_enhancer.py`

**Flow:**
```
Generated Test Cases (V1.x output)
  + Element Inventory (from Pillar 1)
  + API Inventory (from Pillar 2)
        │
        ▼
test_step_enhancer.py
        │
        ├─► AI enrichment per test step:
        │     "Navigate to login" → 
        │        Navigate to: https://app.com/login
        │        Element: LoginPage.usernameField (css: #email)
        │        Element: LoginPage.passwordField (css: #password)
        │        Element: LoginPage.submitButton  (css: [data-testid="login-submit"])
        │
        ├─► API step enrichment:
        │     "Verify login API called" →
        │        POST https://api.com/auth/login
        │        Body: {"email": "{{username}}", "password": "{{password}}"}
        │        Assert: status=200, body.token exists
        │
        ├─► Test data variables:
        │     Parameterize all literals → data-driven table
        │        {{valid_email}}, {{invalid_password}}, {{admin_role}}
        │
        └─► Combined output per test case:
              Step-level: action + element + data + assertion
              Ready for: Playwright / Cypress / Selenium / Postman
```

---

## Pillar 4: Automated Test Script Generation (Code-Gen)

### New Module: `script_generator.py`

**Supported Target Frameworks:**
| Framework | Language | Output |
|---|---|---|
| Playwright | Python | pytest + playwright fixtures |
| Playwright | TypeScript | @playwright/test spec files |
| Cypress | TypeScript | cypress/e2e spec files |
| Selenium | Python | pytest + selenium + POM |
| requests / httpx | Python | API test suite with pytest |
| Gherkin / Cucumber | Python + BDD | .feature files + step definitions |
| k6 | JavaScript | Load test scripts |

**Generation Strategy:**
1. Parse enriched test cases (Pillar 3 output)
2. Map each step type → framework-specific code template
3. AI fills in edge cases and assertions
4. Output runnable (but review-intended) test files

**Example Output (Playwright Python):**
```python
# Auto-generated by Q2A with AI v2.0
# Test Case: TC-001 — Successful Login with Valid Credentials

import pytest
from playwright.sync_api import Page, expect

def test_tc_001_successful_login(page: Page):
    """Generated from SCRUM-42 AC: User can log in with valid credentials"""
    # Step 1: Navigate to login page
    page.goto("https://your-app.com/login")
    
    # Step 2: Enter valid credentials
    page.locator("#email").fill("qa_user@company.com")
    page.locator("#password").fill("ValidPass@123")
    
    # Step 3: Submit login form
    page.locator('[data-testid="login-submit"]').click()
    
    # Step 4: Verify redirect to dashboard
    expect(page).to_have_url("https://your-app.com/dashboard")
    expect(page.locator(".welcome-banner")).to_be_visible()
```

---

## Pillar 5: Enterprise UI Modernization

### Current: Streamlit (functional, single-user, limited collaboration)

### V2.0 Architecture Options

**Option A — Enhanced Streamlit (low effort, 4–6 weeks)**
- Migrate to multi-page Streamlit app with `st.navigation()`
- Add `streamlit-aggrid` for professional data tables
- Add custom React-based components via `streamlit-components`
- Add `streamlit-authenticator` for user login
- Use `st.fragment` for partial page refreshes

**Option B — FastAPI + React (high fidelity, 8–12 weeks)**
```
Frontend: React 18 + TypeScript + Shadcn/UI + TanStack Query
Backend:  FastAPI + SQLAlchemy + Alembic + Celery (task queue)
DB:       PostgreSQL (replaces SQLite)
Auth:     Auth0 / Keycloak (SSO, SAML, OAuth2)
Realtime: WebSocket progress streaming
Cache:    Redis
Deploy:   Docker Compose → Kubernetes
```

### Recommended UI Features (Both Options)

**Dashboard Layout:**
```
┌─────────────────────────────────────────────────────┐
│  Q2A Enterprise  │ Projects ▾ │ Team ▾ │ 🔔 │ 👤 │
├──────────┬──────────────────────────────────────────┤
│          │  📊 Coverage Overview (live metrics)      │
│ Sidebar  │  ┌──────┐ ┌──────┐ ┌──────┐ ┌──────┐   │
│          │  │ 87%  │ │ 142  │ │  23  │ │  4   │   │
│ Projects │  │ Cov. │ │ TCs  │ │ ACs  │ │ Gaps │   │
│          │  └──────┘ └──────┘ └──────┘ └──────┘   │
│ Epics    ├──────────────────────────────────────────┤
│          │  [Generate] [Review] [Elements] [APIs]   │
│ Settings │  ══════════════════════════════════════  │
│          │  Test Cases  │  Coverage  │  Automation  │
└──────────┴──────────────────────────────────────────┘
```

**New UI Tabs/Pages:**
1. **Generate** — current functionality + image multi-upload + batch epic processing
2. **Review** — inline edit/approve/reject with comment threads (replaces CSV download)
3. **Elements** — URL input → crawled element catalog with visual map
4. **APIs** — import spec → endpoint inventory → mapped test cases
5. **Automate** — select test cases → choose framework → download generated scripts
6. **Coverage** — existing coverage + risk matrix + execution feedback loop
7. **Settings** — JIRA/Zephyr/API connections, team management, notification rules

**Role-Based Views:**
| Role | Access |
|---|---|
| QA Engineer | Generate, Review, Download |
| QA Architect | All + Settings + Analytics |
| QA Manager | Coverage, Reports, Team Dashboard |
| Product Owner | Read-only Coverage, Requirement gaps |
| DevOps | CI/CD integrations, Webhooks |

---

## Pillar 6: Closed-Loop Execution Feedback

### New Module: `execution_feedback_agent.py`

**Flow:**
```
CI/CD run (Playwright / pytest / Cypress results)
        │
        ▼ (JUnit XML / JSON results)
execution_feedback_agent.py
        │
        ├─► Import pass/fail results per test case ID
        │
        ├─► Update Zephyr test cycle results via API
        │
        ├─► Recalculate coverage (execution-verified vs design-only)
        │
        ├─► Identify:
        │     - Flaky tests (pass/fail oscillation)
        │     - Consistently failing TCs (potential bugs)
        │     - Never-run TCs (automation gaps)
        │
        └─► Generate feedback report:
              - "AC #3 has zero passing tests → coverage gap"
              - "TC-017 fails in 4/5 runs → file Jira bug automatically"
```

---

## V2.0 Implementation Phases

### Phase 1 — Foundation (Weeks 1–4)
- [ ] `web_element_crawler.py` — basic crawler (BS4 + Playwright)
- [ ] `api_discovery_agent.py` — OpenAPI + Postman import
- [ ] `test_step_enhancer.py` — AI step enrichment engine
- [ ] Update `requirements.txt` with new deps
- [ ] Add **Elements** and **APIs** tabs to `app.py`

### Phase 2 — Code Generation (Weeks 5–8)
- [ ] `pom_generator.py` — multi-language POM output
- [ ] `script_generator.py` — Playwright Python + Gherkin output
- [ ] Add **Automate** tab to `app.py`
- [ ] CI/CD export (GitHub Actions YAML scaffold)

### Phase 3 — Enterprise UI (Weeks 9–14)
- [ ] Multi-page Streamlit refactor OR FastAPI + React migration
- [ ] Review workflow (inline edit → approve → push to Zephyr)
- [ ] `streamlit-authenticator` user login OR Auth0 integration
- [ ] PostgreSQL migration from SQLite
- [ ] Team workspaces, project isolation

### Phase 4 — Closed Loop (Weeks 15–18)
- [ ] `execution_feedback_agent.py` — JUnit XML import
- [ ] Zephyr test cycle result push
- [ ] Flaky test detection
- [ ] Auto-Jira bug filing for consistently failing TCs

### Phase 5 — Enterprise Hardening (Weeks 19–24)
- [ ] SSO / SAML via Keycloak
- [ ] Audit log (all generation + approval events)
- [ ] Webhook triggers (JIRA issue create → auto-generate TCs)
- [ ] Multi-tenant workspace isolation
- [ ] Kubernetes Helm chart + Docker Compose
- [ ] Rate limiting + API quotas (protect OpenAI costs)

---

## New .env Configuration (V2.0)

```env
# === EXISTING (V1.x) ===
JIRA_BASE_URL=
JIRA_USER_EMAIL=
JIRA_API_TOKEN=
ZEPHYR_BASE_URL=
ZEPHYR_API_TOKEN=
OPENAI_API_KEY=
OPENAI_MODEL=gpt-4o
OPENAI_VISION_MODEL=gpt-4o

# === NEW (V2.0) ===

# --- Web Crawler ---
CRAWL_TARGET_URL=https://your-app.com
CRAWL_MAX_DEPTH=3
CRAWL_REQUIRES_AUTH=false
CRAWL_LOGIN_URL=https://your-app.com/login
CRAWL_LOGIN_USERNAME=
CRAWL_LOGIN_PASSWORD=
CRAWL_EXCLUDE_PATHS=/logout,/admin,/swagger
CRAWL_LANGUAGE=python                       # python | typescript | java
CRAWL_SCREENSHOT_ELEMENTS=true             # capture element screenshots

# --- API Discovery ---
API_SPEC_URL=https://your-api.com/openapi.json
API_SPEC_FILE_PATH=./api/openapi.yaml       # alternative: local file
POSTMAN_COLLECTION_PATH=./api/collection.json
HAR_FILE_PATH=./api/traffic.har
API_BASE_URL=https://api.your-app.com
API_AUTH_TYPE=bearer                        # bearer | basic | apikey | oauth2
API_AUTH_TOKEN=

# --- Code Generation ---
CODEGEN_FRAMEWORK=playwright-python         # playwright-python | playwright-ts | cypress | selenium-python | gherkin
CODEGEN_OUTPUT_DIR=./output/scripts/
CODEGEN_BASE_URL=https://your-app.com
CODEGEN_INCLUDE_FIXTURES=true

# --- Execution Feedback ---
RESULTS_IMPORT_FORMAT=junit                 # junit | json | allure
RESULTS_FILE_PATH=./results/test-results.xml
ZEPHYR_CYCLE_KEY=                           # Zephyr cycle to push results to

# --- Enterprise Auth (Phase 3+) ---
AUTH_PROVIDER=none                          # none | streamlit-auth | auth0 | keycloak
AUTH0_DOMAIN=
AUTH0_CLIENT_ID=
AUTH0_CLIENT_SECRET=

# --- Database (Phase 3+) ---
DATABASE_URL=sqlite:///./output/q2a.db    # sqlite (default) or postgresql://...

# --- Notifications ---
SLACK_WEBHOOK_URL=
TEAMS_WEBHOOK_URL=
EMAIL_SMTP_HOST=
EMAIL_SMTP_PORT=587
EMAIL_FROM=
```

---

## New Dependencies (requirements.txt additions)

```
# Web Crawling & Element Discovery
playwright>=1.44.0
beautifulsoup4>=4.12.0
lxml>=5.2.0
cssselect>=1.2.0

# API Discovery
pyyaml>=6.0.1
jsonschema>=4.22.0
openapi-spec-validator>=0.7.1
faker>=25.0.0              # realistic test data generation

# Code Generation
jinja2>=3.1.4              # templating for script generation

# Advanced UI
streamlit-aggrid>=0.3.4
streamlit-authenticator>=0.3.2
streamlit-extras>=0.4.2

# Enterprise (Phase 3+)
fastapi>=0.111.0           # if migrating to FastAPI backend
sqlalchemy>=2.0.30
alembic>=1.13.1
celery>=5.4.0
redis>=5.0.4
python-jose>=3.3.0         # JWT

# Execution Feedback
junitparser>=3.1.3          # JUnit XML parsing
allure-python-commons>=2.13.5
```

---

## Success Metrics (V2.0 KPIs)

| KPI | V1.x Baseline | V2.0 Target |
|---|---|---|
| Time from epic to runnable test | Manual: 3–5 days | Automated: < 30 min |
| Element locator accuracy | N/A | > 90% correct first-pass |
| API coverage mapping accuracy | N/A | > 85% AC↔endpoint match |
| Test script pass rate (no code changes needed) | N/A | > 70% run without edits |
| Test case coverage completeness | ~75% (current sample) | > 93% |
| QA review time per TC | ~15 min | < 3 min (inline UI) |
| Supported QA frameworks | 0 (export only) | 5+ (Playwright, Cypress, Selenium, pytest, Gherkin) |

---

## Competitive Positioning

| Product | AI Gen | Web Elements | API Auto | Code Gen | Zephyr Native |
|---|---|---|---|---|---|
| **Q2A V2.0 (this)** | ✅ GPT-4o | ✅ Crawler | ✅ OpenAPI | ✅ Multi-fw | ✅ |
| Testim | ✅ | ✅ | ❌ | ❌ | ❌ |
| Mabl | ✅ | ✅ | Partial | ❌ | ❌ |
| Functionize | ✅ | ✅ | ❌ | ❌ | ❌ |
| Katalon | ❌ | Manual | Partial | ✅ | Partial |
| Tricentis Tosca | ❌ | Manual | ✅ | ✅ | ✅ |

**Unique differentiator**: The only platform that starts from **JIRA requirements** and ends with **Zephyr-linked, automation-ready test scripts** with AI-discovered UI elements and API contracts — purpose-built for JIRA + Zephyr Enterprise shops.

---

_Document authored: April 2026 — Q2A with AI V2.0 Enterprise Planning_
