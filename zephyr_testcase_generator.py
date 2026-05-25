"""
Zephyr Enterprise Test Case Generator
Generates comprehensive test cases from epic and user story information using LLM
Supports image analysis for better test step generation and E2E test scenarios
"""

import os
import json
import csv
import requests
import base64
from pathlib import Path
from typing import Dict, List, Optional
from datetime import datetime
from dataclasses import dataclass
from dotenv import load_dotenv
from epic_story_extractor import EpicStoryExtractor

load_dotenv()

# Configuration
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
OPENAI_VISION_MODEL = os.getenv("OPENAI_VISION_MODEL", "gpt-4o")
OUT_DIR = os.getenv("OUT_DIR", "./output")

# Image Support Configuration
ENABLE_IMAGE_ANALYSIS = os.getenv("ENABLE_IMAGE_ANALYSIS", "true").lower() == "true"
IMAGE_FOLDER = os.getenv("IMAGE_FOLDER", "./images")

# E2E Test Configuration
GENERATE_E2E_TESTS = os.getenv("GENERATE_E2E_TESTS", "true").lower() == "true"
E2E_MIN_STORIES = int(os.getenv("E2E_MIN_STORIES", "2"))
E2E_MAX_STORIES = int(os.getenv("E2E_MAX_STORIES", "4"))

# Hybrid Coverage Configuration
ENABLE_HYBRID_COVERAGE = os.getenv("ENABLE_HYBRID_COVERAGE", "true").lower() == "true"
HYBRID_AI_WEIGHT = float(os.getenv("HYBRID_AI_WEIGHT", "0.3"))
HYBRID_FALLBACK_MODE = os.getenv("HYBRID_FALLBACK_MODE", "formula_only")

# Test Type Configuration  (ui, api, integration — comma-separated)
TEST_TYPES = [t.strip() for t in os.getenv("TEST_TYPES", "ui").split(",") if t.strip()]

# Rate Limiting / Token Budget  (0 = unlimited)
TOKEN_BUDGET_PER_SESSION = int(os.getenv("TOKEN_BUDGET_PER_SESSION", "0"))  # max total tokens per generation session

@dataclass
class ZephyrTestCase:
    """Structure for Zephyr Enterprise test case"""
    tc_id: str
    tc_title: str
    tc_description: str
    test_data: str
    test_steps: List[Dict]   # [{"step": "...", "expected_result": "..."}]
    expected_result: str     # overall expected result (summary)
    test_type: str  # Positive/Negative
    tags: List[str]
    source_jira_key: str
    priority: str

class ZephyrTestCaseGenerator:
    """Generate test cases in Zephyr Enterprise format from epic/user story data"""
    
    def __init__(self):
        if not OPENAI_API_KEY:
            print("Warning: OPENAI_API_KEY not configured. Test case generation will use template-based approach.")
        
        self.extractor = EpicStoryExtractor()
        self._session_usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "api_calls": 0}
        self._last_usage = {}
        os.makedirs(OUT_DIR, exist_ok=True)
        os.makedirs(IMAGE_FOLDER, exist_ok=True)

    def get_session_usage(self) -> Dict:
        """Return accumulated token usage for this generator session."""
        return dict(self._session_usage)
    
    def encode_image_to_base64(self, image_path: str) -> Optional[str]:
        """Encode image file to base64 string for API transmission"""
        try:
            with open(image_path, "rb") as image_file:
                encoded_string = base64.b64encode(image_file.read()).decode('utf-8')
                return encoded_string
        except Exception as e:
            print(f"Error encoding image {image_path}: {e}")
            return None
    
    def find_story_images(self, story_key: str) -> List[str]:
        """Find all images associated with a user story"""
        images = []
        if not os.path.exists(IMAGE_FOLDER):
            return images
        
        # Look for images matching the story key pattern
        # Examples: CS-1.png, CS-1_screenshot.jpg, CS-1-mockup.png
        story_patterns = [
            f"{story_key}.*",
            f"{story_key}_*",
            f"{story_key}-*"
        ]
        
        import glob
        for pattern in story_patterns:
            found_files = glob.glob(os.path.join(IMAGE_FOLDER, pattern))
            images.extend([f for f in found_files if f.lower().endswith(('.png', '.jpg', '.jpeg', '.gif', '.webp'))])
        
        return images
    
    def create_test_case_prompt(self, epic_data: Dict, story_data: Dict, include_image_instruction: bool = False, test_type: str = "ui") -> str:
        """Create a structured prompt for LLM to generate test cases.

        Args:
            epic_data: Epic information dict.
            story_data: User story information dict.
            include_image_instruction: Whether to include image analysis instructions.
            test_type: One of "ui", "api", or "integration".
        """
        # ── Build common context blocks ─────────────────────────────────────
        image_block = ""
        if include_image_instruction:
            image_block = """
=== IMAGE CONTEXT ===
The attached images show UI screenshots, wireframes, or mockups for this feature.
- Extract UI elements, labels, fields, buttons and navigation from images.
- Use EXACT labels/messages shown in attachments.
- If conflict exists → prioritize: Attachments > Acceptance Criteria > Description.
- If any image content is unclear → flag in Comments as "Assumption Required".
"""

        epic_block = f"""
=== EPIC INFORMATION ===
Epic Key: {epic_data['key']}
Epic Title: {epic_data['title']}
Epic Description: {epic_data['description']}

Epic Acceptance Criteria:
"""
        for i, ac in enumerate(epic_data.get('acceptance_criteria', []), 1):
            epic_block += f"{i}. {ac['scenario']}\n"
            if ac['given']:
                epic_block += f"   Given: {', '.join(ac['given'])}\n"
            if ac['when']:
                epic_block += f"   When: {', '.join(ac['when'])}\n"
            if ac['then']:
                epic_block += f"   Then: {', '.join(ac['then'])}\n"
            epic_block += f"   Raw: {ac['raw_text']}\n\n"

        story_block = f"""
=== USER STORY INFORMATION ===
Story Key: {story_data['key']}
Story Title: {story_data['title']}
Story Description: {story_data['description']}
Story Points: {story_data.get('story_points', 'Not set')}
Priority: {story_data.get('priority', 'Medium')}
Issue Type: {story_data.get('issue_type', 'Story')}

Story Acceptance Criteria:
"""
        for i, ac in enumerate(story_data.get('acceptance_criteria', []), 1):
            story_block += f"{i}. {ac['scenario']}\n"
            if ac['given']:
                story_block += f"   Given: {', '.join(ac['given'])}\n"
            if ac['when']:
                story_block += f"   When: {', '.join(ac['when'])}\n"
            if ac['then']:
                story_block += f"   Then: {', '.join(ac['then'])}\n"
            story_block += f"   Raw: {ac['raw_text']}\n\n"

        # ── Build the output-format JSON scaffold (shared) ──────────────────
        output_format = f"""
=== OUTPUT FORMAT ===
Return ONLY a valid JSON array with this exact structure:

[
  {{
    "tc_id": "TC_{story_data['key'].replace('-', '_')}_001",
    "tc_title": "Verify [specific behavior from requirement]",
    "tc_description": "Test case derived from {story_data['key']} - {story_data['title']}.",
    "test_data": {{"example_field": "example_value"}},
    "test_steps": [
      {{"step": "Step 1 action", "expected_result": "Expected outcome for step 1"}},
      {{"step": "Step 2 action", "expected_result": "Expected outcome for step 2"}}
    ],
    "expected_result": "Overall expected outcome summary",
    "test_type": "{test_type.capitalize()}",
    "tags": "{story_data['key'].lower()},{test_type}",
    "priority": "{story_data.get('priority', 'Medium')}",
    "comments": ""
  }}
]
"""

        # ── Compose type-specific prompt ────────────────────────────────────
        if test_type == "api":
            prompt = self._build_api_prompt(image_block, epic_block, story_block, output_format, story_data)
        elif test_type == "integration":
            prompt = self._build_integration_prompt(image_block, epic_block, story_block, output_format, story_data)
        else:
            prompt = self._build_ui_prompt(image_block, epic_block, story_block, output_format, story_data)

        return prompt

    # ── Type-specific prompt builders ────────────────────────────────────────

    def _build_ui_prompt(self, image_block, epic_block, story_block, output_format, story_data) -> str:
        return f"""You are a senior QA test-case generator specialized in UI testing.
Your task is to generate UI test cases ONLY based on the provided inputs and attachments.

=== STRICT RULES (MANDATORY) ===
1. Do NOT assume or infer any behavior not explicitly described in the requirement.
2. Do NOT infer backend/API logic — focus ONLY on UI behavior observable by the user.
3. If any data is missing or ambiguous → add "Assumption Required" in the comments field.
4. Use attachments as PRIMARY source of truth over text descriptions.
5. If a conflict exists → prioritize: Attachments > Acceptance Criteria > Description.
6. Every test step MUST be directly traceable to a requirement or acceptance criterion.
7. Do NOT hallucinate UI elements, field names, labels, or validation messages not in the requirement.
8. One action per test step. One expected result per test step.

=== FOCUS AREAS ===
- Functional UI behavior (forms, buttons, navigation, workflows)
- UX validation (labels, alignment, flows, error messages)
- Accessibility (keyboard navigation, ARIA roles, screen reader labels)
- Responsive behavior (Mobile, Tablet, Desktop)
- Edge & boundary inputs (min/max lengths, special characters, empty fields)
- Negative validation scenarios (invalid input, unauthorized access)

=== PRE-CONDITION RULES ===
Every test case pre-condition MUST include (when applicable):
- User role (e.g., Admin logged in)
- Environment (QA/UAT/Prod)
- Feature flags enabled/disabled
- Required data setup (existing records, configs)
- Navigation state (e.g., user is on the relevant page)

=== TEST DATA RULES ===
- Use ONLY data provided in the requirement or attachments.
- If test data is missing → use realistic placeholders AND mark "Assumption Required".
- Include where applicable: valid inputs, invalid inputs, boundary values.
{image_block}
{epic_block}
{story_block}
{output_format}

Generate 5-8 comprehensive test cases covering happy path, negative, boundary, and edge cases.
Each test case MUST be traceable to a specific requirement or acceptance criterion."""

    def _build_api_prompt(self, image_block, epic_block, story_block, output_format, story_data) -> str:
        return f"""You are a backend QA expert generating API + Database validation test cases.
Your task is to generate API test cases ONLY based on the provided inputs and attachments.

=== STRICT RULES (MANDATORY) ===
1. Do NOT assume any API schema, endpoint, or DB mapping not explicitly described.
2. If schema, endpoint, or DB mapping is missing → mark "Assumption Required" in comments.
3. Attachments (Swagger/OpenAPI, JSON payloads, DB schema) override text descriptions.
4. Always validate API response against the expected schema from the requirement.
5. Every test step MUST be directly traceable to a requirement or acceptance criterion.
6. Do NOT hallucinate endpoints, field names, status codes, or DB tables not in the requirement.
7. One action per test step. One expected result per test step.

=== FOCUS AREAS ===
- API functional validation (CRUD operations, business logic)
- Request/response schema validation (field types, required vs optional)
- HTTP status codes (200, 201, 400, 401, 403, 404, 500)
- Database validation (data consistency between API response and DB)
- Negative scenarios (invalid payload, missing fields, wrong types, auth issues)
- Security (SQL injection payloads, XSS payloads, auth bypass attempts)
- Boundary testing (min/max values, empty strings, oversized payloads)
- Data integrity (referential integrity, cascading operations)

=== PRE-CONDITION RULES ===
Every test case pre-condition MUST include (when applicable):
- API endpoint is reachable
- Auth token available (if required)
- DB access available (read/write)
- Required records exist in DB
- Environment configured (QA/UAT)

=== TEST DATA RULES ===
- Use sample payloads from the requirement or attachments.
- Must include: valid payload, invalid payload (missing fields, wrong types), boundary values.
- Include malicious inputs where security testing applies:
  - SQL injection: ' OR 1=1--
  - XSS: <script>alert(1)</script>
{image_block}
{epic_block}
{story_block}
{output_format}

Generate 5-8 comprehensive test cases covering happy path, negative, security, boundary, and error scenarios.
Each test case MUST be traceable to a specific requirement or acceptance criterion."""

    def _build_integration_prompt(self, image_block, epic_block, story_block, output_format, story_data) -> str:
        return f"""You are a QA architect generating end-to-end integration test cases.
Your task is to generate integration test cases ONLY based on the provided inputs and attachments.

=== STRICT RULES (MANDATORY) ===
1. Do NOT assume integrations, systems, or data flows not explicitly defined in the requirement.
2. Trace data across each system step-by-step (UI → API → DB → External systems).
3. Attachments (workflow diagrams, sequence diagrams, API specs) override text descriptions.
4. If any integration step is unclear → mark "Assumption Required" in comments.
5. Every test step MUST be directly traceable to a requirement or acceptance criterion.
6. Do NOT hallucinate system names, service endpoints, or data mappings not in the requirement.
7. One action per test step. One expected result per test step.

=== FOCUS AREAS ===
- Full workflow validation (UI → API → DB → External systems)
- Data consistency across all systems in the flow
- Event triggers and async flows (message queues, webhooks, callbacks)
- Error propagation (how failures in one system affect others)
- Retry/rollback behavior (transaction integrity, compensation logic)
- Security across layers (auth propagation, data leakage between services)

=== PRE-CONDITION RULES ===
Every test case pre-condition MUST include (when applicable):
- All systems available (UI, API, DB, external)
- User roles configured across systems
- Required data seeded in all systems
- Integration endpoints active and reachable
- Message queues/events configured (if applicable)

=== TEST DATA RULES ===
- Use end-to-end sample data from the requirement or attachments.
- Include unique identifiers (userId, orderId, transactionId).
- Must cover: valid flow data, partial failure data, boundary data, duplicate data.
{image_block}
{epic_block}
{story_block}
{output_format}

Generate 5-8 comprehensive test cases covering happy path, partial failure, rollback, and cross-system consistency.
Each test case MUST be traceable to a specific requirement or acceptance criterion."""
    
    def generate_test_cases_with_llm(self, prompt: str, image_paths: List[str] = None) -> List[ZephyrTestCase]:
        """Generate test cases using OpenAI API with optional image support"""
        if not OPENAI_API_KEY:
            return self.generate_test_cases_template_based(prompt)
        
        # ── Rate limiting / token budget check ────────────────────────────
        budget = int(os.getenv("TOKEN_BUDGET_PER_SESSION", "0")) or TOKEN_BUDGET_PER_SESSION
        if budget > 0 and self._session_usage["total_tokens"] >= budget:
            print(f"⚠️  Token budget exceeded ({self._session_usage['total_tokens']:,}/{budget:,}). Falling back to templates.")
            return self.generate_test_cases_template_based(prompt)

        try:
            headers = {
                "Authorization": f"Bearer {OPENAI_API_KEY}",
                "Content-Type": "application/json"
            }
            
            # Build messages array
            messages = [
                {
                    "role": "system",
                    "content": "You are a QA expert who generates comprehensive test cases. Return only valid JSON arrays as requested."
                }
            ]
            
            # If images are provided, use vision model and multimodal format
            if image_paths and len(image_paths) > 0 and ENABLE_IMAGE_ANALYSIS:
                print(f"    📸 Analyzing {len(image_paths)} image(s) for better test case generation...")
                
                # Build content array with text and images
                content = [{"type": "text", "text": prompt}]
                
                for img_path in image_paths[:5]:  # Limit to 5 images max
                    # Check if it's a URL or local file
                    if img_path.startswith('http://') or img_path.startswith('https://'):
                        content.append({
                            "type": "image_url",
                            "image_url": {"url": img_path}
                        })
                    else:
                        # Encode local image to base64
                        base64_image = self.encode_image_to_base64(img_path)
                        if base64_image:
                            # Determine image mime type
                            ext = os.path.splitext(img_path)[1].lower()
                            mime_type = {
                                '.png': 'image/png',
                                '.jpg': 'image/jpeg',
                                '.jpeg': 'image/jpeg',
                                '.gif': 'image/gif',
                                '.webp': 'image/webp'
                            }.get(ext, 'image/png')
                            
                            content.append({
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:{mime_type};base64,{base64_image}"
                                }
                            })
                
                messages.append({
                    "role": "user",
                    "content": content
                })
                
                model = OPENAI_VISION_MODEL  # Use vision-capable model
            else:
                messages.append({
                    "role": "user", 
                    "content": prompt
                })
                model = OPENAI_MODEL
            
            payload = {
                "model": model,
                "messages": messages,
                "temperature": 0.3,
                "max_tokens": 4000
            }
            
            response = requests.post(
                "https://api.openai.com/v1/chat/completions",
                headers=headers,
                json=payload,
                timeout=120  # Increased timeout for vision API
            )
            
            if response.status_code == 200:
                result = response.json()

                # ── Track token usage for cost dashboard ──────────────────
                usage = result.get("usage", {})
                self._last_usage = {
                    "model": model,
                    "prompt_tokens": usage.get("prompt_tokens", 0),
                    "completion_tokens": usage.get("completion_tokens", 0),
                    "total_tokens": usage.get("total_tokens", 0),
                }
                # Accumulate for the session
                if not hasattr(self, "_session_usage"):
                    self._session_usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "api_calls": 0}
                self._session_usage["prompt_tokens"] += self._last_usage["prompt_tokens"]
                self._session_usage["completion_tokens"] += self._last_usage["completion_tokens"]
                self._session_usage["total_tokens"] += self._last_usage["total_tokens"]
                self._session_usage["api_calls"] += 1

                # Log to audit trail
                try:
                    from audit_logger import audit
                    audit.log(
                        "openai_usage",
                        user="system",
                        model=model,
                        prompt_tokens=self._last_usage["prompt_tokens"],
                        completion_tokens=self._last_usage["completion_tokens"],
                        total_tokens=self._last_usage["total_tokens"],
                    )
                except Exception:
                    pass

                content = result['choices'][0]['message']['content'].strip()
                
                # Clean up the response to extract JSON
                if content.startswith('```json'):
                    content = content[7:-3]
                elif content.startswith('```'):
                    content = content[3:-3]
                
                # Parse JSON response
                test_cases_data = json.loads(content)
                
                # Convert to ZephyrTestCase objects
                test_cases = []
                for tc_data in test_cases_data:
                    # Normalise test_steps: accept list-of-dicts or list-of-strings
                    raw_steps = tc_data.get('test_steps', [])
                    normalised_steps = []
                    for s in raw_steps:
                        if isinstance(s, dict):
                            normalised_steps.append({
                                "step": s.get("step", ""),
                                "expected_result": s.get("expected_result", ""),
                            })
                        elif isinstance(s, str):
                            normalised_steps.append({"step": s, "expected_result": ""})

                    # Normalise tags
                    raw_tags = tc_data.get('tags', '')
                    if isinstance(raw_tags, str):
                        tags_list = [t.strip() for t in raw_tags.split(',') if t.strip()]
                    elif isinstance(raw_tags, list):
                        tags_list = raw_tags
                    else:
                        tags_list = []

                    test_case = ZephyrTestCase(
                        tc_id=tc_data.get('tc_id', ''),
                        tc_title=tc_data.get('tc_title', ''),
                        tc_description=tc_data.get('tc_description', ''),
                        test_data=json.dumps(tc_data.get('test_data', {})),
                        test_steps=normalised_steps,
                        expected_result=tc_data.get('expected_result', ''),
                        test_type=tc_data.get('test_type', 'Positive'),
                        tags=tags_list,
                        source_jira_key=tc_data.get('source_jira_key', ''),
                        priority=tc_data.get('priority', 'Medium')
                    )
                    test_cases.append(test_case)
                
                return test_cases
                
            else:
                print(f"OpenAI API error: {response.status_code} - {response.text}")
                return self.generate_test_cases_template_based(prompt)
                
        except Exception as e:
            print(f"Error generating test cases with LLM: {e}")
            return self.generate_test_cases_template_based(prompt)
    
    def generate_test_cases_template_based(self, prompt: str) -> List[ZephyrTestCase]:
        """Fallback method to generate test cases using templates when LLM is not available"""
        # Extract story key from prompt
        story_key_match = prompt.split("Story Key: ")[1].split("\n")[0] if "Story Key: " in prompt else "UNKNOWN"
        story_title_match = prompt.split("Story Title: ")[1].split("\n")[0] if "Story Title: " in prompt else "Unknown Story"
        
        # Template-based test cases
        template_test_cases = [
            ZephyrTestCase(
                tc_id=f"TC_{story_key_match.replace('-', '_')}_001",
                tc_title=f"Verify {story_title_match} - Happy Path",
                tc_description=f"Template-generated positive test case for {story_key_match} - {story_title_match}",
                test_data='{"example": "test_data"}',
                test_steps=[
                    {"step": "Navigate to the relevant page/section", "expected_result": "Page loads successfully"},
                    {"step": "Perform the main action described in the user story", "expected_result": "Action completes without errors"},
                    {"step": "Verify the expected behavior occurs", "expected_result": "System behaves as expected per acceptance criteria"}
                ],
                expected_result="System behaves as expected per acceptance criteria",
                test_type="Positive",
                tags=[story_key_match.lower(), "template", "positive"],
                source_jira_key=story_key_match,
                priority="Medium"
            ),
            ZephyrTestCase(
                tc_id=f"TC_{story_key_match.replace('-', '_')}_002",
                tc_title=f"Verify {story_title_match} - Error Handling",
                tc_description=f"Template-generated negative test case for {story_key_match} - {story_title_match}",
                test_data='{"example": "invalid_data"}',
                test_steps=[
                    {"step": "Navigate to the relevant page/section", "expected_result": "Page loads successfully"},
                    {"step": "Perform the main action with invalid/missing input", "expected_result": "System rejects invalid input"},
                    {"step": "Verify appropriate error handling occurs", "expected_result": "Error message is displayed to user"}
                ],
                expected_result="System handles errors gracefully with appropriate messaging",
                test_type="Negative",
                tags=[story_key_match.lower(), "template", "negative", "error"],
                source_jira_key=story_key_match,
                priority="Medium"
            )
        ]
        
        return template_test_cases
    
    def create_confluence_requirement_prompt(self, req_data: Dict, include_image_instruction: bool = False, test_type: str = "ui") -> str:
        """Create a structured prompt for a Confluence-sourced requirement"""
        req_id    = req_data.get("key", "REQ-???")
        title     = req_data.get("summary", req_data.get("title", ""))
        desc      = req_data.get("description", "")
        ac_text   = req_data.get("acceptance_criteria", "")
        page_url  = req_data.get("source_page_url", "")

        image_block = ""
        if include_image_instruction:
            image_block = """
=== IMAGE CONTEXT ===
The attached images show UI screenshots, wireframes, or mockups for this feature.
- Extract UI elements, labels, fields, buttons and navigation from images.
- Use EXACT labels/messages shown in attachments.
- If conflict exists → prioritize: Attachments > Acceptance Criteria > Description.
- If any image content is unclear → flag in Comments as "Assumption Required".
"""

        # ── Type-specific system role & rules ──────────────────────────────
        if test_type == "api":
            role_line = "You are a backend QA expert generating API + Database validation test cases."
            strict_rules = """=== STRICT RULES (MANDATORY) ===
1. Do NOT assume any API schema, endpoint, or DB mapping not explicitly described.
2. If schema, endpoint, or DB mapping is missing → mark "Assumption Required" in comments.
3. Attachments override text descriptions.
4. Always validate API response against the expected schema from the requirement.
5. Every test step MUST be directly traceable to a requirement or acceptance criterion.
6. Do NOT hallucinate endpoints, field names, status codes, or DB tables not in the requirement.
7. One action per test step. One expected result per test step."""
            focus = """=== FOCUS AREAS ===
- API functional validation (CRUD, business logic)
- Request/response schema validation
- HTTP status codes (200, 201, 400, 401, 403, 404, 500)
- Database validation (data consistency)
- Negative scenarios (invalid payload, auth issues)
- Security (SQL injection, XSS, auth bypass)
- Boundary testing (min/max, empty, oversized)"""
        elif test_type == "integration":
            role_line = "You are a QA architect generating end-to-end integration test cases."
            strict_rules = """=== STRICT RULES (MANDATORY) ===
1. Do NOT assume integrations or data flows not explicitly defined in the requirement.
2. Trace data across each system step-by-step (UI → API → DB → External).
3. Attachments override text descriptions.
4. If any integration step is unclear → mark "Assumption Required" in comments.
5. Every test step MUST be directly traceable to a requirement or acceptance criterion.
6. Do NOT hallucinate system names, service endpoints, or data mappings not in the requirement.
7. One action per test step. One expected result per test step."""
            focus = """=== FOCUS AREAS ===
- Full workflow validation (UI → API → DB → External)
- Data consistency across systems
- Event triggers and async flows
- Error propagation and retry/rollback
- Security across layers"""
        else:
            role_line = "You are a senior QA test-case generator specialized in UI testing."
            strict_rules = """=== STRICT RULES (MANDATORY) ===
1. Do NOT assume or infer any behavior not explicitly described in the requirement.
2. Do NOT infer backend/API logic — focus ONLY on UI behavior observable by the user.
3. If any data is missing or ambiguous → add "Assumption Required" in the comments field.
4. Attachments are PRIMARY source of truth over text descriptions.
5. If a conflict exists → prioritize: Attachments > Acceptance Criteria > Description.
6. Every test step MUST be directly traceable to a requirement or acceptance criterion.
7. Do NOT hallucinate UI elements, field names, labels, or validation messages not in the requirement.
8. One action per test step. One expected result per test step."""
            focus = """=== FOCUS AREAS ===
- Functional UI behavior (forms, buttons, navigation, workflows)
- UX validation (labels, alignment, flows, error messages)
- Accessibility (keyboard navigation, ARIA roles, screen reader labels)
- Responsive behavior (Mobile, Tablet, Desktop)
- Edge & boundary inputs
- Negative validation scenarios"""

        prompt = f"""{role_line}
Your task is to generate test cases ONLY based on the provided inputs and attachments.

{strict_rules}

{focus}
{image_block}

=== REQUIREMENT INFORMATION ===
Requirement ID : {req_id}
Title          : {title}
Source (URL)   : {page_url if page_url else "Confluence page"}

Description:
{desc}

Acceptance Criteria:
{ac_text if ac_text else "(See description above)"}

=== PRE-CONDITION RULES ===
Every test case pre-condition MUST include (when applicable):
- User role, Environment, Feature flags, Required data setup, Navigation state.

=== TEST DATA RULES ===
- Use ONLY data provided in the requirement or attachments.
- If test data is missing → use realistic placeholders AND mark "Assumption Required".

=== OUTPUT FORMAT ===
Return ONLY a valid JSON array with this exact structure:

[
  {{
    "tc_id": "TC_{req_id.replace('-', '_')}_001",
    "tc_title": "Verify [specific behavior from requirement] for {req_id}",
    "tc_description": "Test case derived from Confluence requirement {req_id} - {title}.",
    "test_data": {{"example_field": "example_value"}},
    "test_steps": [
      {{"step": "Step 1 — action", "expected_result": "Expected outcome for step 1"}},
      {{"step": "Step 2 — verify", "expected_result": "Expected outcome for step 2"}}
    ],
    "expected_result": "System behaves as described in requirement {req_id}.",
    "test_type": "{test_type.capitalize()}",
    "tags": "confluence,{req_id.lower()},{test_type}",
    "priority": "Medium",
    "comments": ""
  }}
]

Generate 5-8 comprehensive test cases covering different scenarios and edge cases.
Each test case MUST be traceable to a specific requirement or acceptance criterion.
"""
        return prompt

    def process_confluence_requirements(
        self,
        requirements: List[Dict],
        label: str = "CONF",
        image_paths: Optional[List[str]] = None,
    ) -> Dict:
        """Generate test cases from a list of Confluence requirements (no JIRA epic needed)."""
        print(f"Processing {len(requirements)} Confluence requirement(s)…")

        all_test_cases: List[ZephyrTestCase] = []
        generation_report = {
            "epic_key": label,
            "epic_title": f"Confluence Requirements ({label})",
            "user_stories_processed": len(requirements),
            "test_cases_generated": 0,
            "generation_timestamp": datetime.now().isoformat(),
            "test_cases": [],
        }

        # Re-read TEST_TYPES at runtime
        active_test_types = [t.strip() for t in os.getenv("TEST_TYPES", "ui").split(",") if t.strip()] or ["ui"]

        for req in requirements:
            req_id = req.get("key", "REQ")
            print(f"  Generating test cases for Confluence requirement: {req_id}")
            for ttype in active_test_types:
                print(f"    🧪 Generating {ttype.upper()} test cases for {req_id}")
                prompt = self.create_confluence_requirement_prompt(
                    req, include_image_instruction=bool(image_paths), test_type=ttype
                )
                tcs = self.generate_test_cases_with_llm(prompt, image_paths or [])
                for tc in tcs:
                    tc.source_jira_key = req_id
                all_test_cases.extend(tcs)
                generation_report["test_cases"].extend(
                    [
                        {
                            "tc_id": tc.tc_id,
                            "tc_title": tc.tc_title,
                            "source_story": tc.source_jira_key,
                            "test_type": tc.test_type,
                        }
                        for tc in tcs
                    ]
                )

        generation_report["test_cases_generated"] = len(all_test_cases)

        csv_file    = self.save_test_cases_to_csv(all_test_cases, label)
        json_file   = self.save_test_cases_to_json(all_test_cases, label)
        report_file = self.save_generation_report(generation_report, label)

        try:
            if ENABLE_HYBRID_COVERAGE:
                coverage_reports = self.generate_hybrid_coverage_analysis(
                    report_file, json_file, label, all_test_cases
                )
            else:
                from coverage_analyzer import generate_coverage_analysis
                coverage_reports = generate_coverage_analysis(report_file, json_file, label)
            generation_report["coverage_reports"] = coverage_reports
        except Exception as exc:
            print(f"⚠️  Coverage analysis skipped: {exc}")
            coverage_reports = {}

        print(f"Generated {len(all_test_cases)} test cases from Confluence requirements.")
        return {
            "test_cases": all_test_cases,
            "test_cases_file": json_file,
            "test_cases_csv": csv_file,
            "generation_report_file": report_file,
            "coverage_reports": generation_report.get("coverage_reports", {}),
            "report": generation_report,
        }

    def create_e2e_test_case_prompt(self, epic_data: Dict, story_sequence: List[Dict]) -> str:
        """Create prompt for generating end-to-end test scenarios across multiple user stories"""
        
        story_keys = [s['key'] for s in story_sequence]
        story_titles = [s['title'] for s in story_sequence]
        
        prompt = f"""You are a QA architect generating end-to-end integration test cases.
Your task is to generate E2E test scenarios ONLY based on the provided epic and user stories below.

=== STRICT RULES (MANDATORY) ===
1. Do NOT assume integrations, systems, or data flows not explicitly defined in the requirements.
2. Trace data across each system/story step-by-step.
3. Every test step MUST be directly traceable to a specific user story or acceptance criterion.
4. Do NOT hallucinate system names, service endpoints, UI elements, or data mappings not in the requirements.
5. If any integration step or data flow is unclear → mark "Assumption Required" in comments.
6. One action per test step. One expected result per test step.
7. Do NOT infer behaviors not described in the acceptance criteria.

=== FOCUS AREAS ===
- Full workflow validation across all {len(story_sequence)} user stories in sequence
- Data consistency and state persistence across features
- Error propagation and recovery scenarios
- Retry/rollback behavior where applicable
- Security across layers (auth propagation, data leakage)

=== EPIC INFORMATION ===
Epic Key: {epic_data['key']}
Epic Title: {epic_data['title']}
Epic Description: {epic_data['description']}

=== USER STORY SEQUENCE (E2E Flow) ===
"""
        
        for i, story in enumerate(story_sequence, 1):
            prompt += f"""
Story {i}: {story['key']} - {story['title']}
Description: {story['description']}
Priority: {story.get('priority', 'Medium')}

Acceptance Criteria:
"""
            for j, ac in enumerate(story.get('acceptance_criteria', []), 1):
                prompt += f"  {i}.{j}. {ac['scenario']}\n"
                if ac['raw_text']:
                    prompt += f"       {ac['raw_text']}\n"
            prompt += "\n"
        
        prompt += f"""
=== PRE-CONDITION RULES ===
Every test case pre-condition MUST include (when applicable):
- All systems available (UI, API, DB, external)
- User roles configured across systems
- Required data seeded
- Integration endpoints active
- Message queues/events configured (if applicable)

=== TEST DATA RULES ===
- Use ONLY data from the requirements or acceptance criteria.
- Include unique identifiers (userId, orderId, transactionId).
- Must cover: valid flow data, partial failure data, boundary data.
- If test data is missing → use realistic placeholders AND mark "Assumption Required".

=== OUTPUT FORMAT ===
Return ONLY a valid JSON array with this structure:

[
  {{
    "tc_id": "TC_E2E_{epic_data['key'].replace('-', '_')}_001",
    "tc_title": "E2E: [specific workflow from requirement]",
    "tc_description": "End-to-end test scenario covering {', '.join(story_keys)}. Validates complete user workflow.",
    "test_data": {{
      "user": {{"email": "testuser@example.com", "name": "Test User"}},
      "test_scenario": "complete_workflow"
    }},
    "test_steps": [
      {{"step": "Step 1: [Story {story_keys[0]}] Action description", "expected_result": "Expected state after this action"}},
      {{"step": "Step 2: Verify intermediate state", "expected_result": "Intermediate state is correct"}}
    ],
    "expected_result": "User successfully completes the entire workflow. All data is persisted correctly.",
    "test_type": "E2E",
    "tags": "e2e,integration,workflow,{','.join([s.lower() for s in story_keys])}",
    "priority": "High",
    "comments": ""
  }}
]

Generate 2-3 comprehensive E2E test scenarios.
Each test case MUST be traceable to specific user stories and acceptance criteria.
"""
        
        return prompt
    
    def generate_e2e_test_cases(self, epic_data: Dict, all_stories: List[Dict]) -> List[ZephyrTestCase]:
        """Generate end-to-end test scenarios that span multiple user stories"""
        if not GENERATE_E2E_TESTS or len(all_stories) < E2E_MIN_STORIES:
            return []
        
        print(f"\n🔗 Generating End-to-End Test Scenarios...")
        print(f"   Stories available: {len(all_stories)}")
        
        e2e_test_cases = []
        
        # Strategy 1: Sequential flow (stories in order)
        if len(all_stories) >= E2E_MIN_STORIES:
            sequence_length = min(len(all_stories), E2E_MAX_STORIES)
            story_sequence = all_stories[:sequence_length]
            
            print(f"   Generating E2E scenario covering {len(story_sequence)} stories in sequence...")
            prompt = self.create_e2e_test_case_prompt(epic_data, story_sequence)
            e2e_cases = self.generate_test_cases_with_llm(prompt)
            
            # Mark as E2E and add compound source
            for tc in e2e_cases:
                tc.test_type = "E2E"
                tc.source_jira_key = ','.join([s['key'] for s in story_sequence])
                tc.tags.append('e2e')
                tc.tags.append('integration')
            
            e2e_test_cases.extend(e2e_cases)
        
        # Strategy 2: User role-based flow (if stories have different priorities/types)
        # Group stories by common themes and generate cross-cutting E2E tests
        
        print(f"   ✅ Generated {len(e2e_test_cases)} E2E test scenarios")
        return e2e_test_cases
    
    def process_epic_to_test_cases(
        self,
        epic_key: str,
        extra_stories: Optional[List[Dict]] = None,
    ) -> Dict:
        """Main method to process an epic and generate all test cases.

        Args:
            epic_key:      JIRA epic key (e.g. ``CS-1``).
            extra_stories: Optional list of Confluence requirement dicts
                           (same shape as ``ConfluenceRequirement.to_story_dict()``).
                           These are processed *in addition* to JIRA stories.
        """
        print(f"Processing epic {epic_key} for test case generation...")

        # Extract epic and user story information
        epic_story_data = self.extractor.extract_epic_and_stories(epic_key)

        # Merge Confluence requirements as additional "stories"
        jira_stories = epic_story_data['user_stories']
        confluence_stories: List[Dict] = extra_stories or []
        if confluence_stories:
            print(f"  + {len(confluence_stories)} Confluence requirement(s) will augment generation.")

        all_test_cases = []
        generation_report = {
            "epic_key": epic_key,
            "epic_title": epic_story_data['epic']['title'],
            "user_stories_processed": len(jira_stories) + len(confluence_stories),
            "test_cases_generated": 0,
            "generation_timestamp": datetime.now().isoformat(),
            "test_cases": []
        }

        # ── JIRA stories ─────────────────────────────────────────────────────
        # Re-read TEST_TYPES at runtime (may be set by app.py just before calling)
        active_test_types = [t.strip() for t in os.getenv("TEST_TYPES", "ui").split(",") if t.strip()] or ["ui"]

        for story in jira_stories:
            print(f"  Generating test cases for story: {story['key']}")
            
            # Find images for this story
            story_images = []
            if ENABLE_IMAGE_ANALYSIS:
                story_images = self.find_story_images(story['key'])
                if story_images:
                    print(f"    📸 Found {len(story_images)} image(s) for {story['key']}")
            
            # Generate test cases for each selected test type
            for ttype in active_test_types:
                print(f"    🧪 Generating {ttype.upper()} test cases for {story['key']}")
                prompt = self.create_test_case_prompt(
                    epic_story_data['epic'], 
                    story, 
                    include_image_instruction=len(story_images) > 0,
                    test_type=ttype,
                )
                
                story_test_cases = self.generate_test_cases_with_llm(prompt, story_images)
                
                for tc in story_test_cases:
                    tc.source_jira_key = story['key']
                
                all_test_cases.extend(story_test_cases)
                generation_report["test_cases"].extend([
                    {
                        "tc_id": tc.tc_id,
                        "tc_title": tc.tc_title,
                        "source_story": tc.source_jira_key,
                        "test_type": tc.test_type
                    } for tc in story_test_cases
                ])
        
        # Generate E2E test scenarios
        if GENERATE_E2E_TESTS and len(jira_stories) >= E2E_MIN_STORIES:
            e2e_test_cases = self.generate_e2e_test_cases(
                epic_story_data['epic'],
                jira_stories
            )
            all_test_cases.extend(e2e_test_cases)
            generation_report["test_cases"].extend([
                {
                    "tc_id": tc.tc_id,
                    "tc_title": tc.tc_title,
                    "source_story": tc.source_jira_key,
                    "test_type": tc.test_type
                } for tc in e2e_test_cases
            ])

        # ── Confluence requirements (extra_stories) ───────────────────────────
        for req in confluence_stories:
            req_id = req.get("key", "REQ")
            print(f"  Generating test cases for Confluence requirement: {req_id}")
            for ttype in active_test_types:
                print(f"    🧪 Generating {ttype.upper()} test cases for {req_id}")
                conf_prompt = self.create_confluence_requirement_prompt(req, test_type=ttype)
                conf_tcs = self.generate_test_cases_with_llm(conf_prompt, [])
                for tc in conf_tcs:
                    tc.source_jira_key = req_id
                all_test_cases.extend(conf_tcs)
                generation_report["test_cases"].extend([
                    {
                        "tc_id": tc.tc_id,
                        "tc_title": tc.tc_title,
                        "source_story": tc.source_jira_key,
                        "test_type": tc.test_type,
                        "source": "confluence",
                    } for tc in conf_tcs
                ])
        
        generation_report["test_cases_generated"] = len(all_test_cases)
        
        # Save test cases to files
        csv_file = self.save_test_cases_to_csv(all_test_cases, epic_key)
        json_file = self.save_test_cases_to_json(all_test_cases, epic_key)
        report_file = self.save_generation_report(generation_report, epic_key)
        
        # Generate coverage analysis and traceability matrix
        try:
            if ENABLE_HYBRID_COVERAGE:
                print(f"🤖 Generating hybrid coverage analysis (AI + Formula)...")
                coverage_reports = self.generate_hybrid_coverage_analysis(report_file, json_file, epic_key, all_test_cases)
            else:
                print(f"📊 Generating formula-based coverage analysis...")
                from coverage_analyzer import generate_coverage_analysis
                coverage_reports = generate_coverage_analysis(report_file, json_file, epic_key)
            
            generation_report["coverage_reports"] = coverage_reports
            
        except ImportError:
            print("ℹ️  Coverage analyzer not available. Skipping coverage analysis.")
        except Exception as e:
            print(f"⚠️  Could not generate coverage analysis: {e}")
            # Fallback to formula-based if hybrid fails
            if ENABLE_HYBRID_COVERAGE:
                try:
                    print("🔄 Falling back to formula-based coverage analysis...")
                    from coverage_analyzer import generate_coverage_analysis
                    coverage_reports = generate_coverage_analysis(report_file, json_file, epic_key)
                    generation_report["coverage_reports"] = coverage_reports
                except Exception as fallback_error:
                    print(f"⚠️  Fallback coverage analysis also failed: {fallback_error}")
        
        print(f"Generated {len(all_test_cases)} test cases for epic {epic_key}")
        return {
            "test_cases": all_test_cases,
            "test_cases_file": json_file,
            "test_cases_csv": csv_file,
            "generation_report_file": report_file,
            "coverage_reports": generation_report.get("coverage_reports", {}),
            "report": generation_report
        }
    
    def save_test_cases_to_csv(self, test_cases: List[ZephyrTestCase], epic_key: str) -> str:
        """Save test cases to CSV format compatible with Zephyr import"""
        timestamp = datetime.now().strftime("%Y%m%dT%H%M%SZ")
        filename = f"test_cases_{epic_key.replace('-', '_')}_{timestamp}.csv"
        filepath = os.path.join(OUT_DIR, filename)
        
        with open(filepath, 'w', newline='', encoding='utf-8') as csvfile:
            fieldnames = [
                'jira_key', 'title', 'description', 'testdata', 'steps', 
                'expected', 'type', 'tags', 'zephyr_id_if_exists'
            ]
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            
            for tc in test_cases:
                # Serialise steps: list-of-dicts → numbered text for CSV readability
                steps_text = []
                for i, s in enumerate(tc.test_steps, 1):
                    if isinstance(s, dict):
                        steps_text.append(f"{i}. {s.get('step', '')} [Expected: {s.get('expected_result', '')}]")
                    else:
                        steps_text.append(f"{i}. {s}")
                writer.writerow({
                    'jira_key': tc.source_jira_key,
                    'title': tc.tc_title,
                    'description': tc.tc_description,
                    'testdata': tc.test_data,
                    'steps': json.dumps(tc.test_steps),
                    'expected': tc.expected_result,
                    'type': tc.test_type,
                    'tags': ','.join(tc.tags),
                    'zephyr_id_if_exists': ''  # Empty for new test cases
                })
        
        print(f"Test cases saved to CSV: {filepath}")
        return filepath
    
    def save_test_cases_to_json(self, test_cases: List[ZephyrTestCase], epic_key: str) -> str:
        """Save test cases to JSON format for detailed view"""
        timestamp = datetime.now().strftime("%Y%m%dT%H%M%SZ")
        filename = f"test_cases_{epic_key.replace('-', '_')}_{timestamp}.json"
        filepath = os.path.join(OUT_DIR, filename)
        
        test_cases_data = []
        for tc in test_cases:
            test_cases_data.append({
                "tc_id": tc.tc_id,
                "tc_title": tc.tc_title,
                "tc_description": tc.tc_description,
                "test_data": json.loads(tc.test_data) if tc.test_data else {},
                "test_steps": tc.test_steps,
                "expected_result": tc.expected_result,
                "test_type": tc.test_type,
                "tags": tc.tags,
                "source_jira_key": tc.source_jira_key,
                "priority": tc.priority
            })
        
        with open(filepath, 'w', encoding='utf-8') as jsonfile:
            json.dump(test_cases_data, jsonfile, indent=2, ensure_ascii=False)
        
        print(f"Test cases saved to JSON: {filepath}")
        return filepath
    
    def save_generation_report(self, report: Dict, epic_key: str) -> str:
        """Save generation report"""
        timestamp = datetime.now().strftime("%Y%m%dT%H%M%SZ")
        filename = f"generation_report_{epic_key.replace('-', '_')}_{timestamp}.json"
        filepath = os.path.join(OUT_DIR, filename)
        
        with open(filepath, 'w', encoding='utf-8') as jsonfile:
            json.dump(report, jsonfile, indent=2, ensure_ascii=False)
        
        print(f"Generation report saved: {filepath}")
        return filepath
    
    def generate_hybrid_coverage_analysis(self, report_file: str, json_file: str, epic_key: str, test_cases: List[ZephyrTestCase]) -> Dict:
        """Generate coverage analysis using hybrid AI + Formula approach"""
        try:
            from hybrid_coverage_tester import HybridCoverageTester
            
            print(f"   🔧 Initializing hybrid analyzer (AI weight: {HYBRID_AI_WEIGHT*100:.0f}%)...")
            
            # Initialize hybrid analyzer with configuration
            analyzer = HybridCoverageTester(
                ai_weight=HYBRID_AI_WEIGHT,
                enable_ai=bool(OPENAI_API_KEY)
            )
            
            # Load test data for analysis
            test_data = analyzer.load_test_data(json_file, report_file)
            
            # Analyze each requirement
            hybrid_results = []
            total_requirements = len(test_data['requirements'])
            
            print(f"   🧮 Analyzing {total_requirements} requirements with hybrid approach...")
            
            # Handle case when there are no requirements
            if total_requirements == 0:
                print(f"   ⚠️  No requirements found. Skipping hybrid analysis...")
                raise ValueError("No requirements found for hybrid analysis")
            
            for i, (req_id, requirement) in enumerate(test_data['requirements'].items(), 1):
                print(f"   [{i}/{total_requirements}] {req_id}...", end=" ")
                
                result = analyzer.analyze_requirement_coverage(requirement, requirement['test_cases'])
                hybrid_results.append(result)
                
                print(f"Hybrid: {result.hybrid_score:.1f}% ({result.analysis_type})")
            
            # Calculate summary statistics (with zero-division protection)
            avg_hybrid_score = sum(r.hybrid_score for r in hybrid_results) / len(hybrid_results) if hybrid_results else 0
            avg_formula_score = sum(r.formula_score for r in hybrid_results) / len(hybrid_results) if hybrid_results else 0
            ai_results = [r for r in hybrid_results if r.ai_score is not None]
            avg_ai_score = sum(r.ai_score for r in ai_results) / len(ai_results) if ai_results else 0
            
            # Create comprehensive report
            hybrid_coverage_report = {
                "analysis_type": "hybrid",
                "configuration": {
                    "ai_weight": HYBRID_AI_WEIGHT,
                    "formula_weight": 1.0 - HYBRID_AI_WEIGHT,
                    "ai_enabled": bool(OPENAI_API_KEY)
                },
                "summary": {
                    "total_requirements": len(hybrid_results),
                    "total_test_cases": sum(r.test_count for r in hybrid_results),
                    "average_hybrid_score": round(avg_hybrid_score, 1),
                    "average_formula_score": round(avg_formula_score, 1),
                    "average_ai_score": round(avg_ai_score, 1) if avg_ai_score > 0 else None,
                    "ai_success_rate": round((len(ai_results) / len(hybrid_results)) * 100, 1) if hybrid_results else 0,
                    "improvement_over_formula": round(avg_hybrid_score - avg_formula_score, 1)
                },
                "detailed_results": [
                    {
                        "requirement_id": r.requirement_id,
                        "requirement_title": r.requirement_title,
                        "test_count": r.test_count,
                        "formula_score": r.formula_score,
                        "ai_score": r.ai_score,
                        "hybrid_score": r.hybrid_score,
                        "analysis_type": r.analysis_type,
                        "confidence_level": r.confidence_level
                    } for r in hybrid_results
                ]
            }
            
            # Save hybrid results
            timestamp = datetime.now().strftime("%Y%m%dT%H%M%SZ")
            hybrid_filename = f"hybrid_coverage_analysis_{epic_key.replace('-', '_')}_{timestamp}.json"
            hybrid_filepath = os.path.join(OUT_DIR, hybrid_filename)
            
            with open(hybrid_filepath, 'w', encoding='utf-8') as f:
                json.dump(hybrid_coverage_report, f, indent=2, ensure_ascii=False)
            
            print(f"   ✅ Hybrid coverage analysis completed!")
            print(f"   📊 Average hybrid score: {avg_hybrid_score:.1f}% (vs {avg_formula_score:.1f}% formula-only)")
            if avg_ai_score > 0:
                print(f"   🤖 AI enhancement: +{avg_hybrid_score - avg_formula_score:.1f}% improvement")
            print(f"   💾 Hybrid results saved: {hybrid_filepath}")
            
            # Also generate traditional coverage analysis for comparison
            try:
                from coverage_analyzer import generate_coverage_analysis
                traditional_reports = generate_coverage_analysis(report_file, json_file, epic_key)
                
                # Combine reports
                combined_reports = {
                    "hybrid_analysis": hybrid_coverage_report,
                    "traditional_analysis": traditional_reports
                }
                return combined_reports
                
            except Exception as e:
                print(f"   ⚠️  Could not generate traditional coverage for comparison: {e}")
                return {"hybrid_analysis": hybrid_coverage_report}
            
        except ImportError:
            print(f"   ⚠️  Hybrid coverage analyzer not available. Falling back to formula-based...")
            from coverage_analyzer import generate_coverage_analysis
            return generate_coverage_analysis(report_file, json_file, epic_key)
        except Exception as e:
            print(f"   ❌ Hybrid coverage analysis failed: {e}")
            if HYBRID_FALLBACK_MODE == "formula_only":
                print(f"   🔄 Falling back to formula-based analysis...")
                from coverage_analyzer import generate_coverage_analysis
                return generate_coverage_analysis(report_file, json_file, epic_key)
            else:
                raise e

# Example usage and CLI interface
if __name__ == "__main__":
    generator = ZephyrTestCaseGenerator()
    
    print("=== Zephyr Enterprise Test Case Generator ===")
    print("This tool extracts information from Jira epics and generates")
    print("comprehensive test cases in Zephyr Enterprise format.\n")
    
    epic_key = input("Enter epic key (e.g., PROJ-123): ").strip()
    
    if epic_key:
        try:
            result = generator.process_epic_to_test_cases(epic_key)
            
            print(f"\n✅ Successfully generated {len(result['test_cases'])} test cases!")
            print(f"Files saved in: {OUT_DIR}")
            print("\nGenerated files:")
            print(f"  - CSV for Zephyr import: test_cases_{epic_key.replace('-', '_')}_*.csv")
            print(f"  - JSON for detailed view: test_cases_{epic_key.replace('-', '_')}_*.json") 
            print(f"  - Generation report: generation_report_{epic_key.replace('-', '_')}_*.json")
            
        except Exception as e:
            print(f"❌ Error generating test cases: {e}")
    else:
        print("No epic key provided. Exiting.")
