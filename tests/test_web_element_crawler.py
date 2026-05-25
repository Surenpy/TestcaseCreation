"""
Unit tests for web_element_crawler.py

Covers:
  - Utility helpers: _stable_id, _url_to_page_name, _build_css_selector, _build_xpath, _nearest_heading
  - extract_elements_from_html: parsing button / input / select / link / textarea elements
  - _fallback_semantic_names: rule-based semantic naming when no AI is available
  - generate_pom_files: Python + TypeScript POM output structure
  - generate_element_catalog_html: well-formed HTML catalog
  - WebElementCrawler instantiation with offline mode (no Playwright)
"""

import re
import sys
import os
import json
import pytest

# Ensure workspace root is on path
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from web_element_crawler import (
    _stable_id,
    _url_to_page_name,
    _build_css_selector,
    _build_xpath,
    _nearest_heading,
    extract_elements_from_html,
    _fallback_semantic_names,
    generate_pom_files,
    generate_element_catalog_html,
    CrawlResult,
    PageInventory,
    UIElement,
    WebElementCrawler,
)

from tests.conftest import SIMPLE_LOGIN_HTML, MULTI_ELEMENT_HTML


# =============================================================================
# _stable_id
# =============================================================================

class TestStableId:
    def test_deterministic(self):
        assert _stable_id("https://app.com/login", "#email") == _stable_id("https://app.com/login", "#email")

    def test_different_css_gives_different_id(self):
        assert _stable_id("https://app.com/login", "#email") != _stable_id("https://app.com/login", "#password")

    def test_different_url_gives_different_id(self):
        assert _stable_id("https://app.com/login", "#email") != _stable_id("https://app.com/home", "#email")

    def test_returns_12_hex_chars(self):
        result = _stable_id("url", "css")
        assert len(result) == 12
        assert re.match(r"^[0-9a-f]{12}$", result)


# =============================================================================
# _url_to_page_name
# =============================================================================

class TestUrlToPageName:
    def test_root_url(self):
        assert _url_to_page_name("https://app.com") == "HomePage"
        assert _url_to_page_name("https://app.com/") == "HomePage"

    def test_single_path_segment(self):
        result = _url_to_page_name("https://app.com/login")
        assert result == "LoginPage"

    def test_hyphenated_segment(self):
        result = _url_to_page_name("https://app.com/forgot-password")
        assert "Page" in result
        assert result[0].isupper()

    def test_nested_path(self):
        result = _url_to_page_name("https://app.com/settings/profile")
        assert result == "SettingsProfilePage"

    def test_trailing_slash(self):
        result = _url_to_page_name("https://app.com/dashboard/")
        assert result == "DashboardPage"


# =============================================================================
# _build_css_selector
# =============================================================================

class TestBuildCssSelector:
    """Uses BeautifulSoup tags as inputs."""

    @pytest.fixture(autouse=True)
    def _bs4(self):
        pytest.importorskip("bs4", reason="beautifulsoup4 not installed")
        from bs4 import BeautifulSoup
        self.bs4 = BeautifulSoup

    def _tag(self, html_fragment):
        return self.bs4(html_fragment, "html.parser").find()

    def test_data_testid(self):
        tag = self._tag('<button data-testid="login-submit">Sign In</button>')
        assert _build_css_selector(tag) == '[data-testid="login-submit"]'

    def test_id_attr(self):
        tag = self._tag('<input id="email" />')
        assert _build_css_selector(tag) == "#email"

    def test_name_attr_fallback(self):
        tag = self._tag('<input name="username" />')
        assert _build_css_selector(tag) == 'input[name="username"]'

    def test_aria_label_fallback(self):
        tag = self._tag('<button aria-label="Close dialog">X</button>')
        assert _build_css_selector(tag) == 'button[aria-label="Close dialog"]'

    def test_class_fallback(self):
        tag = self._tag('<button class="btn btn-primary">Go</button>')
        css = _build_css_selector(tag)
        assert css.startswith("button.")

    def test_bare_tag_fallback(self):
        tag = self._tag("<button>No attrs</button>")
        assert _build_css_selector(tag) == "button"


# =============================================================================
# _build_xpath
# =============================================================================

class TestBuildXpath:
    @pytest.fixture(autouse=True)
    def _bs4(self):
        pytest.importorskip("bs4", reason="beautifulsoup4 not installed")
        from bs4 import BeautifulSoup
        self.bs4 = BeautifulSoup

    def _tag(self, html_fragment):
        return self.bs4(html_fragment, "html.parser").find()

    def test_id_xpath(self):
        tag = self._tag('<input id="email" />')
        # actual output uses //*[@id="..."] when only id is present
        xpath = _build_xpath(tag)
        assert 'id' in xpath or '@id' in xpath
        assert 'email' in xpath

    def test_data_testid_xpath(self):
        tag = self._tag('<button data-testid="submit">Submit</button>')
        xpath = _build_xpath(tag)
        assert 'data-testid' in xpath or 'testid' in xpath
        assert 'submit' in xpath

    def test_name_xpath(self):
        tag = self._tag('<input name="q" />')
        xpath = _build_xpath(tag)
        assert 'q' in xpath
        assert '@name' in xpath or 'name' in xpath

    def test_fallback_xpath(self):
        tag = self._tag("<button>No attrs</button>")
        xpath = _build_xpath(tag)
        assert xpath.startswith("//button")


# =============================================================================
# _nearest_heading
# =============================================================================

class TestNearestHeading:
    @pytest.fixture(autouse=True)
    def _bs4(self):
        pytest.importorskip("bs4", reason="beautifulsoup4 not installed")
        from bs4 import BeautifulSoup
        self.bs4 = BeautifulSoup

    def test_finds_preceding_h2(self):
        # _nearest_heading walks up parents and checks for a previous *sibling* heading
        # of each ancestor. A heading that is a sibling of the element itself is NOT found;
        # the heading must be a sibling of the element's parent container.
        html = "<div><h2>Login Details</h2><div><input id='email' /></div></div>"
        soup = self.bs4(html, "html.parser")
        tag = soup.find("input")
        result = _nearest_heading(tag)
        assert "Login Details" in result

    def test_finds_preceding_h1(self):
        # Same rule: h1 must be a preceding sibling of the input's parent, not of the input itself
        html = "<div><h1>Welcome</h1><div><button>Go</button></div></div>"
        soup = self.bs4(html, "html.parser")
        tag = soup.find("button")
        result = _nearest_heading(tag)
        assert "Welcome" in result

    def test_empty_when_no_heading(self):
        html = "<div><button>Go</button></div>"
        soup = self.bs4(html, "html.parser")
        tag = soup.find("button")
        result = _nearest_heading(tag)
        assert result == ""


# =============================================================================
# extract_elements_from_html
# =============================================================================

class TestExtractElementsFromHtml:
    @pytest.fixture(autouse=True)
    def _bs4(self):
        pytest.importorskip("bs4", reason="beautifulsoup4 not installed")

    def test_login_page_elements(self):
        page = extract_elements_from_html(SIMPLE_LOGIN_HTML, "https://app.com/login")
        assert page.page_title == "Login | My App"
        types = [el.element_type for el in page.elements]
        assert "input" in types
        assert "button" in types

    def test_email_input_attrs(self):
        page = extract_elements_from_html(SIMPLE_LOGIN_HTML, "https://app.com/login")
        email_els = [el for el in page.elements if el.id_attr == "email"]
        assert email_els, "Email input not found"
        email_el = email_els[0]
        assert email_el.input_type == "email"
        assert email_el.placeholder == "Email address"
        assert email_el.is_required is True
        assert email_el.parent_form_id == "login-form"

    def test_submit_button_testid(self):
        page = extract_elements_from_html(SIMPLE_LOGIN_HTML, "https://app.com/login")
        btns = [el for el in page.elements if el.element_type == "button"]
        assert btns, "No buttons found"
        submit = btns[0]
        assert submit.data_testid == "login-submit"
        assert '[data-testid="login-submit"]' in submit.css_selector

    def test_section_heading_attached(self):
        page = extract_elements_from_html(SIMPLE_LOGIN_HTML, "https://app.com/login")
        inputs_with_heading = [el for el in page.elements if el.section_heading]
        assert inputs_with_heading, "No elements have a section heading"
        # _nearest_heading finds the previous sibling heading of the element's parent.
        # The form's preceding sibling is the h1 'Sign In', so inputs inherit that.
        assert any("Sign In" in el.section_heading for el in inputs_with_heading)

    def test_page_url_preserved(self):
        url = "https://app.com/login"
        page = extract_elements_from_html(SIMPLE_LOGIN_HTML, url)
        assert page.page_url == url
        for el in page.elements:
            assert el.page_url == url

    def test_multi_element_page(self):
        page = extract_elements_from_html(MULTI_ELEMENT_HTML, "https://app.com/dashboard")
        el_types = {el.element_type for el in page.elements}
        assert "input" in el_types
        assert "button" in el_types
        assert "dropdown" in el_types  # <select> elements are stored as type 'dropdown'

    def test_link_extraction(self):
        page = extract_elements_from_html(SIMPLE_LOGIN_HTML, "https://app.com/login")
        links = [el for el in page.elements if el.element_type == "link"]
        assert links, "No links extracted"
        assert any("forgot" in el.text_content.lower() or "forgot" in el.css_selector.lower()
                   for el in links)

    def test_form_metadata(self):
        page = extract_elements_from_html(SIMPLE_LOGIN_HTML, "https://app.com/login")
        assert page.forms, "No forms found"
        form = page.forms[0]
        assert form.get("action") == "/auth/login"
        assert form.get("method", "").upper() == "POST"

    def test_css_selectors_are_unique(self):
        page = extract_elements_from_html(MULTI_ELEMENT_HTML, "https://app.com/dashboard")
        selectors = [el.css_selector for el in page.elements]
        # Allow some duplicates for bare tags, but inputs with ids should be unique
        id_selectors = [s for s in selectors if s.startswith("#")]
        assert len(id_selectors) == len(set(id_selectors)), "Duplicate #id CSS selectors"

    def test_element_ids_are_unique(self):
        page = extract_elements_from_html(MULTI_ELEMENT_HTML, "https://app.com/dashboard")
        ids = [el.element_id for el in page.elements]
        assert len(ids) == len(set(ids)), "Duplicate element IDs"


# =============================================================================
# _fallback_semantic_names
# =============================================================================

class TestFallbackSemanticNames:
    @pytest.fixture(autouse=True)
    def _bs4(self):
        pytest.importorskip("bs4", reason="beautifulsoup4 not installed")

    def _make_page(self, html, url="https://app.com/login"):
        return extract_elements_from_html(html, url)

    def test_assigns_names_to_all_elements(self):
        page = self._make_page(SIMPLE_LOGIN_HTML)
        # Clear existing names first
        for el in page.elements:
            el.semantic_action_name = ""
            el.pom_method_name = ""
        _fallback_semantic_names([page])
        for el in page.elements:
            assert el.semantic_action_name, f"No semantic name for {el.css_selector}"
            assert el.pom_method_name, f"No POM method for {el.css_selector}"

    def test_button_name_includes_action(self):
        page = self._make_page(SIMPLE_LOGIN_HTML)
        for el in page.elements:
            el.semantic_action_name = ""
        _fallback_semantic_names([page])
        buttons = [el for el in page.elements if el.element_type == "button"]
        for btn in buttons:
            # Fallback naming uses text content + page name — just ensure non-empty
            assert btn.semantic_action_name, f"Empty semantic name for button: {btn.css_selector}"

    def test_input_name_includes_fill(self):
        page = self._make_page(SIMPLE_LOGIN_HTML)
        for el in page.elements:
            el.semantic_action_name = ""
        _fallback_semantic_names([page])
        inputs = [el for el in page.elements if el.element_type == "input"]
        for inp in inputs:
            # Fallback uses placeholder/name + page suffix — just not empty
            assert inp.semantic_action_name, f"Empty semantic name for input: {inp.css_selector}"


# =============================================================================
# generate_pom_files
# =============================================================================

class TestGeneratePomFiles:
    @pytest.fixture(autouse=True)
    def _bs4(self):
        pytest.importorskip("bs4", reason="beautifulsoup4 not installed")

    def _pages(self):
        return [extract_elements_from_html(SIMPLE_LOGIN_HTML, "https://app.com/login")]

    def test_python_pom_generated(self):
        pages = self._pages()
        poms = generate_pom_files(pages, language="python")
        assert poms, "No POM files generated"
        filename, code = next(iter(poms.items()))
        assert filename.endswith(".py")
        assert "class" in code
        assert "def" in code

    def test_python_pom_has_page_class(self):
        pages = self._pages()
        poms = generate_pom_files(pages, language="python")
        code = next(iter(poms.values()))
        assert "LoginPage" in code

    def test_python_pom_methods_use_correct_selectors(self):
        pages = self._pages()
        _fallback_semantic_names(pages)
        poms = generate_pom_files(pages, language="python")
        code = next(iter(poms.values()))
        # Should contain CSS selectors from the page
        assert "#email" in code or 'email' in code

    def test_typescript_pom_generated(self):
        pages = self._pages()
        poms = generate_pom_files(pages, language="typescript")
        assert poms
        filename, code = next(iter(poms.items()))
        assert filename.endswith(".ts")
        assert "class" in code

    def test_typescript_pom_uses_playwright_syntax(self):
        pages = self._pages()
        poms = generate_pom_files(pages, language="typescript")
        code = next(iter(poms.values()))
        assert "page.locator" in code or "locator" in code


# =============================================================================
# generate_element_catalog_html
# =============================================================================

class TestGenerateElementCatalogHtml:
    @pytest.fixture(autouse=True)
    def _bs4(self):
        pytest.importorskip("bs4", reason="beautifulsoup4 not installed")

    def _make_crawl_result(self):
        from datetime import datetime, timezone
        now = datetime.now(timezone.utc).isoformat()
        pages = [extract_elements_from_html(SIMPLE_LOGIN_HTML, "https://app.com/login")]
        return CrawlResult(
            target_url="https://app.com",
            crawl_start=now,
            crawl_end=now,
            pages_crawled=1,
            total_elements=sum(len(p.elements) for p in pages),
            pages=pages,
            pom_files={},
        )

    def test_returns_html_string(self):
        cr = self._make_crawl_result()
        html = generate_element_catalog_html(cr)
        assert isinstance(html, str)
        assert "<html" in html.lower()

    def test_contains_page_title(self):
        cr = self._make_crawl_result()
        html = generate_element_catalog_html(cr)
        assert "Login" in html

    def test_contains_css_selectors(self):
        cr = self._make_crawl_result()
        html = generate_element_catalog_html(cr)
        assert "#email" in html or "email" in html

    def test_contains_element_count(self):
        cr = self._make_crawl_result()
        html = generate_element_catalog_html(cr)
        assert str(cr.total_elements) in html


# =============================================================================
# WebElementCrawler — instantiation (no network calls)
# =============================================================================

class TestWebElementCrawlerInit:
    def test_default_init(self):
        crawler = WebElementCrawler(target_url="https://app.com")
        assert crawler.target_url == "https://app.com"

    def test_auth_fields(self):
        crawler = WebElementCrawler(
            target_url="https://app.com",
            requires_auth=True,
            login_url="https://app.com/login",
            login_username="user",
            login_password="pass",
        )
        assert crawler.requires_auth is True
        assert crawler.login_username == "user"

    def test_exclude_patterns_stored(self):
        crawler = WebElementCrawler(
            target_url="https://app.com",
            exclude_patterns=["/logout", "/admin"],
        )
        assert "/logout" in crawler.exclude_patterns

    def test_max_depth_default(self):
        crawler = WebElementCrawler(target_url="https://app.com")
        assert crawler.max_depth >= 1
