"""smoke_test_db.py — Quick smoke test for element_db.py and web_element_crawler fixes."""
import sys, os, json, tempfile
sys.path.insert(0, ".")

from element_db import ElementDatabase
from web_element_crawler import CrawlResult, PageInventory, UIElement
from datetime import datetime, timezone

# Build a minimal CrawlResult
el = UIElement(
    element_id="abc123", page_url="https://example.com/login", page_name="LoginPage",
    element_type="button", tag_name="button", css_selector="#submit",
    xpath='//button[@id="submit"]', text_content="Login", aria_label="",
    placeholder="", name_attr="", id_attr="submit", data_testid="",
    class_names="btn", is_required=False, input_type="", parent_form_id="login-form",
    section_heading="Sign In", semantic_action_name="SubmitLogin", pom_method_name="submit_login",
)

page = PageInventory(
    page_url="https://example.com/login", page_title="Login",
    page_name="LoginPage", crawled_at=datetime.now(timezone.utc).isoformat(),
    elements=[el], forms=[], navigation_links=[],
)

result = CrawlResult(
    target_url="https://example.com", crawl_start="", crawl_end="",
    pages_crawled=1, total_elements=1, pages=[page], pom_files={},
)

with tempfile.TemporaryDirectory() as td:
    db_file = os.path.join(td, "test.db")
    db = ElementDatabase(db_path=db_file)
    n = db.upsert_crawl_result(result)
    assert n == 1, f"Expected 1 upserted, got {n}"

    stats = db.get_stats()
    assert stats["total_elements"] == 1
    assert stats["total_pages"] == 1
    assert stats["manually_captured"] == 0
    print("Stats:", stats)

    els = db.get_all_elements()
    assert len(els) == 1
    assert els[0]["css_selector"] == "#submit"

    # Manual capture
    el2 = UIElement(
        element_id="xyz456", page_url="https://example.com/login", page_name="LoginPage",
        element_type="input", tag_name="input", css_selector="#email",
        xpath='//input[@id="email"]', text_content="", aria_label="",
        placeholder="Email", name_attr="email", id_attr="email",
        data_testid="", class_names="", is_required=True, input_type="email",
        parent_form_id="", section_heading="", semantic_action_name="", pom_method_name="",
    )
    db.upsert_element(el2, captured_manually=True)
    stats2 = db.get_stats()
    assert stats2["total_elements"] == 2
    assert stats2["manually_captured"] == 1
    print("After manual capture:", stats2)

    # Search
    results = db.search_elements("submit")
    assert len(results) >= 1

    # Export JSON
    exported = json.loads(db.export_json())
    assert len(exported) == 1
    assert len(exported[0]["elements"]) == 2

    print("All ElementDatabase assertions passed.")

# Test web_element_crawler navigation link change
from web_element_crawler import extract_elements_from_html

TEST_HTML = """<!DOCTYPE html>
<html><head><title>Test</title></head>
<body>
  <nav><a href="/nav-link">Nav</a></nav>
  <a href="/page2">Page 2</a>
  <a href="/page3">Page 3</a>
  <a href="https://external.com">External</a>
  <button id="btn1">Click Me</button>
  <input type="email" name="email" placeholder="Email" required />
  <input type="password" name="password" placeholder="Password" />
  <select name="role"><option>Admin</option></select>
</body></html>"""

inv = extract_elements_from_html(TEST_HTML, "https://example.com/")
print(f"Elements found: {len(inv.elements)}")
print(f"Nav links found: {len(inv.navigation_links)}")

# Should find links both inside and outside <nav>
link_hrefs = [l for l in inv.navigation_links if "page2" in l or "page3" in l]
assert len(link_hrefs) == 2, f"Expected 2 non-nav links, found {len(link_hrefs)}"

# Should find interactive elements
types = {e.element_type for e in inv.elements}
assert "button" in types, "Missing button"
assert "input" in types, "Missing input"
assert "dropdown" in types, "Missing dropdown"
print(f"Element types: {types}")

print("\nSmoke test PASSED for element_db + web_element_crawler fixes.")
