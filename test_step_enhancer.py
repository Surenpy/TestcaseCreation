"""
test_step_enhancer.py — Q2A with AI V2.0
=========================================
Enriches generated test cases (V1.x output) with:
  1. Exact UI element locators from WebElementCrawler inventory
  2. Exact API endpoints + request/response details from APIDiscoveryAgent inventory
  3. Parameterized test data variables (data-driven)
  4. Structured step objects ready for Playwright / Cypress / Selenium codegen

The enricher uses:
  - Keyword + semantic matching to link test steps to elements/endpoints
  - GPT-4o for ambiguous mappings and natural language step parsing
  - Rule-based fallback for offline / no-API-key mode

Input:
  - test_cases: list of ZephyrTestCase dicts (from zephyr_testcase_generator.py output)
  - element_inventory: output JSON from web_element_crawler.py
  - api_inventory: output JSON from api_discovery_agent.py

Output:
  - Enhanced test cases (JSON) with enriched steps
  - Playwright Python scripts per test case
  - Gherkin .feature files (optional)
"""

import os
import re
import json
import logging
from dataclasses import dataclass, field, asdict
from typing import Any, Optional
from datetime import datetime, timezone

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
class StepAction:
    """A single atomic test step with full enrichment."""
    step_number: int
    original_text: str          # Original narrative step text
    action_type: str            # navigate | click | fill | select | assert | api_call | wait | verify

    # UI enrichment
    ui_element_id: str          # from element inventory
    ui_semantic_name: str       # e.g. "SubmitLoginForm"
    ui_css_selector: str        # e.g. '[data-testid="login-submit"]'
    ui_xpath: str
    ui_page_name: str           # e.g. "LoginPage"
    ui_target_url: str          # page URL where the action occurs

    # API enrichment
    api_endpoint_id: str        # from API inventory
    api_method: str             # GET POST PUT etc.
    api_path: str               # /api/v1/auth/login
    api_base_url: str
    api_request_body: dict
    api_expected_status: int

    # Data enrichment
    data_variable: str          # e.g. "{{valid_email}}"
    data_value: str             # e.g. "qa_user@company.com"
    data_type: str              # literal | variable | faker

    # Assertion
    assertion_type: str         # url_contains | element_visible | text_equals | status_code | json_field
    assertion_expected: str

    # Codegen
    playwright_python: str      # ready-to-paste Playwright Python line
    playwright_typescript: str  # ready-to-paste Playwright TS line
    cypress_typescript: str = ""   # ready-to-paste Cypress TypeScript line
    selenium_python: str = ""      # ready-to-paste Selenium Python line

    # AI enrichment metadata
    ai_matched: bool = False        # True if AI was used to find this match
    ai_confidence: float = 0.0      # AI-returned confidence (0.0–1.0)

    # Per-step expected result
    expected_result: str = ""       # Individual step expected result


@dataclass
class EnrichedTestCase:
    """A test case with all steps fully enriched."""
    tc_id: str
    tc_title: str
    description: str
    priority: str
    test_type: str
    tags: list[str]
    source_story_key: str
    steps: list[StepAction] = field(default_factory=list)
    test_data_table: dict = field(default_factory=dict)  # variable → default value
    playwright_script: str = ""
    gherkin_scenario: str = ""


# ---------------------------------------------------------------------------
# Step keyword classification
# ---------------------------------------------------------------------------

NAVIGATE_KEYWORDS = re.compile(
    r"\b(navigate|go to|open|visit|load|access|launch|browse to|url)\b", re.I
)
CLICK_KEYWORDS = re.compile(
    r"\b(click|press|tap|select|choose|submit|hit|push|activate|toggle)\b", re.I
)
FILL_KEYWORDS = re.compile(
    r"\b(enter|type|input|fill|write|set|provide|supply|insert)\b", re.I
)
VERIFY_KEYWORDS = re.compile(
    r"\b(verify|assert|check|confirm|validate|ensure|expect|should|see|view|display)\b", re.I
)
API_KEYWORDS = re.compile(
    r"\b(api|request|response|endpoint|call|send|post|get|put|delete|patch|rest|http)\b", re.I
)
WAIT_KEYWORDS = re.compile(
    r"\b(wait|pause|loading|spinner|delay|until)\b", re.I
)


def _classify_action(step_text: str) -> str:
    """Classify a step's primary action type based on keywords."""
    if NAVIGATE_KEYWORDS.search(step_text):
        return "navigate"
    if API_KEYWORDS.search(step_text):
        return "api_call"
    if FILL_KEYWORDS.search(step_text):
        return "fill"
    if CLICK_KEYWORDS.search(step_text):
        return "click"
    if VERIFY_KEYWORDS.search(step_text):
        return "assert"
    if WAIT_KEYWORDS.search(step_text):
        return "wait"
    return "interact"


# ---------------------------------------------------------------------------
# Element matcher (keyword-based)
# ---------------------------------------------------------------------------

def _score_element_match(step_text: str, element: dict) -> float:
    """
    Score how well a UI element matches a test step (0.0 – 1.0).
    Higher = better match.
    """
    score = 0.0
    step_lower = step_text.lower()

    candidates = [
        element.get("semantic_action_name", "").lower(),
        element.get("text_content", "").lower(),
        element.get("aria_label", "").lower(),
        element.get("placeholder", "").lower(),
        element.get("name_attr", "").lower(),
        element.get("id_attr", "").lower(),
        element.get("data_testid", "").lower(),
        element.get("pom_method_name", "").lower(),
    ]

    for candidate in candidates:
        if not candidate:
            continue
        words = re.findall(r"[a-z]+", candidate)
        for w in words:
            if len(w) > 3 and w in step_lower:
                score += 0.2

        # Direct substring match is higher signal
        if candidate in step_lower or step_lower in candidate:
            score += 0.5

    # Bonus for element type matching action word
    el_type = element.get("element_type", "")
    action = _classify_action(step_text)
    if el_type == "button" and action in ("click", "submit"):
        score += 0.1
    if el_type == "input" and action == "fill":
        score += 0.1
    if el_type == "link" and action == "navigate":
        score += 0.1

    return min(1.0, score)


def find_best_element(step_text: str, elements: list[dict], threshold: float = 0.25) -> dict | None:
    """Find the best-matching UI element for a step text."""
    if not elements:
        return None
    scored = [(el, _score_element_match(step_text, el)) for el in elements]
    scored.sort(key=lambda x: x[1], reverse=True)
    best_el, best_score = scored[0]
    return best_el if best_score >= threshold else None


# ---------------------------------------------------------------------------
# API endpoint matcher
# ---------------------------------------------------------------------------

def _score_endpoint_match(step_text: str, endpoint: dict) -> float:
    """Score how well an API endpoint matches a step (0.0 – 1.0)."""
    score = 0.0
    step_lower = step_text.lower()

    candidates = [
        endpoint.get("semantic_name", "").lower(),
        endpoint.get("summary", "").lower(),
        endpoint.get("description", "").lower(),
        endpoint.get("matched_ac_text", "").lower(),
    ]

    for candidate in candidates:
        if not candidate:
            continue
        words = re.findall(r"[a-z]{4,}", candidate)
        for w in words:
            if w in step_lower:
                score += 0.15

    # Method keyword hints
    method = endpoint.get("method", "")
    if method == "POST" and re.search(r"\b(create|add|submit|register|login|send)\b", step_lower):
        score += 0.2
    if method == "GET" and re.search(r"\b(get|fetch|retrieve|list|view|load)\b", step_lower):
        score += 0.2
    if method == "PUT" and re.search(r"\b(update|edit|modify|change|save)\b", step_lower):
        score += 0.2
    if method == "DELETE" and re.search(r"\b(delete|remove|cancel)\b", step_lower):
        score += 0.2

    return min(1.0, score)


def find_best_endpoint(step_text: str, endpoints: list[dict], threshold: float = 0.2) -> dict | None:
    """Find the best-matching API endpoint for a step text."""
    if not endpoints:
        return None
    scored = [(ep, _score_endpoint_match(step_text, ep)) for ep in endpoints]
    scored.sort(key=lambda x: x[1], reverse=True)
    best_ep, best_score = scored[0]
    return best_ep if best_score >= threshold else None


# ---------------------------------------------------------------------------
# Data variable extractor
# ---------------------------------------------------------------------------

DATA_PATTERNS = [
    # "enter valid email address" → data_type=email
    (re.compile(r"\b(valid|invalid)?\s*email(?:\s+address)?\b", re.I), "email", "{{valid_email}}", "qa_user@company.com"),
    (re.compile(r"\b(valid|correct)?\s*password\b", re.I), "password", "{{valid_password}}", "ValidPass@123!"),
    (re.compile(r"\binvalid\s*password\b", re.I), "password_invalid", "{{invalid_password}}", "wrong_pass"),
    (re.compile(r"\busername\b", re.I), "username", "{{username}}", "qa_user"),
    (re.compile(r"\bphone(?:\s+number)?\b", re.I), "phone", "{{phone_number}}", "+1-555-0100"),
    (re.compile(r"\bfirst\s+name\b", re.I), "first_name", "{{first_name}}", "John"),
    (re.compile(r"\blast\s+name\b", re.I), "last_name", "{{last_name}}", "Doe"),
    (re.compile(r"\baddress\b", re.I), "address", "{{address}}", "123 Main St"),
    (re.compile(r"\bcredit\s+card\b", re.I), "card_number", "{{card_number}}", "4111111111111111"),
    (re.compile(r"\bsearch\s+(?:term|query|keyword)\b", re.I), "search_term", "{{search_term}}", "test product"),
    (re.compile(r"\bquantity\b", re.I), "quantity", "{{quantity}}", "1"),
    (re.compile(r"\border\s+(?:id|number)\b", re.I), "order_id", "{{order_id}}", "ORD-001"),
]


def extract_data_variables(step_text: str) -> list[tuple[str, str, str]]:
    """
    Extract data variables implied by step text.
    Returns list of (variable_name, placeholder, default_value).
    """
    results = []
    for pattern, var_name, placeholder, default_val in DATA_PATTERNS:
        if pattern.search(step_text):
            results.append((var_name, placeholder, default_val))
    return results


# ---------------------------------------------------------------------------
# Playwright code snippets
# ---------------------------------------------------------------------------

def _esc(css: str) -> str:
    """Escape inner double-quotes in a CSS selector for embedding in a double-quoted Python string."""
    return css.replace('"', '\\"')


def _playwright_py_snippet(step: "StepAction") -> str:
    """Generate a Playwright Python code snippet for a step."""
    action = step.action_type
    css = _esc(step.ui_css_selector)

    if action == "navigate":
        url = step.ui_target_url or "{{TARGET_URL}}"
        return f'    page.goto("{url}")'

    if action == "fill" and css:
        val = step.data_variable or f'"{step.data_value or "value"}"'
        return f'    page.locator("{css}").fill({val})'

    if action == "click" and css:
        return f'    page.locator("{css}").click()'

    if action == "select" and css:
        val = step.data_variable or f'"{step.data_value or "option"}"'
        return f'    page.locator("{css}").select_option({val})'

    if action == "assert":
        if step.assertion_type == "url_contains":
            return f'    expect(page).to_have_url(re.compile(r"{step.assertion_expected}"))'
        if step.assertion_type == "element_visible" and css:
            return f'    expect(page.locator("{css}")).to_be_visible()'
        if step.assertion_type == "text_equals" and css:
            return f'    expect(page.locator("{css}")).to_have_text("{step.assertion_expected}")'
        return f'    # Assert: {step.original_text}'

    if action == "api_call":
        method = step.api_method.lower() if step.api_method else "get"
        url = f'{step.api_base_url}{step.api_path}' if step.api_path else "{{API_URL}}"
        if step.api_request_body:
            return (
                f'    response = requests.{method}("{url}", json={repr(step.api_request_body)}, '
                f'headers=auth_headers, timeout=30)\n'
                f'    assert response.status_code == {step.api_expected_status or 200}'
            )
        return (
            f'    response = requests.{method}("{url}", headers=auth_headers, timeout=30)\n'
            f'    assert response.status_code == {step.api_expected_status or 200}'
        )

    if action == "wait":
        return f'    page.wait_for_load_state("networkidle")'

    # Fallback comment
    return f'    # TODO: {step.original_text}'


def _playwright_ts_snippet(step: "StepAction") -> str:
    """Generate a Playwright TypeScript code snippet for a step."""
    action = step.action_type
    css = _esc(step.ui_css_selector)

    if action == "navigate":
        url = step.ui_target_url or "${TARGET_URL}"
        return f'    await page.goto("{url}");'
    if action == "fill" and css:
        val = step.data_variable or f'"{step.data_value or "value"}"'
        return f'    await page.locator("{css}").fill({val});'
    if action == "click" and css:
        return f'    await page.locator("{css}").click();'
    if action == "assert":
        if step.assertion_type == "url_contains":
            return f'    await expect(page).toHaveURL(/{step.assertion_expected}/);'
        if step.assertion_type == "element_visible" and css:
            return f'    await expect(page.locator("{css}")).toBeVisible();'
        return f'    // Assert: {step.original_text}'
    if action == "wait":
        return f'    await page.waitForLoadState("networkidle");'
    return f'    // TODO: {step.original_text}'


def _cypress_ts_snippet(step: "StepAction") -> str:
    """Generate a Cypress TypeScript code snippet for a step."""
    action = step.action_type
    css = _esc(step.ui_css_selector)

    if action == "navigate":
        url = step.ui_target_url or "${TARGET_URL}"
        return f'    cy.visit("{url}");'
    if action == "fill" and css:
        val = step.data_value or "value"
        return f'    cy.get("{css}").clear().type("{val}");'
    if action == "click" and css:
        return f'    cy.get("{css}").click();'
    if action == "select" and css:
        val = step.data_value or "option"
        return f'    cy.get("{css}").select("{val}");'
    if action == "assert":
        if step.assertion_type == "url_contains":
            return f'    cy.url().should("include", "{step.assertion_expected}");'
        if step.assertion_type == "element_visible" and css:
            return f'    cy.get("{css}").should("be.visible");'
        if step.assertion_type == "text_equals" and css:
            return f'    cy.get("{css}").should("have.text", "{step.assertion_expected}");'
        return f'    // Assert: {step.original_text}'
    if action == "api_call" and step.api_path:
        method = step.api_method or "GET"
        url = f'{step.api_base_url}{step.api_path}'
        body = repr(step.api_request_body) if step.api_request_body else "{}"
        return (
            f'    cy.request({{ method: "{method}", url: "{url}", body: {body} }})\n'
            f'      .its("status").should("eq", {step.api_expected_status or 200});'
        )
    if action == "wait":
        return f'    cy.waitUntil(() => cy.document().its("readyState").should("eq", "complete"));'
    return f'    // TODO: {step.original_text}'


def _selenium_py_snippet(step: "StepAction") -> str:
    """Generate a Selenium Python (pytest) code snippet for a step."""
    action = step.action_type
    css = _esc(step.ui_css_selector)

    if action == "navigate":
        url = step.ui_target_url or "TARGET_URL"
        return f'    driver.get("{url}")'
    if action == "fill" and css:
        val = step.data_value or "value"
        return (
            f'    driver.find_element(By.CSS_SELECTOR, "{css}").clear()\n'
            f'    driver.find_element(By.CSS_SELECTOR, "{css}").send_keys("{val}")'
        )
    if action == "click" and css:
        return f'    driver.find_element(By.CSS_SELECTOR, "{css}").click()'
    if action == "select" and css:
        val = step.data_value or "option"
        return (
            f'    from selenium.webdriver.support.ui import Select\n'
            f'    Select(driver.find_element(By.CSS_SELECTOR, "{css}")).select_by_visible_text("{val}")'
        )
    if action == "assert":
        if step.assertion_type == "url_contains":
            return f'    assert "{step.assertion_expected}" in driver.current_url'
        if step.assertion_type == "element_visible" and css:
            return f'    assert driver.find_element(By.CSS_SELECTOR, "{css}").is_displayed()'
        if step.assertion_type == "text_equals" and css:
            return (
                f'    assert driver.find_element(By.CSS_SELECTOR, "{css}").text '
                f'== "{step.assertion_expected}"'
            )
        return f'    # Assert: {step.original_text}'
    if action == "api_call" and step.api_path:
        method = step.api_method.lower() if step.api_method else "get"
        url = f'{step.api_base_url}{step.api_path}'
        if step.api_request_body:
            return (
                f'    resp = requests.{method}("{url}", json={repr(step.api_request_body)}, '
                f'headers=auth_headers, timeout=30)\n'
                f'    assert resp.status_code == {step.api_expected_status or 200}'
            )
        return (
            f'    resp = requests.{method}("{url}", headers=auth_headers, timeout=30)\n'
            f'    assert resp.status_code == {step.api_expected_status or 200}'
        )
    if action == "wait":
        return (
            f'    WebDriverWait(driver, 10).until(\n'
            f'        lambda d: d.execute_script("return document.readyState") == "complete"\n'
            f'    )'
        )
    return f'    # TODO: {step.original_text}'


# ---------------------------------------------------------------------------
# Gherkin generator
# ---------------------------------------------------------------------------

def generate_gherkin_scenario(tc: "EnrichedTestCase") -> str:
    """Generate a Gherkin BDD scenario from an enriched test case."""
    lines = [f'  Scenario: {tc.tc_title}']

    given_steps = []
    when_steps = []
    then_steps = []

    for step in tc.steps:
        text = step.original_text
        action = step.action_type
        if action == "navigate":
            given_steps.append(f'    Given I navigate to "{step.ui_target_url or "the application"}"')
        elif action in ("fill", "click", "select", "interact"):
            label = step.ui_semantic_name or text
            if action == "fill" and step.data_variable:
                when_steps.append(f'    When I enter {step.data_variable} into "{label}"')
            elif action == "click":
                when_steps.append(f'    When I click "{label}"')
            else:
                when_steps.append(f'    When I interact with "{label}"')
        elif action == "api_call":
            when_steps.append(
                f'    When I call {step.api_method} {step.api_path}'
            )
        elif action == "assert":
            then_steps.append(f'    Then {text}')
        elif action == "wait":
            when_steps.append(f'    And the page finishes loading')

    # Merge steps: Given → When → Then
    for i, s in enumerate(given_steps):
        prefix = "Given" if i == 0 else "And"
        lines.append(s.replace("    Given", f"    {prefix}"))
    for i, s in enumerate(when_steps):
        prefix = "When" if i == 0 else "And"
        lines.append(s.replace("    When", f"    {prefix}"))
    for i, s in enumerate(then_steps):
        prefix = "Then" if i == 0 else "And"
        lines.append(s.replace("    Then", f"    {prefix}"))

    # Add data table if variables exist
    if tc.test_data_table:
        lines.append("")
        lines.append("    Examples:")
        lines.append("      | " + " | ".join(tc.test_data_table.keys()) + " |")
        lines.append("      | " + " | ".join(tc.test_data_table.values()) + " |")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Playwright full script generator
# ---------------------------------------------------------------------------

def generate_playwright_script(tc: "EnrichedTestCase") -> str:
    """Generate a full Playwright Python test function for an enriched test case."""
    func_name = f"test_{re.sub(r'[^a-z0-9]+', '_', tc.tc_id.lower())}"
    lines = [
        f"def {func_name}(page):",
        f'    """',
        f"    {tc.tc_title}",
        f"    Source Story: {tc.source_story_key or 'N/A'}",
        f"    Priority: {tc.priority}",
        f'    """',
    ]

    for step in tc.steps:
        lines.append(f"    # Step {step.step_number}: {step.original_text}")
        snippet = _playwright_py_snippet(step)
        lines.append(snippet)

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Main Enricher
# ---------------------------------------------------------------------------

class TestStepEnhancer:
    """
    Enriches V1.x test cases with UI elements, API endpoints, and data variables.

    Usage:
        enhancer = TestStepEnhancer(
            element_inventory_path="./output/pom/element_inventory_*.json",
            api_inventory_path="./output/api/api_inventory_*.json",
            output_dir="./output/enhanced",
        )
        enriched = enhancer.enhance(test_cases)
        enhancer.save_outputs(enriched)
    """

    def __init__(
        self,
        element_inventory_path: str = "",
        api_inventory_path: str = "",
        output_dir: str = "./output/enhanced",
        openai_api_key: str | None = None,
        openai_model: str = "gpt-4o",
        generate_gherkin: bool = True,
        generate_playwright: bool = True,
    ):
        self.output_dir = output_dir
        self.generate_gherkin = generate_gherkin
        self.generate_playwright = generate_playwright
        self._ai_client = None

        os.makedirs(output_dir, exist_ok=True)

        if openai_api_key and OPENAI_AVAILABLE:
            self._ai_client = OpenAI(api_key=openai_api_key)
        self._model = openai_model

        # Load element inventory
        self._elements: list[dict] = []
        if element_inventory_path and os.path.exists(element_inventory_path):
            with open(element_inventory_path, "r", encoding="utf-8") as f:
                inv = json.load(f)
            for page in inv.get("pages", []):
                self._elements.extend(page.get("elements", []))
            logger.info(f"Loaded {len(self._elements)} UI elements from inventory")

        # Load API inventory
        self._endpoints: list[dict] = []
        self._api_base_url: str = ""
        if api_inventory_path and os.path.exists(api_inventory_path):
            with open(api_inventory_path, "r", encoding="utf-8") as f:
                api_inv = json.load(f)
            self._endpoints = api_inv.get("endpoints", [])
            self._api_base_url = api_inv.get("base_url", "")
            logger.info(f"Loaded {len(self._endpoints)} API endpoints from inventory")

    def enhance(self, test_cases: list[dict]) -> list[EnrichedTestCase]:
        """
        Enhance a list of ZephyrTestCase dicts.

        Args:
            test_cases: list of dicts with keys matching ZephyrTestCase dataclass
                        OR list of ZephyrTestCase instances

        Returns:
            list[EnrichedTestCase]
        """
        enriched: list[EnrichedTestCase] = []
        for raw_tc in test_cases:
            # Handle both dataclass instances and dicts
            if hasattr(raw_tc, "__dict__"):
                tc_dict = raw_tc.__dict__
            else:
                tc_dict = raw_tc

            etc = self._enrich_single(tc_dict)
            enriched.append(etc)

        logger.info(f"Enhanced {len(enriched)} test cases")
        return enriched

    def _enrich_single(self, tc: dict) -> EnrichedTestCase:
        """Enrich a single test case."""
        tc_id = tc.get("tc_id", f"TC-{id(tc)}")
        tc_title = tc.get("tc_title", "")
        raw_steps = tc.get("test_steps", "")
        priority = tc.get("priority", "Medium")
        test_type = tc.get("test_type", "Functional")
        tags = tc.get("tags", [])
        source_story_key = tc.get("source_jira_key", "")

        # Parse raw steps into a list of sentences
        step_texts = self._parse_steps(raw_steps)

        # Extract per-step expected results from dict format
        step_expected: dict[int, str] = {}
        if isinstance(raw_steps, list):
            for idx, item in enumerate(raw_steps):
                if isinstance(item, dict) and item.get("expected_result"):
                    step_expected[idx] = item["expected_result"]

        enriched_steps: list[StepAction] = []
        test_data_table: dict = {}

        for i, step_text in enumerate(step_texts, 1):
            action_type = _classify_action(step_text)
            step = self._enrich_step(i, step_text, action_type, test_data_table)
            step.expected_result = step_expected.get(i - 1, "")
            enriched_steps.append(step)

        etc = EnrichedTestCase(
            tc_id=tc_id,
            tc_title=tc_title,
            description=tc.get("tc_description", ""),
            priority=priority,
            test_type=test_type,
            tags=tags if isinstance(tags, list) else [tags],
            source_story_key=source_story_key,
            steps=enriched_steps,
            test_data_table=test_data_table,
        )

        if self.generate_playwright:
            etc.playwright_script = generate_playwright_script(etc)

        if self.generate_gherkin:
            etc.gherkin_scenario = generate_gherkin_scenario(etc)

        return etc

    def _parse_steps(self, raw) -> list[str]:
        """Parse a steps value into a list of step-text strings.
        Handles: list-of-dicts, list-of-strings, numbered text, bullets, sentences.
        """
        if not raw:
            return []
        # Already a list (from JSON / session state)
        if isinstance(raw, list):
            result = []
            for item in raw:
                if isinstance(item, dict):
                    result.append(item.get("step", str(item)))
                else:
                    result.append(str(item))
            return [s.strip() for s in result if s.strip()]
        if not isinstance(raw, str):
            return [str(raw)]
        # Numbered list: "1. ...", "2. ..."
        numbered = re.findall(r"\d+[\.\)]\s*(.+?)(?=\d+[\.\)]|$)", raw, re.S)
        if numbered:
            return [s.strip() for s in numbered if s.strip()]
        # Bullet points
        bullets = re.findall(r"[-•*]\s*(.+?)(?=[-•*]|$)", raw, re.S)
        if bullets:
            return [s.strip() for s in bullets if s.strip()]
        # Sentence split
        sentences = re.split(r"[.;]\s+", raw)
        return [s.strip() for s in sentences if len(s.strip()) > 10]

    def _ai_enrich_step(
        self,
        step_text: str,
        action_type: str,
        elements: list[dict],
        endpoints: list[dict],
    ) -> dict:
        """
        Call GPT to match an ambiguous step to a UI element and/or API endpoint.
        Only invoked when keyword-based matching returns no result.

        Returns a dict with keys:
          action_type, ui_element_index, ui_confidence,
          api_endpoint_index, api_confidence, data_hints,
          assertion_type, assertion_expected
        """
        if not self._ai_client:
            return {}

        # Compact element summaries — max 40 to avoid token blow-up
        el_summaries = [
            {
                "idx": i,
                "type": el.get("element_type", ""),
                "semantic": el.get("semantic_action_name", ""),
                "label": el.get("aria_label", "") or el.get("text_content", ""),
                "id": el.get("id_attr", ""),
                "testid": el.get("data_testid", ""),
                "placeholder": el.get("placeholder", ""),
                "page": el.get("page_name", ""),
            }
            for i, el in enumerate(elements[:40])
        ]

        # Compact endpoint summaries — max 30
        ep_summaries = [
            {
                "idx": i,
                "method": ep.get("method", ""),
                "path": ep.get("path", ""),
                "summary": ep.get("summary", "") or ep.get("semantic_name", ""),
                "tags": ep.get("tags", [])[:2],
            }
            for i, ep in enumerate(endpoints[:30])
        ]

        system_prompt = (
            "You are a test automation expert. Given a test step, identify the best matching "
            "UI element and/or API endpoint from the provided lists. "
            "Respond ONLY with valid JSON — no markdown fences."
        )
        user_prompt = (
            f'Test step: "{step_text}"\n'
            f"Current action classification: {action_type}\n\n"
            f"UI elements (idx 0-{len(el_summaries) - 1}):\n"
            f"{json.dumps(el_summaries, separators=(',', ':'))}\n\n"
            f"API endpoints (idx 0-{len(ep_summaries) - 1}):\n"
            f"{json.dumps(ep_summaries, separators=(',', ':'))}\n\n"
            'Return JSON: {"action_type":"...","ui_element_index":null_or_int,'
            '"ui_confidence":0.0,"api_endpoint_index":null_or_int,"api_confidence":0.0,'
            '"data_hints":[{"name":"...","placeholder":"...","default":"..."}],'
            '"assertion_type":"","assertion_expected":""}'
        )

        try:
            resp = self._ai_client.chat.completions.create(
                model=self._model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                response_format={"type": "json_object"},
                temperature=0.1,
                max_tokens=400,
            )
            return json.loads(resp.choices[0].message.content)
        except Exception as exc:
            logger.warning(f"AI step enrichment failed for step '{step_text[:60]}': {exc}")
            return {}

    def _enrich_step(
        self,
        step_num: int,
        step_text: str,
        action_type: str,
        test_data_table: dict,
    ) -> StepAction:
        """Enrich a single step with UI element, API endpoint, and data info."""

        # ── 1. Keyword-based UI element matching ─────────────────────────
        best_el = None
        if action_type in ("click", "fill", "select", "interact", "assert", "navigate"):
            best_el = find_best_element(step_text, self._elements)

        # ── 2. Keyword-based API endpoint matching ────────────────────────
        best_ep = None
        if action_type in ("api_call", "assert") or API_KEYWORDS.search(step_text):
            best_ep = find_best_endpoint(step_text, self._endpoints)

        # ── 3. Data variables ─────────────────────────────────────────────
        data_vars = extract_data_variables(step_text)
        data_var = data_vars[0][1] if data_vars else ""
        data_val = data_vars[0][2] if data_vars else ""
        data_type = "variable" if data_vars else "literal"
        for var_name, placeholder, default in data_vars:
            test_data_table[placeholder] = default

        # ── 4. Rule-based assertion inference ────────────────────────────
        assertion_type = ""
        assertion_expected = ""
        if action_type == "assert":
            if re.search(r"\b(redirect|url|page)\b", step_text, re.I):
                assertion_type = "url_contains"
                url_match = re.search(
                    r"[/\w-]+(?:dashboard|home|profile|login|success|confirmation)[/\w-]*",
                    step_text, re.I,
                )
                assertion_expected = url_match.group(0) if url_match else "dashboard"
            elif re.search(r"\b(visible|shown|displayed|appears)\b", step_text, re.I):
                assertion_type = "element_visible"
            elif re.search(r"\b(text|message|label)\b", step_text, re.I):
                assertion_type = "text_equals"

        # ── 5. AI fallback for ambiguous / unmatched steps ────────────────
        ai_matched = False
        ai_confidence = 0.0
        needs_ai = (
            action_type not in ("wait",)
            and (
                (best_el is None and self._elements)
                or (best_ep is None and self._endpoints)
                or action_type == "interact"  # classifier fell back to generic
            )
        )
        if needs_ai and self._ai_client:
            ai = self._ai_enrich_step(step_text, action_type, self._elements, self._endpoints)
            if ai:
                # Override action type if AI classifies more specifically
                if ai.get("action_type") and ai["action_type"] != "interact":
                    action_type = ai["action_type"]

                # Apply AI-matched UI element
                ui_idx = ai.get("ui_element_index")
                if best_el is None and isinstance(ui_idx, int) and 0 <= ui_idx < len(self._elements):
                    best_el = self._elements[ui_idx]
                    ai_matched = True
                    ai_confidence = max(ai_confidence, float(ai.get("ui_confidence", 0.5)))

                # Apply AI-matched API endpoint
                ep_idx = ai.get("api_endpoint_index")
                if best_ep is None and isinstance(ep_idx, int) and 0 <= ep_idx < len(self._endpoints):
                    best_ep = self._endpoints[ep_idx]
                    ai_matched = True
                    ai_confidence = max(ai_confidence, float(ai.get("api_confidence", 0.5)))

                # Apply AI data hints when rule-based found nothing
                if not data_vars:
                    for hint in (ai.get("data_hints") or [])[:2]:
                        ph = hint.get("placeholder", "")
                        dv = hint.get("default", "")
                        if ph:
                            data_var = data_var or ph
                            data_val = data_val or dv
                            data_type = "variable"
                            test_data_table[ph] = dv

                # Apply AI assertion info when rule-based found nothing
                if not assertion_type and ai.get("assertion_type"):
                    assertion_type = ai["assertion_type"]
                    assertion_expected = ai.get("assertion_expected", "")

        # ── 6. Build StepAction ───────────────────────────────────────────
        step = StepAction(
            step_number=step_num,
            original_text=step_text,
            action_type=action_type,
            # UI
            ui_element_id=best_el.get("element_id", "") if best_el else "",
            ui_semantic_name=best_el.get("semantic_action_name", "") if best_el else "",
            ui_css_selector=best_el.get("css_selector", "") if best_el else "",
            ui_xpath=best_el.get("xpath", "") if best_el else "",
            ui_page_name=best_el.get("page_name", "") if best_el else "",
            ui_target_url=best_el.get("page_url", "") if best_el else "",
            # API
            api_endpoint_id=best_ep.get("endpoint_id", "") if best_ep else "",
            api_method=best_ep.get("method", "") if best_ep else "",
            api_path=best_ep.get("path", "") if best_ep else "",
            api_base_url=self._api_base_url,
            api_request_body=best_ep.get("request_body_example", {}) if best_ep else {},
            api_expected_status=200,
            # Data
            data_variable=data_var,
            data_value=data_val,
            data_type=data_type,
            # Assertion
            assertion_type=assertion_type,
            assertion_expected=assertion_expected,
            # Codegen
            playwright_python="",
            playwright_typescript="",
            ai_matched=ai_matched,
            ai_confidence=ai_confidence,
        )

        # ── 7. Generate all four codegen snippets ─────────────────────────
        step.playwright_python    = _playwright_py_snippet(step)
        step.playwright_typescript = _playwright_ts_snippet(step)
        step.cypress_typescript   = _cypress_ts_snippet(step)
        step.selenium_python      = _selenium_py_snippet(step)

        return step

    # ------------------------------------------------------------------
    # Output persistence
    # ------------------------------------------------------------------

    def save_outputs(self, enriched: list[EnrichedTestCase]) -> dict[str, str]:
        """Save all enriched output files. Returns dict of {type: path}."""
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        saved: dict[str, str] = {}

        # JSON (full enrichment data)
        json_path = os.path.join(self.output_dir, f"enhanced_test_cases_{ts}.json")
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump([asdict(e) for e in enriched], f, indent=2)
        saved["enriched_json"] = json_path

        # Playwright Python test file
        if self.generate_playwright:
            py_path = os.path.join(self.output_dir, f"test_playwright_{ts}.py")
            with open(py_path, "w", encoding="utf-8") as f:
                f.write(self._build_playwright_file(enriched))
            saved["playwright_python"] = py_path

        # Gherkin feature file
        if self.generate_gherkin:
            feature_path = os.path.join(self.output_dir, f"test_cases_{ts}.feature")
            with open(feature_path, "w", encoding="utf-8") as f:
                f.write(self._build_gherkin_file(enriched))
            saved["gherkin_feature"] = feature_path

        # Cypress TypeScript test file (always generated)
        cy_path = os.path.join(self.output_dir, f"test_cypress_{ts}.cy.ts")
        with open(cy_path, "w", encoding="utf-8") as f:
            f.write(self._build_cypress_file(enriched))
        saved["cypress_typescript"] = cy_path

        # Selenium Python test file (always generated)
        sel_path = os.path.join(self.output_dir, f"test_selenium_{ts}.py")
        with open(sel_path, "w", encoding="utf-8") as f:
            f.write(self._build_selenium_file(enriched))
        saved["selenium_python"] = sel_path

        # AI-match stats
        total_steps  = sum(len(e.steps) for e in enriched)
        ai_matched   = sum(1 for e in enriched for s in e.steps if s.ai_matched)
        el_matched   = sum(1 for e in enriched for s in e.steps if s.ui_css_selector)
        api_matched  = sum(1 for e in enriched for s in e.steps if s.api_path)
        logger.info(
            f"Enhanced outputs saved: {list(saved.values())} | "
            f"steps={total_steps}, el_matched={el_matched}, api_matched={api_matched}, ai_used={ai_matched}"
        )
        return saved

    def _build_playwright_file(self, enriched: list[EnrichedTestCase]) -> str:
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        scripts = "\n\n".join(etc.playwright_script for etc in enriched)
        return (
            f'"""Auto-generated Playwright Python test suite\n'
            f'Generated by Q2A with AI v2.0 — {ts}\n"""\n'
            f"import re\nimport requests\nimport pytest\n"
            f"from playwright.sync_api import Page, expect\n\n"
            f"AUTH_TOKEN = \"\"\n\n"
            f'@pytest.fixture\ndef auth_headers():\n'
            f'    import os\n'
            f'    token = os.getenv("AUTH_TOKEN", AUTH_TOKEN)\n'
            f'    return {{"Authorization": f"Bearer {{token}}", "Content-Type": "application/json"}}\n\n'
            f"{scripts}\n"
        )

    def _build_gherkin_file(self, enriched: list[EnrichedTestCase]) -> str:
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        header = f"# Auto-generated Gherkin feature file\n# Q2A with AI v2.0 — {ts}\n\nFeature: Auto-Generated Test Scenarios\n\n"
        scenarios = "\n\n".join(etc.gherkin_scenario for etc in enriched if etc.gherkin_scenario)
        return header + scenarios + "\n"

    def _build_cypress_file(self, enriched: list[EnrichedTestCase]) -> str:
        """Build a Cypress TypeScript spec file (.cy.ts) from enriched test cases."""
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        lines = [
            f"// Auto-generated Cypress TypeScript spec",
            f"// Q2A with AI v2.0 — {ts}",
            f"",
            f"describe('Auto-Generated Test Suite', () => {{",
            f"",
        ]
        for etc in enriched:
            func_name = re.sub(r"[^a-z0-9 ]+", "", etc.tc_title.lower()).strip().replace(" ", "_")[:60]
            lines.append(f"  it('{etc.tc_title}', () => {{")
            lines.append(f"    // {etc.tc_id} | {etc.priority} | {etc.test_type}")
            if etc.source_story_key:
                lines.append(f"    // Story: {etc.source_story_key}")
            for step in etc.steps:
                lines.append(f"    // Step {step.step_number}: {step.original_text}")
                if step.ai_matched:
                    lines.append(f"    // ⚡ AI-matched (confidence={step.ai_confidence:.0%})")
                snippet = step.cypress_typescript or f"    // TODO: {step.original_text}"
                # cypress snippets already have leading spaces
                lines.append(snippet if snippet.startswith("    ") else f"    {snippet}")
            lines.append("  });")
            lines.append("")
        lines.append("});")
        lines.append("")
        return "\n".join(lines)

    def _build_selenium_file(self, enriched: list[EnrichedTestCase]) -> str:
        """Build a Selenium Python pytest file from enriched test cases."""
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        lines = [
            f'"""Auto-generated Selenium Python test suite',
            f"Q2A with AI v2.0 — {ts}",
            f'"""',
            f"import os",
            f"import pytest",
            f"import requests",
            f"from selenium import webdriver",
            f"from selenium.webdriver.common.by import By",
            f"from selenium.webdriver.support.ui import WebDriverWait",
            f"from selenium.webdriver.support import expected_conditions as EC",
            f"",
            f"",
            f"@pytest.fixture(scope='module')",
            f"def driver():",
            f"    opts = webdriver.ChromeOptions()",
            f"    opts.add_argument('--headless')",
            f"    d = webdriver.Chrome(options=opts)",
            f"    yield d",
            f"    d.quit()",
            f"",
            f"",
            f"@pytest.fixture",
            f"def auth_headers():",
            f'    token = os.getenv("AUTH_TOKEN", "")',
            f'    return {{"Authorization": f"Bearer {{token}}", "Content-Type": "application/json"}}',
            f"",
            f"",
        ]
        for etc in enriched:
            func_name = f"test_{re.sub(r'[^a-z0-9]+', '_', etc.tc_id.lower())}"
            lines.append(f"def {func_name}(driver, auth_headers):")
            lines.append(f'    """')
            lines.append(f"    {etc.tc_title}")
            lines.append(f"    Source Story: {etc.source_story_key or 'N/A'}")
            lines.append(f"    Priority: {etc.priority}")
            lines.append(f'    """')
            for step in etc.steps:
                lines.append(f"    # Step {step.step_number}: {step.original_text}")
                if step.ai_matched:
                    lines.append(f"    # ⚡ AI-matched (confidence={step.ai_confidence:.0%})")
                snippet = step.selenium_python or f"    # TODO: {step.original_text}"
                lines.append(snippet if snippet.startswith("    ") else f"    {snippet}")
            lines.append("")
            lines.append("")
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Convenience loader for Streamlit / CLI integration
# ---------------------------------------------------------------------------

def enhance_from_files(
    test_cases_json_path: str,
    element_inventory_path: str = "",
    api_inventory_path: str = "",
    output_dir: str = "./output/enhanced",
    openai_api_key: str | None = None,
) -> list[EnrichedTestCase]:
    """
    One-shot helper: load test cases from a generation report JSON,
    enrich them, and return the result.
    """
    with open(test_cases_json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Handle both generation_report format and raw test_cases array
    if isinstance(data, dict) and "test_cases" in data:
        test_cases = data["test_cases"]
    elif isinstance(data, list):
        test_cases = data
    else:
        raise ValueError(f"Unrecognised test case file format: {test_cases_json_path}")

    enhancer = TestStepEnhancer(
        element_inventory_path=element_inventory_path,
        api_inventory_path=api_inventory_path,
        output_dir=output_dir,
        openai_api_key=openai_api_key,
    )
    enriched = enhancer.enhance(test_cases)
    enhancer.save_outputs(enriched)
    return enriched


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import sys
    from dotenv import load_dotenv
    load_dotenv()

    if len(sys.argv) < 2:
        print("Usage: python test_step_enhancer.py <test_cases.json> [element_inventory.json] [api_inventory.json]")
        sys.exit(1)

    tc_path = sys.argv[1]
    el_path = sys.argv[2] if len(sys.argv) > 2 else ""
    api_path = sys.argv[3] if len(sys.argv) > 3 else ""
    output_dir = os.getenv("OUTPUT_DIR", "./output/enhanced")
    openai_key = os.getenv("OPENAI_API_KEY")

    enriched = enhance_from_files(tc_path, el_path, api_path, output_dir, openai_key)
    print(f"\n✅ Enhancement complete!")
    print(f"   Test cases enriched : {len(enriched)}")
    print(f"   With UI elements    : {sum(1 for e in enriched for s in e.steps if s.ui_css_selector)}")
    print(f"   With API endpoints  : {sum(1 for e in enriched for s in e.steps if s.api_path)}")
    print(f"   Data variables found: {sum(len(e.test_data_table) for e in enriched)}")
