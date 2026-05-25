"""
Shared pytest fixtures for Q2A with AI v2.0 unit tests.
"""

import json
import os
import tempfile
import pytest


# ---------------------------------------------------------------------------
# Minimal HTML fixtures
# ---------------------------------------------------------------------------

SIMPLE_LOGIN_HTML = """
<!DOCTYPE html>
<html>
<head><title>Login | My App</title></head>
<body>
  <h1>Sign In</h1>
  <form id="login-form" method="POST" action="/auth/login">
    <h2>Credentials</h2>
    <input id="email" name="email" type="email" placeholder="Email address" required />
    <input id="password" name="password" type="password" placeholder="Password" required />
    <button type="submit" data-testid="login-submit">Sign In</button>
  </form>
  <a href="/forgot-password">Forgot password?</a>
</body>
</html>
"""

MULTI_ELEMENT_HTML = """
<!DOCTYPE html>
<html>
<head><title>Dashboard</title></head>
<body>
  <h1>Dashboard</h1>
  <section>
    <h2>Search</h2>
    <input type="text" id="search-input" name="q" placeholder="Search products" aria-label="Search" />
    <button id="search-btn" class="btn btn-primary">Search</button>
  </section>
  <section>
    <h2>Filters</h2>
    <select id="category" name="category"><option value="">All</option></select>
    <input type="checkbox" id="in-stock" name="inStock" />
    <label for="in-stock">In Stock Only</label>
  </section>
  <a href="/cart" id="cart-link">View Cart</a>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# Minimal OpenAPI 3.x spec fixture
# ---------------------------------------------------------------------------

OPENAPI_SPEC = {
    "openapi": "3.0.0",
    "info": {"title": "Pet Store", "version": "1.0.0"},
    "servers": [{"url": "https://api.example.com/v1"}],
    "paths": {
        "/pets": {
            "get": {
                "operationId": "listPets",
                "summary": "List all pets",
                "tags": ["pets"],
                "responses": {
                    "200": {
                        "description": "Success",
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "array",
                                    "items": {"$ref": "#/components/schemas/Pet"}
                                }
                            }
                        }
                    },
                    "401": {"description": "Unauthorized"},
                },
            },
            "post": {
                "operationId": "createPet",
                "summary": "Create a new pet",
                "tags": ["pets"],
                "requestBody": {
                    "content": {
                        "application/json": {
                            "schema": {"$ref": "#/components/schemas/PetInput"}
                        }
                    }
                },
                "responses": {
                    "201": {"description": "Created"},
                    "400": {"description": "Bad Request"},
                    "401": {"description": "Unauthorized"},
                },
            },
        },
        "/pets/{petId}": {
            "get": {
                "operationId": "getPet",
                "summary": "Get pet by ID",
                "tags": ["pets"],
                "parameters": [
                    {
                        "name": "petId",
                        "in": "path",
                        "required": True,
                        "schema": {"type": "integer"},
                    }
                ],
                "responses": {
                    "200": {"description": "Success"},
                    "404": {"description": "Not Found"},
                },
            },
            "delete": {
                "operationId": "deletePet",
                "summary": "Delete a pet",
                "tags": ["pets"],
                "parameters": [
                    {"name": "petId", "in": "path", "required": True, "schema": {"type": "integer"}}
                ],
                "responses": {
                    "204": {"description": "No Content"},
                    "401": {"description": "Unauthorized"},
                },
            },
        },
        "/auth/login": {
            "post": {
                "operationId": "loginUser",
                "summary": "Login and get auth token",
                "tags": ["auth"],
                "requestBody": {
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "properties": {
                                    "email": {"type": "string"},
                                    "password": {"type": "string"},
                                },
                                "required": ["email", "password"],
                            }
                        }
                    }
                },
                "responses": {
                    "200": {"description": "Success — returns JWT"},
                    "401": {"description": "Invalid credentials"},
                    "400": {"description": "Validation error"},
                },
            }
        },
    },
    "components": {
        "schemas": {
            "Pet": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "name": {"type": "string"},
                    "status": {"type": "string", "enum": ["available", "sold"]},
                },
            },
            "PetInput": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "status": {"type": "string"},
                },
                "required": ["name"],
            },
        }
    },
}


# ---------------------------------------------------------------------------
# Minimal Postman Collection v2.1 fixture
# ---------------------------------------------------------------------------

POSTMAN_COLLECTION = {
    "info": {"name": "Pet Store", "_postman_schema": "v2.1.0"},
    "item": [
        {
            "name": "Auth",
            "item": [
                {
                    "name": "Login",
                    "request": {
                        "method": "POST",
                        "url": {"raw": "https://api.example.com/v1/auth/login"},
                        "body": {
                            "mode": "raw",
                            "raw": '{"email":"user@example.com","password":"pass"}',
                        },
                    },
                }
            ],
        },
        {
            "name": "Get Pets",
            "request": {
                "method": "GET",
                "url": {"raw": "https://api.example.com/v1/pets"},
            },
        },
        {
            "name": "Create Pet",
            "request": {
                "method": "POST",
                "url": {"raw": "https://api.example.com/v1/pets"},
                "body": {"mode": "raw", "raw": '{"name":"Fido","status":"available"}'},
            },
        },
    ],
}


# ---------------------------------------------------------------------------
# Minimal HAR fixture
# ---------------------------------------------------------------------------

HAR_DATA = {
    "log": {
        "version": "1.2",
        "entries": [
            {
                "request": {
                    "method": "POST",
                    "url": "https://api.example.com/v1/auth/login",
                    "headers": [{"name": "Content-Type", "value": "application/json"}],
                    "postData": {
                        "mimeType": "application/json",
                        "text": '{"email":"test@example.com","password":"secret"}',
                    },
                },
                "response": {
                    "status": 200,
                    "content": {
                        "mimeType": "application/json",
                        "text": '{"token":"jwt-abc123"}',
                    },
                },
                "timings": {"send": 1, "wait": 50, "receive": 5},
            },
            {
                # Static asset — should be filtered out
                "request": {
                    "method": "GET",
                    "url": "https://api.example.com/static/app.js",
                    "headers": [],
                },
                "response": {"status": 200, "content": {"mimeType": "application/javascript", "text": ""}},
                "timings": {"send": 1, "wait": 5, "receive": 2},
            },
        ],
    }
}


# ---------------------------------------------------------------------------
# Minimal test case fixtures
# ---------------------------------------------------------------------------

SAMPLE_TEST_CASES = [
    {
        "tc_id": "TC-001",
        "tc_title": "Valid user login",
        "tc_description": "Verify that a registered user can log in successfully.",
        "test_steps": (
            "1. Navigate to https://app.example.com/login\n"
            "2. Enter valid email address\n"
            "3. Enter valid password\n"
            "4. Click the Sign In button\n"
            "5. Verify that the dashboard page is displayed"
        ),
        "expected_result": "User is redirected to dashboard",
        "test_type": "Positive",
        "priority": "High",
        "tags": ["smoke", "auth"],
        "source_jira_key": "CS-10",
        "test_data": {"email": "user@example.com", "password": "ValidPass@123!"},
    },
    {
        "tc_id": "TC-002",
        "tc_title": "Login with invalid credentials",
        "tc_description": "Verify that an error message appears for wrong credentials.",
        "test_steps": (
            "1. Navigate to the login page\n"
            "2. Enter invalid email address\n"
            "3. Enter invalid password\n"
            "4. Click Sign In\n"
            "5. Verify that an error message is shown"
        ),
        "expected_result": "Error message 'Invalid credentials' is displayed",
        "test_type": "Negative",
        "priority": "High",
        "tags": ["auth", "negative"],
        "source_jira_key": "CS-10",
        "test_data": {},
    },
    {
        "tc_id": "TC-003",
        "tc_title": "API — create new pet",
        "tc_description": "Send a POST request to create a pet and verify 201 response.",
        "test_steps": "1. Send API POST request to /pets with name and status\n2. Verify response status code",
        "expected_result": "201 Created",
        "test_type": "Positive",
        "priority": "Medium",
        "tags": ["api"],
        "source_jira_key": "CS-11",
        "test_data": {},
    },
]


# ---------------------------------------------------------------------------
# Minimal element inventory (as dicts, matching what TestStepEnhancer loads)
# ---------------------------------------------------------------------------

SAMPLE_ELEMENTS = [
    {
        "element_id": "abc001",
        "element_type": "input",
        "tag_name": "input",
        "css_selector": '#email',
        "xpath": "//input[@id='email']",
        "text_content": "",
        "aria_label": "Email address",
        "placeholder": "Email address",
        "name_attr": "email",
        "id_attr": "email",
        "data_testid": "",
        "is_required": True,
        "input_type": "email",
        "parent_form_id": "login-form",
        "section_heading": "Credentials",
        "semantic_action_name": "EnterEmailAddress",
        "pom_method_name": "enter_email_address",
        "page_name": "LoginPage",
        "page_url": "https://app.example.com/login",
        "class_names": "",
    },
    {
        "element_id": "abc002",
        "element_type": "input",
        "tag_name": "input",
        "css_selector": '#password',
        "xpath": "//input[@id='password']",
        "text_content": "",
        "aria_label": "Password",
        "placeholder": "Password",
        "name_attr": "password",
        "id_attr": "password",
        "data_testid": "",
        "is_required": True,
        "input_type": "password",
        "parent_form_id": "login-form",
        "section_heading": "Credentials",
        "semantic_action_name": "EnterPassword",
        "pom_method_name": "enter_password",
        "page_name": "LoginPage",
        "page_url": "https://app.example.com/login",
        "class_names": "",
    },
    {
        "element_id": "abc003",
        "element_type": "button",
        "tag_name": "button",
        "css_selector": '[data-testid="login-submit"]',
        "xpath": "//button[@data-testid='login-submit']",
        "text_content": "Sign In",
        "aria_label": "",
        "placeholder": "",
        "name_attr": "",
        "id_attr": "",
        "data_testid": "login-submit",
        "is_required": False,
        "input_type": "",
        "parent_form_id": "login-form",
        "section_heading": "Credentials",
        "semantic_action_name": "ClickSignInButton",
        "pom_method_name": "click_sign_in_button",
        "page_name": "LoginPage",
        "page_url": "https://app.example.com/login",
        "class_names": "",
    },
]


# ---------------------------------------------------------------------------
# Minimal API endpoint inventory (as dicts, matching what TestStepEnhancer loads)
# ---------------------------------------------------------------------------

SAMPLE_ENDPOINTS = [
    {
        "endpoint_id": "ep001",
        "method": "POST",
        "path": "/auth/login",
        "summary": "Login and get auth token",
        "description": "Authenticate user with email and password",
        "semantic_name": "LoginUser",
        "tags": ["auth"],
        "auth_required": False,
        "request_body_example": {"email": "user@example.com", "password": "pass"},
        "matched_story_key": "CS-10",
        "matched_ac_text": "user login with credentials",
        "deprecated": False,
        "test_scenarios": ["positive", "negative"],
    },
    {
        "endpoint_id": "ep002",
        "method": "GET",
        "path": "/pets",
        "summary": "List all pets",
        "description": "Returns a list of available pets",
        "semantic_name": "ListPets",
        "tags": ["pets"],
        "auth_required": True,
        "request_body_example": {},
        "matched_story_key": "",
        "matched_ac_text": "",
        "deprecated": False,
        "test_scenarios": ["positive", "negative"],
    },
    {
        "endpoint_id": "ep003",
        "method": "POST",
        "path": "/pets",
        "summary": "Create a new pet",
        "description": "Creates a pet record",
        "semantic_name": "CreatePet",
        "tags": ["pets"],
        "auth_required": True,
        "request_body_example": {"name": "Fido", "status": "available"},
        "matched_story_key": "CS-11",
        "matched_ac_text": "create pet request",
        "deprecated": False,
        "test_scenarios": ["positive", "negative"],
    },
]


# ---------------------------------------------------------------------------
# Temp-file helpers
# ---------------------------------------------------------------------------

@pytest.fixture
def tmp_output_dir(tmp_path):
    """Provide a temp output directory for tests that write files."""
    return str(tmp_path)


@pytest.fixture
def openapi_spec_file(tmp_path):
    """Write a minimal OpenAPI spec to a temp file and return its path."""
    path = tmp_path / "openapi.json"
    path.write_text(json.dumps(OPENAPI_SPEC), encoding="utf-8")
    return str(path)


@pytest.fixture
def postman_collection_file(tmp_path):
    path = tmp_path / "postman.json"
    path.write_text(json.dumps(POSTMAN_COLLECTION), encoding="utf-8")
    return str(path)


@pytest.fixture
def har_file(tmp_path):
    path = tmp_path / "capture.har"
    path.write_text(json.dumps(HAR_DATA), encoding="utf-8")
    return str(path)


@pytest.fixture
def element_inventory_file(tmp_path):
    """Write a minimal element inventory JSON and return its path."""
    data = {"pages": [{"page_url": "https://app.example.com/login", "elements": SAMPLE_ELEMENTS}]}
    path = tmp_path / "element_inventory.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return str(path)


@pytest.fixture
def api_inventory_file(tmp_path):
    """Write a minimal API inventory JSON and return its path."""
    data = {
        "base_url": "https://api.example.com/v1",
        "endpoints": SAMPLE_ENDPOINTS,
        "total_endpoints": len(SAMPLE_ENDPOINTS),
    }
    path = tmp_path / "api_inventory.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return str(path)
