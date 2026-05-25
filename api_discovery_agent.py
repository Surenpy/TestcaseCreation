"""
api_discovery_agent.py — Q2A with AI V2.0
==========================================
Discovers and maps API contracts to test cases. Supports:
  - OpenAPI / Swagger 3.x (JSON or YAML, URL or file)
  - Postman Collection v2.1 (JSON file)
  - HAR archives (Chrome DevTools / Charles Proxy exports)

Outputs:
  - Structured API inventory (JSON)
  - AI-mapped endpoint ↔ acceptance criteria links
  - API-specific test cases (Zephyr-ready CSV)
  - Runnable pytest + requests test suite
  - Postman collection with assertions
  - HTML API coverage map
"""

import os
import re
import json
import uuid
import logging
from dataclasses import dataclass, field, asdict
from typing import Any, Optional
from urllib.parse import urljoin, urlparse
from datetime import datetime, timezone

import requests

# Optional imports — handled gracefully
try:
    import yaml
    YAML_AVAILABLE = True
except ImportError:
    YAML_AVAILABLE = False

try:
    from openai import OpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False

try:
    from faker import Faker
    _faker = Faker()
    FAKER_AVAILABLE = True
except ImportError:
    _faker = None
    FAKER_AVAILABLE = False

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------

@dataclass
class APIParameter:
    name: str
    location: str       # query | path | header | cookie
    required: bool
    param_type: str     # string | integer | boolean | array | object
    description: str
    example: Any = None
    enum_values: list = field(default_factory=list)


@dataclass
class APIEndpoint:
    endpoint_id: str
    method: str                         # GET POST PUT PATCH DELETE
    path: str                           # /api/v1/users/{id}
    summary: str
    description: str
    tags: list[str]
    parameters: list[APIParameter]
    request_content_type: str           # application/json | multipart/form-data | etc.
    request_body_schema: dict           # JSON schema
    request_body_example: dict          # Faker-generated example
    response_schemas: dict[str, dict]   # {status_code: schema}
    auth_required: bool
    auth_scheme: str                    # bearer | basic | apikey | oauth2
    deprecated: bool
    # AI-enriched
    matched_story_key: str              # e.g. SCRUM-42
    matched_ac_text: str                # acceptance criteria text
    test_scenarios: list[str]           # AI-generated scenario descriptions
    semantic_name: str                  # e.g. CreateUserAccount


@dataclass
class APIInventory:
    source_type: str                    # openapi | postman | har
    source_path: str
    base_url: str
    api_title: str
    api_version: str
    discovered_at: str
    total_endpoints: int
    endpoints: list[APIEndpoint] = field(default_factory=list)


@dataclass
class APITestCase:
    tc_id: str
    tc_title: str
    description: str
    method: str
    endpoint_path: str
    base_url: str
    request_headers: dict
    request_body: dict
    expected_status: int
    expected_response_fields: list[str]
    test_type: str                  # positive | negative | security | performance
    scenario: str                   # Happy_Path | Auth_Failure | Validation_Error | etc.
    tags: list[str]
    priority: str
    source_endpoint_id: str
    mapped_story_key: str


# ---------------------------------------------------------------------------
# OpenAPI / Swagger Parser
# ---------------------------------------------------------------------------

class OpenAPIParser:
    """Parses OpenAPI 3.x specs (JSON or YAML)."""

    AUTH_SCHEMES = {"bearerAuth", "BearerAuth", "Bearer", "JWT", "OAuth2", "ApiKey", "BasicAuth"}

    def parse(self, spec: dict, source_path: str) -> APIInventory:
        info = spec.get("info", {})
        servers = spec.get("servers", [{}])
        base_url = servers[0].get("url", "") if servers else ""

        # Resolve base_url against the source URL if it's relative
        if base_url.startswith("/") and source_path.startswith("http"):
            parsed = urlparse(source_path)
            base_url = f"{parsed.scheme}://{parsed.netloc}{base_url}"

        components = spec.get("components", {})
        schemas = components.get("schemas", {})
        security_schemes = components.get("securitySchemes", {})
        global_security = spec.get("security", [])
        paths = spec.get("paths", {})

        endpoints: list[APIEndpoint] = []
        for path, path_item in paths.items():
            for method in ("get", "post", "put", "patch", "delete", "head", "options"):
                op = path_item.get(method)
                if not op:
                    continue

                ep_id = f"{method.upper()}_{path.replace('/', '_').strip('_')}"
                parameters = self._parse_parameters(
                    path_item.get("parameters", []) + op.get("parameters", []),
                    schemas,
                )
                req_schema, req_example, req_ct = self._parse_request_body(op.get("requestBody", {}), schemas)
                response_schemas = self._parse_responses(op.get("responses", {}), schemas)
                auth_required, auth_scheme = self._detect_auth(
                    op.get("security", global_security), security_schemes
                )
                tags = op.get("tags", [])

                endpoints.append(APIEndpoint(
                    endpoint_id=ep_id,
                    method=method.upper(),
                    path=path,
                    summary=op.get("summary", ""),
                    description=op.get("description", ""),
                    tags=tags,
                    parameters=parameters,
                    request_content_type=req_ct,
                    request_body_schema=req_schema,
                    request_body_example=req_example,
                    response_schemas=response_schemas,
                    auth_required=auth_required,
                    auth_scheme=auth_scheme,
                    deprecated=op.get("deprecated", False),
                    matched_story_key="",
                    matched_ac_text="",
                    test_scenarios=[],
                    semantic_name="",
                ))

        return APIInventory(
            source_type="openapi",
            source_path=source_path,
            base_url=base_url,
            api_title=info.get("title", "API"),
            api_version=info.get("version", "1.0"),
            discovered_at=datetime.now(timezone.utc).isoformat(),
            total_endpoints=len(endpoints),
            endpoints=endpoints,
        )

    def _resolve_ref(self, obj: dict, schemas: dict) -> dict:
        """Follow $ref pointers one level deep."""
        if "$ref" in obj:
            ref_path = obj["$ref"].split("/")[-1]
            return schemas.get(ref_path, obj)
        return obj

    def _parse_parameters(self, params: list, schemas: dict) -> list[APIParameter]:
        result = []
        for p in params:
            p = self._resolve_ref(p, schemas)
            schema = p.get("schema", {})
            result.append(APIParameter(
                name=p.get("name", ""),
                location=p.get("in", "query"),
                required=p.get("required", False),
                param_type=schema.get("type", "string"),
                description=p.get("description", ""),
                example=p.get("example") or schema.get("example"),
                enum_values=schema.get("enum", []),
            ))
        return result

    def _parse_request_body(self, rb: dict, schemas: dict) -> tuple[dict, dict, str]:
        if not rb:
            return {}, {}, ""
        content = rb.get("content", {})
        for ct in ("application/json", "multipart/form-data", "application/x-www-form-urlencoded"):
            if ct in content:
                media = content[ct]
                schema = self._resolve_ref(media.get("schema", {}), schemas)
                example = media.get("example") or self._generate_fake_data(schema, schemas)
                return schema, example, ct
        return {}, {}, ""

    def _parse_responses(self, responses: dict, schemas: dict) -> dict[str, dict]:
        result = {}
        for status, resp_obj in responses.items():
            content = resp_obj.get("content", {})
            if "application/json" in content:
                schema = self._resolve_ref(
                    content["application/json"].get("schema", {}), schemas
                )
                result[str(status)] = schema
        return result

    def _detect_auth(self, security: list, schemes: dict) -> tuple[bool, str]:
        if not security:
            return False, ""
        for req in security:
            for scheme_name in req:
                scheme = schemes.get(scheme_name, {})
                scheme_type = scheme.get("type", "").lower()
                bearer_format = scheme.get("bearerFormat", "").lower()
                if scheme_type == "http" and scheme.get("scheme", "").lower() == "bearer":
                    return True, "bearer"
                if scheme_type == "http" and scheme.get("scheme", "").lower() == "basic":
                    return True, "basic"
                if scheme_type == "oauth2":
                    return True, "oauth2"
                if scheme_type == "apikey":
                    return True, "apikey"
        return True, "unknown"

    def _generate_fake_data(self, schema: dict, schemas: dict, depth: int = 0) -> Any:
        """Generate realistic fake request body data from a JSON schema."""
        if depth > 4:
            return None
        if not schema:
            return {}
        schema = self._resolve_ref(schema, schemas)
        schema_type = schema.get("type", "object")

        if schema_type == "object":
            props = schema.get("properties", {})
            return {
                k: self._generate_fake_data(v, schemas, depth + 1)
                for k, v in props.items()
            }
        elif schema_type == "array":
            items = schema.get("items", {})
            return [self._generate_fake_data(items, schemas, depth + 1)]
        elif schema_type == "string":
            if not FAKER_AVAILABLE:
                return "sample_value"
            fmt = schema.get("format", "")
            if fmt == "email":
                return _faker.email()
            if fmt in ("date-time", "datetime"):
                return _faker.iso8601()
            if fmt == "date":
                return str(_faker.date())
            if fmt == "uuid":
                return str(_faker.uuid4())
            if fmt == "uri":
                return _faker.url()
            enum_vals = schema.get("enum", [])
            if enum_vals:
                return enum_vals[0]
            return _faker.word()
        elif schema_type == "integer":
            return int(schema.get("example", 1))
        elif schema_type == "number":
            return float(schema.get("example", 1.0))
        elif schema_type == "boolean":
            return True
        return None


# ---------------------------------------------------------------------------
# Postman Collection v2.1 Parser
# ---------------------------------------------------------------------------

class PostmanParser:
    """Parses Postman Collection v2.1 JSON files."""

    def parse(self, collection: dict, source_path: str) -> APIInventory:
        info = collection.get("info", {})
        endpoints: list[APIEndpoint] = []
        self._recurse_items(collection.get("item", []), endpoints)

        base_url = self._infer_base_url(endpoints)

        return APIInventory(
            source_type="postman",
            source_path=source_path,
            base_url=base_url,
            api_title=info.get("name", "Postman Collection"),
            api_version="1.0",
            discovered_at=datetime.now(timezone.utc).isoformat(),
            total_endpoints=len(endpoints),
            endpoints=endpoints,
        )

    def _recurse_items(self, items: list, endpoints: list, folder_tags: list | None = None) -> None:
        for item in items:
            if "item" in item:
                # Folder — recurse
                tags = (folder_tags or []) + [item.get("name", "")]
                self._recurse_items(item["item"], endpoints, tags)
            elif "request" in item:
                ep = self._parse_request_item(item, folder_tags or [])
                if ep:
                    endpoints.append(ep)

    def _parse_request_item(self, item: dict, tags: list) -> APIEndpoint | None:
        req = item.get("request", {})
        if not req:
            return None

        method = req.get("method", "GET").upper()
        url_obj = req.get("url", {})
        if isinstance(url_obj, str):
            url_obj = {"raw": url_obj}

        path_parts = url_obj.get("path", [])
        path = "/" + "/".join(
            f"{{{p[1:-1]}}}" if p.startswith(":") else p
            for p in path_parts
            if p
        )

        # Query parameters
        params: list[APIParameter] = []
        for qp in url_obj.get("query", []):
            if not qp.get("disabled", False):
                params.append(APIParameter(
                    name=qp.get("key", ""),
                    location="query",
                    required=False,
                    param_type="string",
                    description=qp.get("description", ""),
                    example=qp.get("value", ""),
                ))

        # Request body
        req_body = req.get("body", {})
        body_mode = req_body.get("mode", "")
        req_schema: dict = {}
        req_example: dict = {}
        req_ct = ""
        if body_mode == "raw":
            raw = req_body.get("raw", "")
            options = req_body.get("options", {}).get("raw", {})
            lang = options.get("language", "json")
            if lang == "json":
                req_ct = "application/json"
                try:
                    req_example = json.loads(raw) if raw.strip() else {}
                except json.JSONDecodeError:
                    req_example = {}
        elif body_mode == "formdata":
            req_ct = "multipart/form-data"
        elif body_mode == "urlencoded":
            req_ct = "application/x-www-form-urlencoded"

        ep_id = f"PM_{method}_{path.replace('/', '_').strip('_')}"

        return APIEndpoint(
            endpoint_id=ep_id,
            method=method,
            path=path,
            summary=item.get("name", ""),
            description=req.get("description", ""),
            tags=tags,
            parameters=params,
            request_content_type=req_ct,
            request_body_schema=req_schema,
            request_body_example=req_example,
            response_schemas={},
            auth_required=bool(req.get("auth")),
            auth_scheme=(req.get("auth", {}) or {}).get("type", ""),
            deprecated=False,
            matched_story_key="",
            matched_ac_text="",
            test_scenarios=[],
            semantic_name="",
        )

    def _infer_base_url(self, endpoints: list[APIEndpoint]) -> str:
        """Try to extract a common base URL prefix from endpoints."""
        if not endpoints:
            return ""
        # Check if any endpoint has a full URL baked in
        return ""


# ---------------------------------------------------------------------------
# HAR Parser
# ---------------------------------------------------------------------------

class HARParser:
    """Parses HAR (HTTP Archive) files to extract API traffic."""

    API_CONTENT_TYPES = {"application/json", "application/xml", "text/plain"}
    SKIP_EXTENSIONS = {".js", ".css", ".png", ".jpg", ".gif", ".svg", ".ico", ".woff", ".ttf", ".map"}

    def parse(self, har: dict, source_path: str) -> APIInventory:
        log = har.get("log", {})
        entries = log.get("entries", [])
        endpoints: list[APIEndpoint] = []
        seen: set[str] = set()

        for entry in entries:
            req = entry.get("request", {})
            resp = entry.get("response", {})
            url = req.get("url", "")
            method = req.get("method", "GET")

            # Skip non-API traffic
            parsed = urlparse(url)
            if any(parsed.path.endswith(ext) for ext in self.SKIP_EXTENSIONS):
                continue

            resp_content_type = ""
            for hdr in resp.get("headers", []):
                if hdr.get("name", "").lower() == "content-type":
                    resp_content_type = hdr.get("value", "")
                    break
            if not any(ct in resp_content_type for ct in self.API_CONTENT_TYPES):
                # Keep if request body is JSON
                req_body = req.get("postData", {})
                if "application/json" not in req_body.get("mimeType", ""):
                    continue

            path = parsed.path
            dedup_key = f"{method}::{path}"
            if dedup_key in seen:
                continue
            seen.add(dedup_key)

            # Request body
            req_body_obj = req.get("postData", {})
            req_example = {}
            req_ct = req_body_obj.get("mimeType", "")
            if "json" in req_ct:
                try:
                    req_example = json.loads(req_body_obj.get("text", "{}"))
                except Exception:
                    pass

            # Response
            resp_status = resp.get("status", 200)
            resp_content = resp.get("content", {})
            resp_schema: dict = {}

            ep = APIEndpoint(
                endpoint_id=f"HAR_{method}_{path.replace('/', '_').strip('_')}",
                method=method,
                path=path,
                summary=f"{method} {path}",
                description=f"Captured from HAR: {url}",
                tags=[parsed.netloc],
                parameters=[
                    APIParameter(
                        name=qp["name"], location="query", required=False,
                        param_type="string", description="",
                        example=qp.get("value", ""),
                    )
                    for qp in req.get("queryString", [])
                ],
                request_content_type=req_ct,
                request_body_schema={},
                request_body_example=req_example,
                response_schemas={str(resp_status): resp_schema},
                auth_required=any(
                    h.get("name", "").lower() == "authorization"
                    for h in req.get("headers", [])
                ),
                auth_scheme="bearer" if any(
                    h.get("name", "").lower() == "authorization" and
                    "bearer" in h.get("value", "").lower()
                    for h in req.get("headers", [])
                ) else "",
                deprecated=False,
                matched_story_key="",
                matched_ac_text="",
                test_scenarios=[],
                semantic_name="",
            )
            endpoints.append(ep)

        base_url = ""
        if endpoints:
            first_url = entries[0]["request"]["url"] if entries else ""
            p = urlparse(first_url)
            base_url = f"{p.scheme}://{p.netloc}" if first_url else ""

        return APIInventory(
            source_type="har",
            source_path=source_path,
            base_url=base_url,
            api_title="HAR Capture",
            api_version="1.0",
            discovered_at=datetime.now(timezone.utc).isoformat(),
            total_endpoints=len(endpoints),
            endpoints=endpoints,
        )


# ---------------------------------------------------------------------------
# AI Enrichment — semantic naming + story mapping + scenario generation
# ---------------------------------------------------------------------------

def enrich_endpoints_with_ai(
    inventory: APIInventory,
    stories: list[dict],
    openai_client,
    model: str = "gpt-4o",
) -> None:
    """
    Enrich endpoints with:
    1. semantic_name (CamelCase functional name)
    2. matched_story_key + matched_ac_text
    3. test_scenarios (list of scenario descriptions)

    Args:
        inventory: APIInventory to enrich (mutated in place)
        stories: list of {'key': 'SCRUM-42', 'summary': '...', 'acceptance_criteria': '...'}
        openai_client: OpenAI client instance
        model: GPT model to use
    """
    if not OPENAI_AVAILABLE or openai_client is None:
        _fallback_endpoint_naming(inventory)
        return

    # Build condensed stories index for the prompt
    stories_brief = [
        {"key": s.get("key", ""), "summary": s.get("summary", ""), "ac": s.get("acceptance_criteria", "")[:300]}
        for s in stories
    ]

    for ep in inventory.endpoints:
        try:
            prompt = (
                "You are a senior QA architect mapping REST API endpoints to user story acceptance criteria.\n\n"
                f"API Endpoint:\n"
                f"  Method: {ep.method}\n"
                f"  Path: {ep.path}\n"
                f"  Summary: {ep.summary}\n"
                f"  Tags: {ep.tags}\n\n"
                f"User Stories:\n{json.dumps(stories_brief, indent=2)}\n\n"
                "Return a JSON object with:\n"
                "1. semantic_name: CamelCase name for this endpoint action (e.g. CreateUserAccount)\n"
                "2. matched_story_key: JIRA key of the best-matching story ('none' if no match)\n"
                "3. matched_ac_text: the specific AC text this endpoint fulfills (empty if none)\n"
                "4. test_scenarios: array of 4-6 test scenario descriptions covering:\n"
                "   - Happy path (expected request → expected response)\n"
                "   - Missing required fields (400 validation)\n"
                "   - Unauthorized access (401/403)\n"
                "   - Resource not found (404) — if applicable\n"
                "   - Duplicate/conflict (409) — if applicable\n"
                "   - Schema validation (response fields match contract)\n"
            )
            resp = openai_client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
                temperature=0.2,
            )
            data = json.loads(resp.choices[0].message.content)
            ep.semantic_name = data.get("semantic_name", "")
            matched = data.get("matched_story_key", "none")
            ep.matched_story_key = "" if matched.lower() == "none" else matched
            ep.matched_ac_text = data.get("matched_ac_text", "")
            ep.test_scenarios = data.get("test_scenarios", [])
        except Exception as exc:
            logger.warning(f"AI enrichment failed for {ep.method} {ep.path}: {exc}")

    _fallback_endpoint_naming(inventory)


def _fallback_endpoint_naming(inventory: APIInventory) -> None:
    """Fill semantic names using path/method heuristics where AI left gaps."""
    METHOD_VERBS = {
        "GET": "Get", "POST": "Create", "PUT": "Update",
        "PATCH": "Patch", "DELETE": "Delete",
    }
    for ep in inventory.endpoints:
        if ep.semantic_name:
            continue
        verb = METHOD_VERBS.get(ep.method, ep.method.capitalize())
        segments = [s for s in ep.path.split("/") if s and not s.startswith("{")]
        resource = "".join(s.capitalize() for s in segments[-2:]) if segments else "Resource"
        ep.semantic_name = f"{verb}{resource}"

        if not ep.test_scenarios:
            ep.test_scenarios = [
                f"{ep.method} {ep.path} — happy path returns expected status",
                f"{ep.method} {ep.path} — missing required fields returns 400",
                f"{ep.method} {ep.path} — unauthorized request returns 401",
            ]


# ---------------------------------------------------------------------------
# API Test Case Generator (from inventory)
# ---------------------------------------------------------------------------

STATUS_CODE_META = {
    200: ("positive", "Happy_Path", "High"),
    201: ("positive", "Happy_Path", "High"),
    204: ("positive", "Happy_Path", "Medium"),
    400: ("negative", "Validation_Error", "High"),
    401: ("negative", "Auth_Failure", "Critical"),
    403: ("negative", "Auth_Failure", "High"),
    404: ("negative", "Not_Found", "Medium"),
    409: ("negative", "Conflict", "Medium"),
    422: ("negative", "Validation_Error", "High"),
    429: ("negative", "Rate_Limiting", "Low"),
    500: ("negative", "Server_Error", "High"),
}


def generate_api_test_cases(inventory: APIInventory) -> list[APITestCase]:
    """Generate structured API test cases from an endpoint inventory."""
    test_cases: list[APITestCase] = []
    tc_counter = 1

    for ep in inventory.endpoints:
        # Positive test case (happy path)
        success_statuses = [s for s in ep.response_schemas if s in ("200", "201", "204")]
        happy_status = int(success_statuses[0]) if success_statuses else (
            200 if ep.method == "GET" else 201 if ep.method == "POST" else 200
        )
        test_type, scenario, priority = STATUS_CODE_META.get(happy_status, ("positive", "Happy_Path", "High"))

        headers = {"Content-Type": ep.request_content_type} if ep.request_content_type else {}
        if ep.auth_required:
            headers["Authorization"] = "Bearer {{AUTH_TOKEN}}"

        resp_schema = ep.response_schemas.get(str(happy_status), {})
        expected_fields = list(resp_schema.get("properties", {}).keys())[:8]

        tc = APITestCase(
            tc_id=f"API-TC-{tc_counter:04d}",
            tc_title=f"[Happy Path] {ep.semantic_name or ep.summary or f'{ep.method} {ep.path}'}",
            description=(
                f"Verify {ep.method} {ep.path} returns {happy_status} with valid request.\n"
                f"Matched Story: {ep.matched_story_key or 'N/A'}\n"
                f"AC: {ep.matched_ac_text[:200] if ep.matched_ac_text else 'N/A'}"
            ),
            method=ep.method,
            endpoint_path=ep.path,
            base_url=inventory.base_url,
            request_headers=headers,
            request_body=ep.request_body_example,
            expected_status=happy_status,
            expected_response_fields=expected_fields,
            test_type="positive",
            scenario=scenario,
            tags=ep.tags + ["api", "happy-path"],
            priority=priority,
            source_endpoint_id=ep.endpoint_id,
            mapped_story_key=ep.matched_story_key,
        )
        test_cases.append(tc)
        tc_counter += 1

        # Auth failure test (if auth required)
        if ep.auth_required:
            tc_auth = APITestCase(
                tc_id=f"API-TC-{tc_counter:04d}",
                tc_title=f"[Auth Failure] {ep.semantic_name} — missing/invalid token",
                description=f"Verify {ep.method} {ep.path} returns 401 when Authorization header is missing.",
                method=ep.method,
                endpoint_path=ep.path,
                base_url=inventory.base_url,
                request_headers={},  # no auth header
                request_body=ep.request_body_example,
                expected_status=401,
                expected_response_fields=[],
                test_type="negative",
                scenario="Auth_Failure",
                tags=ep.tags + ["api", "security", "auth"],
                priority="Critical",
                source_endpoint_id=ep.endpoint_id,
                mapped_story_key=ep.matched_story_key,
            )
            test_cases.append(tc_auth)
            tc_counter += 1

        # Schema validation test (POST/PUT with body)
        if ep.method in ("POST", "PUT", "PATCH") and ep.request_body_schema:
            required_fields = ep.request_body_schema.get("required", [])
            if required_fields:
                tc_val = APITestCase(
                    tc_id=f"API-TC-{tc_counter:04d}",
                    tc_title=f"[Validation] {ep.semantic_name} — missing required fields",
                    description=(
                        f"Verify {ep.method} {ep.path} returns 400/422 when required fields "
                        f"({', '.join(required_fields[:3])}) are omitted."
                    ),
                    method=ep.method,
                    endpoint_path=ep.path,
                    base_url=inventory.base_url,
                    request_headers=headers,
                    request_body={},  # empty body
                    expected_status=400,
                    expected_response_fields=["error", "message"],
                    test_type="negative",
                    scenario="Validation_Error",
                    tags=ep.tags + ["api", "validation"],
                    priority="High",
                    source_endpoint_id=ep.endpoint_id,
                    mapped_story_key=ep.matched_story_key,
                )
                test_cases.append(tc_val)
                tc_counter += 1

    return test_cases


# ---------------------------------------------------------------------------
# Pytest Script Generator
# ---------------------------------------------------------------------------

PYTEST_HEADER = '''"""
API Test Suite — Auto-generated by Q2A with AI v2.0
Source: {source}
Generated: {generated_at}

Run with:  pytest {filename} -v
         pytest {filename} -v --tb=short -k "happy"
"""
import pytest
import requests

BASE_URL = "{base_url}"
AUTH_TOKEN = ""  # Set via: pytest --auth-token=... or environment variable AUTH_TOKEN

@pytest.fixture(scope="session")
def auth_headers():
    import os
    token = os.getenv("AUTH_TOKEN", AUTH_TOKEN)
    if not token:
        pytest.skip("AUTH_TOKEN not set")
    return {{"Authorization": f"Bearer {{token}}", "Content-Type": "application/json"}}

@pytest.fixture(scope="session")
def base_url():
    return BASE_URL

'''

PYTEST_TEST_TEMPLATE = '''
def {func_name}(base_url{auth_param}):
    """{description}"""
    url = f"{{base_url}}{path}"
    headers = {headers}
    payload = {payload}
    
    response = requests.{method}(url, json=payload if payload else None, headers=headers, timeout=30)
    
    assert response.status_code == {expected_status}, (
        f"Expected {expected_status}, got {{response.status_code}}. "
        f"Body: {{response.text[:500]}}"
    )
{field_assertions}
'''


def generate_pytest_script(test_cases: list[APITestCase], inventory: APIInventory) -> str:
    """Generate a runnable pytest test script from API test cases."""
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    source_name = os.path.basename(inventory.source_path)
    output_filename = f"test_api_{inventory.api_title.lower().replace(' ', '_')}.py"

    script = PYTEST_HEADER.format(
        source=inventory.source_path,
        generated_at=timestamp,
        filename=output_filename,
        base_url=inventory.base_url,
    )

    for tc in test_cases:
        uses_auth = "Authorization" in tc.request_headers
        auth_param = ", auth_headers" if uses_auth else ""
        headers_repr = repr(
            {k: v for k, v in tc.request_headers.items() if k != "Authorization"}
        )
        if uses_auth:
            headers_repr = f"{{**{headers_repr}, **auth_headers}}"

        field_assertions = ""
        if tc.expected_response_fields and tc.expected_status not in (204,):
            field_assertions = "    data = response.json()\n"
            for field in tc.expected_response_fields[:5]:
                field_assertions += f'    assert "{field}" in data, "Missing field: {field}"\n'

        func_name = f"test_{tc.tc_id.lower().replace('-', '_')}_{re.sub(r'[^a-z0-9]+', '_', tc.scenario.lower())}"

        test_block = PYTEST_TEST_TEMPLATE.format(
            func_name=func_name,
            description=tc.description.replace("\n", " ").replace('"', "'")[:200],
            path=tc.endpoint_path,
            headers=headers_repr,
            payload=repr(tc.request_body) if tc.request_body else "None",
            method=tc.method.lower(),
            expected_status=tc.expected_status,
            field_assertions=field_assertions,
            auth_param=auth_param,
        )
        script += test_block

    return script


# ---------------------------------------------------------------------------
# HTML API Coverage Map
# ---------------------------------------------------------------------------

def generate_api_coverage_html(inventory: APIInventory, test_cases: list[APITestCase]) -> str:
    """Generate an HTML report mapping endpoints to test cases and stories."""
    tc_by_endpoint: dict[str, list[APITestCase]] = {}
    for tc in test_cases:
        tc_by_endpoint.setdefault(tc.source_endpoint_id, []).append(tc)

    rows = []
    for ep in inventory.endpoints:
        tcs = tc_by_endpoint.get(ep.endpoint_id, [])
        tc_count = len(tcs)
        coverage_pct = min(100, tc_count * 25)
        bar_color = "#27ae60" if coverage_pct >= 75 else "#f39c12" if coverage_pct >= 25 else "#e74c3c"
        method_color = {
            "GET": "#27ae60", "POST": "#3498db", "PUT": "#f39c12",
            "PATCH": "#9b59b6", "DELETE": "#e74c3c",
        }.get(ep.method, "#7f8c8d")

        tc_list = "".join(
            f'<span style="background:#eaf3ff;border:1px solid #b3d4ff;border-radius:4px;padding:1px 6px;margin:2px;font-size:11px;display:inline-block">{t.tc_id}</span>'
            for t in tcs
        )

        rows.append(f"""
        <tr>
            <td><span style="background:{method_color};color:#fff;padding:2px 8px;border-radius:4px;font-size:12px;font-weight:600">{ep.method}</span></td>
            <td><code style="font-size:12px">{ep.path}</code></td>
            <td>{ep.semantic_name or ep.summary}</td>
            <td>{ep.matched_story_key or '—'}</td>
            <td>
                <div style="background:#e0e0e0;border-radius:4px;height:14px;width:100px;display:inline-block">
                    <div style="background:{bar_color};width:{coverage_pct}%;height:100%;border-radius:4px"></div>
                </div>
                <span style="margin-left:6px;font-size:12px">{tc_count} TCs</span>
            </td>
            <td>{tc_list or '<span style="color:#aaa">—</span>'}</td>
            <td>{'🔐' if ep.auth_required else '🔓'}</td>
        </tr>""")

    total_mapped = sum(1 for ep in inventory.endpoints if ep.matched_story_key)
    total_covered = sum(1 for ep_id, tcs in tc_by_endpoint.items() if tcs)

    return f"""<!DOCTYPE html>
<html>
<head>
<title>Q2A API Coverage — {inventory.api_title}</title>
<meta charset="utf-8">
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; margin:0; background:#f0f2f5; }}
  .header {{ background: linear-gradient(135deg,#1a1a2e,#16213e); color:#fff; padding:24px 32px; }}
  .header h1 {{ margin:0; font-size:22px; }}
  .header p {{ margin:4px 0 0; opacity:.7; font-size:13px; }}
  .stats {{ display:flex; gap:16px; padding:16px 32px; background:#fff; border-bottom:1px solid #e1e4e8; flex-wrap:wrap; }}
  .stat {{ background:#f8f9fa; border-radius:8px; padding:12px 20px; text-align:center; }}
  .stat .num {{ font-size:28px; font-weight:700; color:#1a1a2e; }}
  .stat .lbl {{ font-size:11px; color:#6c757d; text-transform:uppercase; letter-spacing:.5px; }}
  table {{ width:calc(100% - 64px); margin:16px 32px; border-collapse:collapse; background:#fff; border-radius:8px; overflow:hidden; box-shadow:0 1px 3px rgba(0,0,0,.1); }}
  th {{ background:#1a1a2e; color:#fff; padding:10px 12px; text-align:left; font-size:12px; font-weight:600; text-transform:uppercase; letter-spacing:.5px; }}
  td {{ padding:8px 12px; border-bottom:1px solid #f0f2f5; font-size:13px; vertical-align:middle; }}
  tr:hover td {{ background:#f8f9fa; }}
  code {{ background:#f0f2f5; padding:2px 6px; border-radius:4px; font-family:monospace; }}
</style>
</head>
<body>
<div class="header">
  <h1>🔌 Q2A API Coverage Map</h1>
  <p>{inventory.api_title} v{inventory.api_version} &nbsp;•&nbsp; Source: {inventory.source_type} &nbsp;•&nbsp; Generated: {inventory.discovered_at}</p>
</div>
<div class="stats">
  <div class="stat"><div class="num">{inventory.total_endpoints}</div><div class="lbl">Endpoints</div></div>
  <div class="stat"><div class="num">{len(test_cases)}</div><div class="lbl">Test Cases</div></div>
  <div class="stat"><div class="num">{total_covered}</div><div class="lbl">Endpoints Covered</div></div>
  <div class="stat"><div class="num">{total_mapped}</div><div class="lbl">Mapped to Stories</div></div>
  <div class="stat"><div class="num">{sum(1 for ep in inventory.endpoints if ep.auth_required)}</div><div class="lbl">Auth-Required</div></div>
</div>
<table>
  <thead>
    <tr><th>Method</th><th>Path</th><th>Operation</th><th>Story</th><th>Coverage</th><th>Test Cases</th><th>Auth</th></tr>
  </thead>
  <tbody>{"".join(rows)}</tbody>
</table>
</body>
</html>"""


# ---------------------------------------------------------------------------
# Main Agent Class
# ---------------------------------------------------------------------------

class APIDiscoveryAgent:
    """
    Main entry point for API discovery. Accepts a spec URL/file, Postman
    collection, or HAR file and produces test cases + scripts + reports.

    Usage:
        agent = APIDiscoveryAgent(
            spec_url="https://petstore.swagger.io/v2/swagger.json",
            output_dir="./output/api",
        )
        inventory, test_cases = agent.discover()
        agent.save_outputs(inventory, test_cases)
    """

    def __init__(
        self,
        spec_url: str = "",
        spec_file_path: str = "",
        postman_collection_path: str = "",
        har_file_path: str = "",
        base_url: str = "",
        stories: list[dict] | None = None,
        output_dir: str = "./output/api",
        openai_api_key: str | None = None,
        openai_model: str = "gpt-4o",
    ):
        self.spec_url = spec_url
        self.spec_file_path = spec_file_path
        self.postman_collection_path = postman_collection_path
        self.har_file_path = har_file_path
        self.override_base_url = base_url
        self.stories = stories or []
        self.output_dir = output_dir
        self._ai_client = None
        if openai_api_key and OPENAI_AVAILABLE:
            self._ai_client = OpenAI(api_key=openai_api_key)
        self._model = openai_model
        os.makedirs(output_dir, exist_ok=True)

    def discover(self) -> tuple[APIInventory, list[APITestCase]]:
        """Load API source, enrich with AI, generate test cases."""
        inventory = self._load_inventory()
        if self.override_base_url:
            inventory.base_url = self.override_base_url

        logger.info(f"Discovered {inventory.total_endpoints} endpoints from {inventory.source_type} source")

        enrich_endpoints_with_ai(inventory, self.stories, self._ai_client, self._model)
        test_cases = generate_api_test_cases(inventory)
        logger.info(f"Generated {len(test_cases)} API test cases")

        return inventory, test_cases

    def _load_inventory(self) -> APIInventory:
        """Load and parse the API source."""
        if self.spec_url:
            return self._load_openapi_from_url(self.spec_url)
        if self.spec_file_path:
            return self._load_openapi_from_file(self.spec_file_path)
        if self.postman_collection_path:
            return self._load_postman(self.postman_collection_path)
        if self.har_file_path:
            return self._load_har(self.har_file_path)
        raise ValueError("No API source provided. Set spec_url, spec_file_path, postman_collection_path, or har_file_path.")

    def _load_openapi_from_url(self, url: str) -> APIInventory:
        logger.info(f"Fetching OpenAPI spec from: {url}")
        resp = requests.get(url, timeout=15)
        resp.raise_for_status()
        content_type = resp.headers.get("content-type", "")
        if "yaml" in content_type or url.endswith((".yaml", ".yml")):
            if not YAML_AVAILABLE:
                raise ImportError("Install pyyaml to parse YAML specs: pip install pyyaml")
            spec = yaml.safe_load(resp.text)
        else:
            spec = resp.json()
        return OpenAPIParser().parse(spec, url)

    def _load_openapi_from_file(self, path: str) -> APIInventory:
        logger.info(f"Loading OpenAPI spec from file: {path}")
        with open(path, "r", encoding="utf-8") as f:
            content = f.read()
        if path.endswith((".yaml", ".yml")):
            if not YAML_AVAILABLE:
                raise ImportError("Install pyyaml to parse YAML specs: pip install pyyaml")
            spec = yaml.safe_load(content)
        else:
            spec = json.loads(content)
        return OpenAPIParser().parse(spec, path)

    def _load_postman(self, path: str) -> APIInventory:
        logger.info(f"Loading Postman collection from: {path}")
        with open(path, "r", encoding="utf-8") as f:
            collection = json.load(f)
        return PostmanParser().parse(collection, path)

    def _load_har(self, path: str) -> APIInventory:
        logger.info(f"Loading HAR file from: {path}")
        with open(path, "r", encoding="utf-8") as f:
            har = json.load(f)
        return HARParser().parse(har, path)

    def save_outputs(
        self, inventory: APIInventory, test_cases: list[APITestCase]
    ) -> dict[str, str]:
        """Save all outputs to disk. Returns dict of {type: path}."""
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        saved: dict[str, str] = {}

        # API inventory JSON
        inv_path = os.path.join(self.output_dir, f"api_inventory_{ts}.json")
        with open(inv_path, "w", encoding="utf-8") as f:
            json.dump(_inventory_to_dict(inventory), f, indent=2)
        saved["api_inventory"] = inv_path

        # Test cases CSV
        import csv
        csv_path = os.path.join(self.output_dir, f"api_test_cases_{ts}.csv")
        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=[
                "tc_id", "tc_title", "description", "method", "endpoint_path",
                "base_url", "expected_status", "test_type", "scenario",
                "priority", "tags", "mapped_story_key",
            ])
            writer.writeheader()
            for tc in test_cases:
                writer.writerow({
                    "tc_id": tc.tc_id,
                    "tc_title": tc.tc_title,
                    "description": tc.description.replace("\n", " "),
                    "method": tc.method,
                    "endpoint_path": tc.endpoint_path,
                    "base_url": tc.base_url,
                    "expected_status": tc.expected_status,
                    "test_type": tc.test_type,
                    "scenario": tc.scenario,
                    "priority": tc.priority,
                    "tags": ", ".join(tc.tags),
                    "mapped_story_key": tc.mapped_story_key,
                })
        saved["api_test_cases_csv"] = csv_path

        # pytest script
        api_title_slug = re.sub(r"[^a-z0-9]+", "_", inventory.api_title.lower())
        pytest_filename = f"test_api_{api_title_slug}.py"
        pytest_path = os.path.join(self.output_dir, pytest_filename)
        with open(pytest_path, "w", encoding="utf-8") as f:
            f.write(generate_pytest_script(test_cases, inventory))
        saved["pytest_script"] = pytest_path

        # HTML coverage map
        html_path = os.path.join(self.output_dir, f"api_coverage_map_{ts}.html")
        with open(html_path, "w", encoding="utf-8") as f:
            f.write(generate_api_coverage_html(inventory, test_cases))
        saved["api_coverage_html"] = html_path

        logger.info(f"API outputs saved: {list(saved.values())}")
        return saved


def _inventory_to_dict(inventory: APIInventory) -> dict:
    return {
        "source_type": inventory.source_type,
        "source_path": inventory.source_path,
        "base_url": inventory.base_url,
        "api_title": inventory.api_title,
        "api_version": inventory.api_version,
        "discovered_at": inventory.discovered_at,
        "total_endpoints": inventory.total_endpoints,
        "endpoints": [asdict(ep) for ep in inventory.endpoints],
    }


# ---------------------------------------------------------------------------
# CLI usage
# ---------------------------------------------------------------------------

def discover_from_env() -> None:
    """Run discovery using settings from .env file."""
    from dotenv import load_dotenv
    load_dotenv()

    agent = APIDiscoveryAgent(
        spec_url=os.getenv("API_SPEC_URL", ""),
        spec_file_path=os.getenv("API_SPEC_FILE_PATH", ""),
        postman_collection_path=os.getenv("POSTMAN_COLLECTION_PATH", ""),
        har_file_path=os.getenv("HAR_FILE_PATH", ""),
        base_url=os.getenv("API_BASE_URL", ""),
        output_dir=os.getenv("OUTPUT_DIR", "./output/api"),
        openai_api_key=os.getenv("OPENAI_API_KEY"),
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4o"),
    )

    inventory, test_cases = agent.discover()
    saved = agent.save_outputs(inventory, test_cases)

    print(f"\n✅ API Discovery complete!")
    print(f"   Endpoints  : {inventory.total_endpoints}")
    print(f"   Test Cases : {len(test_cases)}")
    for key, path in saved.items():
        print(f"   {key:25s}: {path}")


if __name__ == "__main__":
    discover_from_env()
