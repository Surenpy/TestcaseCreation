"""Quick smoke test for script_generator.py."""
import sys
sys.path.insert(0, ".")

from script_generator import ScriptGenerator, GeneratorConfig
from test_step_enhancer import EnrichedTestCase, StepAction

step = StepAction(
    step_number=1,
    original_text="Navigate to the login page",
    action_type="navigate",
    ui_element_id="",
    ui_semantic_name="",
    ui_css_selector="",
    ui_xpath="",
    ui_page_name="LoginPage",
    ui_target_url="https://app.com/login",
    api_endpoint_id="",
    api_method="",
    api_path="",
    api_base_url="",
    api_request_body={},
    api_expected_status=0,
    data_variable="",
    data_value="",
    data_type="literal",
    assertion_type="",
    assertion_expected="",
    playwright_python='page.goto("https://app.com/login")',
    playwright_typescript='await page.goto("https://app.com/login")',
    cypress_typescript='cy.visit("https://app.com/login")',
    selenium_python='driver.get("https://app.com/login")',
)

step2 = StepAction(
    step_number=2,
    original_text='Enter "user@example.com" in the email field',
    action_type="fill",
    ui_element_id="email-input",
    ui_semantic_name="EmailInput",
    ui_css_selector='#email',
    ui_xpath='//input[@id="email"]',
    ui_page_name="LoginPage",
    ui_target_url="https://app.com/login",
    api_endpoint_id="",
    api_method="",
    api_path="",
    api_base_url="",
    api_request_body={},
    api_expected_status=0,
    data_variable="{{valid_email}}",
    data_value="user@example.com",
    data_type="variable",
    assertion_type="",
    assertion_expected="",
    playwright_python='page.locator("#email").fill("user@example.com")',
    playwright_typescript='await page.locator("#email").fill("user@example.com")',
    cypress_typescript='cy.get("#email").type("user@example.com")',
    selenium_python='driver.find_element(By.CSS_SELECTOR, "#email").send_keys("user@example.com")',
)

step3 = StepAction(
    step_number=3,
    original_text="Verify the dashboard is displayed",
    action_type="assert",
    ui_element_id="dashboard-header",
    ui_semantic_name="DashboardHeader",
    ui_css_selector='[data-testid="dashboard"]',
    ui_xpath='//div[@data-testid="dashboard"]',
    ui_page_name="DashboardPage",
    ui_target_url="https://app.com/dashboard",
    api_endpoint_id="",
    api_method="",
    api_path="",
    api_base_url="",
    api_request_body={},
    api_expected_status=0,
    data_variable="",
    data_value="",
    data_type="literal",
    assertion_type="element_visible",
    assertion_expected="dashboard",
    playwright_python='expect(page.locator("[data-testid=\\"dashboard\\"]")).to_be_visible()',
    playwright_typescript='await expect(page.locator("[data-testid=\\"dashboard\\"]")).toBeVisible()',
    cypress_typescript='cy.get("[data-testid=\\"dashboard\\"]").should("be.visible")',
    selenium_python='assert driver.find_element(By.CSS_SELECTOR, "[data-testid=\\"dashboard\\"]").is_displayed()',
)

tc = EnrichedTestCase(
    tc_id="TC-001",
    tc_title="Login with valid credentials",
    description="Verify that a user can log in with correct email and password.",
    priority="High",
    test_type="functional",
    tags=["smoke", "login"],
    source_story_key="US-101",
    steps=[step, step2, step3],
    test_data_table={"valid_email": "user@example.com", "valid_password": "P@ssw0rd!"},
)

cfg = GeneratorConfig(base_url="https://app.com", app_name="TestApp")
gen = ScriptGenerator(config=cfg)
files = gen.generate_all([tc])

print("Generated files:")
for name, content in files.items():
    print(f"  {name}: {len(content):,} chars")
    assert len(content) > 50, f"{name} output is suspiciously short"

print(f"\nAll {len(files)} files generated successfully.")

# Test save_all
import tempfile, os
from pathlib import Path
with tempfile.TemporaryDirectory() as td:
    written = gen.save_all([tc], output_dir=td)
    print(f"\nSaved {len(written)} files to temp dir:")
    for p in written:
        size = Path(p).stat().st_size
        rel = os.path.relpath(p, td)
        print(f"  {rel}: {size:,} bytes")

print("\nSmoke test PASSED.")
