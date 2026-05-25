# Q2A with AI — V2.0 Implementation Status
**Last Updated:** April 8, 2026 — Anti-hallucination prompts + Cost dashboard + OWASP hardening  
**Session:** Phase 3 at 95%, Phase 4 at 100%, Phase 5 at 55%

---

## Quick Summary

| Phase | Name | Status | Progress |
|---|---|---|---|
| Phase 0 | V1.x Baseline | ✅ Complete | 100% |
| Phase 1 | Foundation Modules | ✅ Complete | 100% |
| Phase 2 | Code Generation | ✅ Complete | 100% |
| Phase 3 | Enterprise UI | 🟡 In Progress | 95% |
| Phase 4 | Closed-Loop Execution | ✅ Complete | 100% |
| Phase 5 | Enterprise Hardening | 🟡 In Progress | 55% |

---

## Phase 0 — V1.x Baseline (✅ Complete)

Everything that existed before the V2.0 session. **Do not modify these unless fixing bugs.**

| Item | File | Status |
|---|---|---|
| JIRA Epic → Stories extractor | `epic_story_extractor.py` | ✅ Done |
| AI test case generator (GPT-4o + Vision) | `zephyr_testcase_generator.py` | ✅ Done |
| Formula-based coverage analyzer | `coverage_analyzer.py` | ✅ Done |
| Hybrid AI+formula coverage analyzer | `hybrid_coverage_analyzer.py` | ✅ Done |
| CLI orchestration agent | `zephyr_agent_epic_to_tc_reviewable.py` | ✅ Done |
| Streamlit web app (5-tab UI) | `app.py` (original 5 tabs) | ✅ Done |
| JIRA connection tooling | `jira_connection_diagnostic.py`, `jira_epic_discovery.py` | ✅ Done |
| Zephyr connection tooling | `zephyr_connection_test.py`, `zephyr_credential_verifier.py` | ✅ Done |
| SQLite idempotency mapping | inside `zephyr_agent_epic_to_tc_reviewable.py` | ✅ Done |

---

## Phase 1 — Foundation Modules (🟡 In Progress — 70%)

**Goal:** Core intelligence engines for UI element discovery, API contract discovery, and test step enrichment.

### ✅ Completed This Session

| Item | File | Notes |
|---|---|---|
| Web element crawler (BS4 + Playwright) | `web_element_crawler.py` | Multi-page, depth-controlled, optional pre-auth |
| AI semantic naming for elements | inside `web_element_crawler.py` | GPT batch naming with rule-based fallback |
| POM generator (Python + TypeScript) | inside `web_element_crawler.py` | `generate_pom_files()` |
| HTML element catalog output | inside `web_element_crawler.py` | `generate_element_catalog_html()` |
| OpenAPI / Swagger 3.x parser | `api_discovery_agent.py` — `OpenAPIParser` | URL + file, JSON + YAML |
| Postman Collection v2.1 parser | `api_discovery_agent.py` — `PostmanParser` | Nested folders supported |
| HAR archive parser | `api_discovery_agent.py` — `HARParser` | Filters static assets |
| Faker-based test data generation | inside `api_discovery_agent.py` | Schema → realistic values |
| API test case generator | inside `api_discovery_agent.py` | Happy path + auth failure + validation |
| pytest script generator | inside `api_discovery_agent.py` | `generate_pytest_script()` |
| HTML API coverage map | inside `api_discovery_agent.py` | Endpoint ↔ story matrix |
| Test step keyword classifier | `test_step_enhancer.py` | navigate / click / fill / assert / api_call |
| Element-to-step keyword matcher | `test_step_enhancer.py` — `find_best_element()` | Score-based matching |
| API endpoint-to-step matcher | `test_step_enhancer.py` — `find_best_endpoint()` | Score-based matching |
| Data variable extractor | `test_step_enhancer.py` — `extract_data_variables()` | 10+ common patterns |
| Playwright Python snippet builder | `test_step_enhancer.py` — `_playwright_py_snippet()` | Per-step codegen |
| Playwright TypeScript snippet builder | `test_step_enhancer.py` — `_playwright_ts_snippet()` | Per-step codegen |
| Gherkin BDD scenario generator | `test_step_enhancer.py` — `generate_gherkin_scenario()` | Given/When/Then |
| Enterprise roadmap document | `ENTERPRISE_V2_ROADMAP.md` | Full architectural blueprint |
| Updated requirements.txt | `requirements.txt` | + playwright, bs4, lxml, pyyaml, faker, jsonschema, jinja2 |
| V2 tabs added to Streamlit app | `app.py` — tabs 6/7/8 | Elements, APIs, Automate |
| V2 sidebar controls | `app.py` — sidebar | Crawler + API discovery inputs |

### ⬜ Pending (Phase 1 Remainder)

| Item | File to Create/Edit | Details | Priority |
|---|---|---|---|
| Java POM generator | `web_element_crawler.py` — add `language="java"` branch | Selenium WebDriver / JUnit style | Medium |
| GraphQL schema import | `api_discovery_agent.py` — add `GraphQLParser` class | Introspection endpoint + SDL file | Medium |
| Playwright browser install check | `web_element_crawler.py` | Auto-run `playwright install chromium` if first use | Low |
| Crawl auth — cookie/session support | `web_element_crawler.py` — `_playwright_login()` | Beyond username/password — token injection | Medium |
| AI step enrichment (ambiguous steps) | `test_step_enhancer.py` — `_enrich_step()` | Call GPT for steps that score below threshold | High |
| Cypress TypeScript codegen | `test_step_enhancer.py` | Add `_cypress_ts_snippet()` | Medium |
| Selenium Python codegen | `test_step_enhancer.py` | Add `_selenium_py_snippet()` | Medium |
| Unit tests for all three new modules | `tests/` directory | pytest coverage for crawler/api/enhancer | High | ✅ Done (219 pass) |

---

## Phase 2 — Standalone Code Generator (✅ Complete)

**Goal:** Dedicated `script_generator.py` module that takes enriched test cases and produces full, runnable test suites.

| Item | File | Status |
|---|---|---|
| Full Playwright Python test file generator | `script_generator.py` | ✅ Done |
| Full Playwright TypeScript generator | `script_generator.py` | ✅ Done |
| Gherkin + step definitions generator | `script_generator.py` | ✅ Done |
| Cypress TypeScript suite generator | `script_generator.py` | ✅ Done |
| Selenium Python suite generator | `script_generator.py` | ✅ Done |
| k6 load test skeleton generator | `script_generator.py` + `templates/k6_load_test.j2` | ✅ Done |
| GitHub Actions CI/CD YAML scaffold | `script_generator.py` | ✅ Done |
| conftest.py generator | `script_generator.py` | ✅ Done |
| Jinja2 templates for each framework (11 total) | `templates/` directory | ✅ Done |
| Automate tab wired to script_generator (Tab 8) | `app.py` tab 8 | ✅ Done |

---

## Phase 3 — Enterprise UI (🟡 In Progress — 80%)

**Goal:** Upgrade from single-user Streamlit to a role-aware, collaborative platform.

### Option A — Enhanced Streamlit (In Progress)

| Item | File | Status |
|---|---|---|
| Inline test case editor | `app.py` Tab 2 | ✅ Done — edit/approve/reject per TC |
| Bulk actions (Approve All, Reject All, Reset) | `app.py` Tab 2 | ✅ Done |
| Filter/sort by status, priority, story | `app.py` Tab 2 | ✅ Done |
| Export approved TCs as CSV | `app.py` Tab 2 | ✅ Done |
| **Settings & Integrations UI** | `app.py` Tab 10 + `settings_manager.py` | ✅ Done |
| **Settings persistence** (`.q2a_settings.json`) | `settings_manager.py` | ✅ Done |
| **JIRA connection test** in Settings | `app.py` Tab 10 | ✅ Done |
| **Zephyr connection test** in Settings | `app.py` Tab 10 | ✅ Done |
| **OpenAI connection test** in Settings | `app.py` Tab 10 | ✅ Done |
| **Confluence connection test** in Settings | `app.py` Tab 10 | ✅ Done |
| **Confluence page browser & requirements import** | `app.py` Tab 10 + `confluence_agent.py` | ✅ Done |
| Settings-aware sidebar (credential warnings) | `app.py` sidebar | ✅ Done |
| Multi-page app refactor | `pages/` directory | ⬜ Not Started |
| `streamlit-authenticator` login | `app.py` + `auth_config.yaml` | ✅ Done |
| `streamlit-aggrid` data tables | All table displays | ⬜ Not Started |
| Role-based tab visibility | `app.py` — Settings tab admin-only | ✅ Done |
| Project workspaces | SQLite schema update | ⬜ Not Started |
| Notification hooks | `notification_agent.py` | ⬜ Not Started |

### Confluence Integration (Phase 3.5 — Optional)

| Item | File | Status |
|---|---|---|
| Confluence REST API client | `confluence_agent.py` — `ConfluenceAgent` | ✅ Done |
| Connection test | `confluence_agent.py` — `test_connection()` | ✅ Done |
| Space listing | `confluence_agent.py` — `get_spaces()` | ✅ Done |
| Page search & listing | `confluence_agent.py` — `search_pages()`, `get_pages_in_space()` | ✅ Done |
| Page content fetch | `confluence_agent.py` — `get_page()` | ✅ Done |
| Requirements extraction (table / heading / bullet) | `confluence_agent.py` — `extract_requirements()` | ✅ Done |
| Requirements import to session state | `app.py` Tab 10 Browse expander | ✅ Done |
| Confluence → TC generation pipeline | `zephyr_testcase_generator.py` — `process_confluence_requirements()` + `create_confluence_requirement_prompt()` | ✅ Done |
| Confluence / JIRA / Both source selector | `app.py` sidebar — `req_source` radio | ✅ Done |
| JIRA+Confluence combined generation | `zephyr_testcase_generator.py` — `extra_stories` param | ✅ Done |

---

## Phase 4 — Closed-Loop Execution Feedback (✅ Complete — 100%)

**Goal:** Import test execution results, update Zephyr, detect flaky tests, auto-file bugs.

| Item | File | Status |
|---|---|---|
| JUnit XML result parser | `execution_feedback_agent.py` — `JUnitXMLParser` | ✅ Done |
| Allure JSON result parser | `execution_feedback_agent.py` — `AllureJSONParser` | ✅ Done |
| Playwright JSON result parser | `execution_feedback_agent.py` — `PlaywrightJSONParser` | ✅ Done |
| Format auto-detection | `execution_feedback_agent.py` — `detect_format()` | ✅ Done |
| Execution history (SQLite) | `execution_feedback_agent.py` — `_HistoryDB` | ✅ Done |
| Flaky test detector | `execution_feedback_agent.py` — `detect_flaky()` | ✅ Done |
| TC result matching | `execution_feedback_agent.py` — `match_to_test_cases()` | ✅ Done |
| Coverage recalculation (execution-verified) | `execution_feedback_agent.py` — `calculate_verified_coverage()` | ✅ Done |
| Zephyr test cycle result push | `execution_feedback_agent.py` — `push_to_zephyr()` | ✅ Done |
| Auto-Jira bug filing | `execution_feedback_agent.py` — `_auto_file_bugs()` | ✅ Done |
| Execution feedback tab in UI | `app.py` Tab 9 | ✅ Done |
| JIRA webhook → auto-generate | `webhook_server.py` (FastAPI sidecar) | ✅ Done |

### Option B — FastAPI + React (Future / longer term)

| Item | Details | Priority |
|---|---|---|
| FastAPI backend (`backend/`) | Endpoints for generate, crawl, discover, enhance | Future |
| React + Shadcn/UI frontend (`frontend/`) | TanStack Query, TypeScript | Future |
| PostgreSQL migration | Replace SQLite with Alembic-managed schema | Future |
| Celery + Redis task queue | Background generation jobs | Future |
| Auth0 / Keycloak SSO | SAML / OAuth2 / OIDC | Future |

---

## Phase 5 — Enterprise Hardening (🟡 In Progress — 25%)

**Goal:** Production-grade deployment, security, observability.

| Item | Details | Status |
|---|---|---|
| Docker Compose stack | `Dockerfile` + `docker-compose.yml` (app + webhook) | ✅ Done |
| Audit logging | `audit_logger.py` — SQLite + JSON Lines dual-write | ✅ Done |
| `.gitignore` | Created — excludes secrets, venv, output, audit DB | ✅ Done |
| Rate limiting on OpenAI calls | Token budget per generation session (env: `TOKEN_BUDGET_PER_SESSION`) | ✅ Done |
| Multi-tenant workspace isolation | Output dirs + DB rows scoped to workspace ID | ⬜ Not Started |
| API key management UI | Already done via Settings tab | ✅ Done |
| Kubernetes Helm chart | `helm/q2a/` chart | ⬜ Not Started |
| SSO via Keycloak | SAML 2.0 / OIDC integration | ⬜ Not Started |
| Cost dashboard | Token usage tracking + estimated cost (Generate tab + Settings) | ✅ Done |
| Dependency security scan | `pip-audit` in CI | ⬜ Not Started |
| OWASP Top-10 review | Path traversal fix, CQL injection fix, SSRF URL validation | ✅ Done |
| Anti-hallucination prompts | UI/API/Integration test type prompts with strict rules | ✅ Done |
| Test type selector (UI/API/Integration) | Sidebar multiselect → dispatches to typed prompts | ✅ Done |
| Dynamic dashboard metrics | Counts adapt to actual test types (no hardcoded Pos/Neg/E2E) | ✅ Done |

---

## Continuation Notes — Start Here Next Session

### Context to re-establish
1. Read `ENTERPRISE_V2_ROADMAP.md` for the full architectural vision.
2. All core modules are functional — `web_element_crawler`, `api_discovery_agent`, `test_step_enhancer`, `script_generator`, `execution_feedback_agent`, `confluence_agent`, `settings_manager`, `webhook_server`, `audit_logger`.
3. `app.py` has **10 tabs** (Settings visible to admin role only): Generate → Review → Coverage → HTML → Downloads → Elements → APIs → Step Mapping → Execution Feedback → **⚙️ Settings**.
4. Authentication via `streamlit-authenticator` — config in `auth_config.yaml`, cookie-based session.  Admin role sees Settings tab; user role does not.
5. `confluence_agent.py` — Confluence REST API: connect, list spaces, browse/search pages, extract requirements.
6. Sidebar has **Requirements source** selector: JIRA Epic / Confluence Only / Both.
7. `webhook_server.py` — FastAPI sidecar on port 8000.  `/webhook/jira` accepts JIRA webhooks, auto-triggers TC generation.
8. `audit_logger.py` — All generation + approval events logged to `.q2a_audit.db` (SQLite) + `audit.log` (JSON Lines).
9. `Dockerfile` + `docker-compose.yml` — two-container stack: `q2a-app` (8501) + `q2a-webhook` (8000).

### Recommended next steps (in order)

**Phase 3 remaining:**
1. **Multi-page refactor** — `pages/` directory for cleaner routing.
2. **`streamlit-aggrid`** — Interactive data tables for test case review.

**Phase 5 remaining:**
1. Rate limiting on OpenAI calls (token budget per user/project).
2. Multi-tenant workspace isolation.
3. Kubernetes Helm chart.
4. SSO via Keycloak (SAML/OIDC).
5. Cost dashboard for OpenAI token spend.
6. `pip-audit` dependency security scan.
7. OWASP Top-10 input sanitisation review.

---

## Environment & Run Commands

```bash
# Activate venv (Windows)
.\.venv\Scripts\Activate.ps1

# Start the app
streamlit run app.py

# Install Playwright browsers (one-time, needed for JS-rendered crawling)
playwright install chromium

# Install any missing V2 deps
pip install -r requirements.txt

# Run API discovery standalone
python api_discovery_agent.py     # uses .env: API_SPEC_URL

# Run web crawler standalone
python web_element_crawler.py     # uses .env: CRAWL_TARGET_URL

# Run test step enhancer standalone
python test_step_enhancer.py <test_cases.json> [element_inventory.json] [api_inventory.json]
```

---

## File Map (V2.0 State)

```
TestcaseCreation/
├── app.py                          ✅ Updated — 10 tabs + auth gate + audit logging
├── requirements.txt                ✅ Updated — V2 deps + streamlit-authenticator
├── .gitignore                      ✅ Phase 5 — excludes secrets, venv, output
│
├── web_element_crawler.py          ✅ Phase 1 — UI element crawler + POM generator
├── api_discovery_agent.py          ✅ Phase 1 — API discovery (OpenAPI/Postman/HAR)
├── test_step_enhancer.py           ✅ Phase 1 — Step enrichment + Playwright + Gherkin
├── script_generator.py             ✅ Phase 2 — Full suite generator (7 frameworks)
├── execution_feedback_agent.py     ✅ Phase 4 — JUnit/Allure/Playwright result parser
├── settings_manager.py             ✅ Phase 3 — Credential persistence (.q2a_settings.json)
├── confluence_agent.py             ✅ Phase 3 — Confluence REST API + requirements extractor
├── webhook_server.py               ✅ Phase 4 — FastAPI JIRA webhook → auto-generate
├── audit_logger.py                 ✅ Phase 5 — SQLite + JSON Lines audit trail
├── auth_config.yaml                ⚠️  SENSITIVE — default users (admin/demo), change in prod
│
├── .q2a_settings.json              ⚠️  GENERATED — never commit; in .gitignore
├── .q2a_audit.db                   ⚠️  GENERATED — audit SQLite DB; in .gitignore
│
├── Dockerfile                      ✅ Phase 5 — Python 3.11-slim + Playwright
├── docker-compose.yml              ✅ Phase 5 — app (8501) + webhook (8000)
│
├── templates/                      ✅ Phase 2 — Jinja2 templates (11 files)
│   ├── playwright_python.j2
│   ├── playwright_python_conftest.j2
│   ├── playwright_typescript.j2
│   ├── gherkin_feature.j2
│   ├── pytest_bdd_steps.j2
│   ├── cypress_typescript.j2
│   ├── cypress_commands.j2
│   ├── selenium_python.j2
│   ├── selenium_conftest.j2
│   ├── github_actions.j2
│   └── k6_load_test.j2
│
├── ENTERPRISE_V2_ROADMAP.md        ✅ Full architectural blueprint
├── IMPLEMENTATION_STATUS.md        ✅ This file (updated)
│
├── zephyr_testcase_generator.py    ✅ V1.x — unchanged
├── coverage_analyzer.py            ✅ V1.x — unchanged
├── hybrid_coverage_analyzer.py     ✅ V1.x — unchanged
├── zephyr_agent_epic_to_tc_reviewable.py  ✅ V1.x — unchanged
├── epic_story_extractor.py         ✅ V1.x — unchanged
│
├── script_generator.py             ⬜ TODO — Phase 2
├── execution_feedback_agent.py     ⬜ TODO — Phase 4
├── notification_agent.py           ⬜ TODO — Phase 3
│
├── tests/                          ⬜ TODO — Phase 1 completion
│   ├── test_web_element_crawler.py
│   ├── test_api_discovery_agent.py
│   └── test_test_step_enhancer.py
│
└── templates/                      ⬜ TODO — Phase 2
    ├── playwright_python.j2
    ├── playwright_typescript.j2
    ├── cypress_typescript.j2
    ├── selenium_python.j2
    └── gherkin_feature.j2
```
