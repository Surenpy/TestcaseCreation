"""script_generator.py — Full test suite generator (Phase 2).

Takes a list of :class:`EnrichedTestCase` objects produced by
``test_step_enhancer.py`` and writes full, runnable test-suite files for:

  * Playwright Python  (pytest-playwright)
  * Playwright TypeScript  (@playwright/test)
  * Gherkin .feature + pytest-bdd step definitions
  * Cypress TypeScript  (cypress.io)
  * Selenium Python  (pytest + selenium)
  * GitHub Actions CI/CD YAML

Usage::

    from script_generator import ScriptGenerator, GeneratorConfig
    from test_step_enhancer import TestStepEnhancer

    enhancer = TestStepEnhancer(...)
    cases    = enhancer.enhance(raw_test_cases)

    gen = ScriptGenerator(GeneratorConfig(base_url="https://myapp.com"))
    paths = gen.save_all(cases, output_dir="./output/scripts")
"""

from __future__ import annotations

import datetime
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

try:
    from jinja2 import Environment, FileSystemLoader, select_autoescape
    JINJA2_AVAILABLE = True
except ImportError:
    JINJA2_AVAILABLE = False

try:
    from test_step_enhancer import EnrichedTestCase, StepAction  # noqa: F401
    ENHANCER_AVAILABLE = True
except ImportError:
    ENHANCER_AVAILABLE = False
    EnrichedTestCase = Any  # type: ignore[misc,assignment]

# ---------------------------------------------------------------------------
# Public configuration dataclass
# ---------------------------------------------------------------------------

_VALID_FRAMEWORKS = frozenset({
    "playwright_python",
    "playwright_typescript",
    "gherkin",
    "cypress_typescript",
    "selenium_python",
    "github_actions",
    "k6",
})


@dataclass
class GeneratorConfig:
    """Runtime settings for :class:`ScriptGenerator`."""

    base_url: str = "http://localhost:3000"
    app_name: str = "MyApp"
    output_dir: str = "./output/scripts"
    # Which frameworks to include when calling generate_all / save_all
    frameworks: list[str] = field(default_factory=lambda: list(_VALID_FRAMEWORKS))
    # Whether to emit page-object skeleton files alongside test files
    include_page_objects: bool = True
    # Version strings embedded in generated CI/CD config
    playwright_version: str = "1.44.0"
    cypress_version: str = "13.0.0"
    selenium_version: str = "4.18.1"
    node_version: str = "20"
    python_version: str = "3.11"


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

_TEMPLATES_DIR = os.path.join(os.path.dirname(__file__), "templates")

_SLUG_RE = re.compile(r"[^a-z0-9]+")


def _slugify(text: str) -> str:
    """Convert arbitrary text to a valid Python/JS identifier."""
    slug = _SLUG_RE.sub("_", text.lower().strip()).strip("_")
    if slug and slug[0].isdigit():
        slug = "tc_" + slug
    return slug or "test"


def _timestamp() -> str:
    return datetime.datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")


def _attr(obj: Any, name: str, default: Any = "") -> Any:
    """Attribute-then-key access so templates work with dicts and dataclasses."""
    if hasattr(obj, name):
        return getattr(obj, name)
    if isinstance(obj, dict):
        return obj.get(name, default)
    return default


def _indent(code: str, spaces: int = 4) -> str:
    """Indent every line of *code* by *spaces* spaces."""
    pad = " " * spaces
    return "\n".join(pad + line for line in code.splitlines())


def _unique_steps(cases: list) -> list[tuple[Any, Any]]:
    """Return (tc, step) pairs with unique original_text values."""
    seen: set[str] = set()
    result: list[tuple[Any, Any]] = []
    for tc in cases:
        for step in _attr(tc, "steps", []):
            text = _attr(step, "original_text", "")
            if text not in seen:
                seen.add(text)
                result.append((tc, step))
    return result


# ---------------------------------------------------------------------------
# ScriptGenerator
# ---------------------------------------------------------------------------


class ScriptGenerator:
    """Generates full, runnable test-suite files from enriched test cases.

    Parameters
    ----------
    config:
        Runtime settings.  Defaults to :class:`GeneratorConfig` with
        ``base_url="http://localhost:3000"``.
    templates_dir:
        Override the ``templates/`` directory location.  Defaults to the
        ``templates/`` subdirectory next to this file.
    """

    def __init__(
        self,
        config: Optional[GeneratorConfig] = None,
        templates_dir: Optional[str] = None,
    ) -> None:
        self.config = config or GeneratorConfig()
        self._tdir = templates_dir or _TEMPLATES_DIR
        self._env: Any = None
        if JINJA2_AVAILABLE and os.path.isdir(self._tdir):
            self._env = Environment(
                loader=FileSystemLoader(self._tdir),
                autoescape=select_autoescape([]),
                trim_blocks=True,
                lstrip_blocks=True,
                keep_trailing_newline=True,
            )
            self._env.filters["slugify"] = _slugify
            self._env.filters["indent_code"] = _indent

    # ------------------------------------------------------------------
    # Internal: render
    # ------------------------------------------------------------------

    def _render(self, template_name: str, **ctx: Any) -> str:
        """Render a Jinja2 template, raising ``RuntimeError`` if unavailable."""
        if self._env is None:
            raise RuntimeError(
                "Jinja2 is not installed or the templates/ directory was not found. "
                "Install it with: pip install jinja2"
            )
        return self._env.get_template(template_name).render(
            config=self.config,
            timestamp=_timestamp(),
            **ctx,
        )

    # ------------------------------------------------------------------
    # Public: per-framework generators  (return {filename: content})
    # ------------------------------------------------------------------

    def generate_playwright_python(self, cases: list) -> dict[str, str]:
        """Playwright Python — pytest-playwright test file + conftest."""
        ts = _timestamp()
        return {
            f"test_playwright_{ts}.py": self._render(
                "playwright_python.j2", test_cases=cases
            ),
            "conftest_playwright.py": self._render(
                "playwright_python_conftest.j2", test_cases=cases
            ),
        }

    def generate_playwright_typescript(self, cases: list) -> dict[str, str]:
        """Playwright TypeScript — @playwright/test spec file."""
        ts = _timestamp()
        return {
            f"test_playwright_{ts}.spec.ts": self._render(
                "playwright_typescript.j2", test_cases=cases
            ),
        }

    def generate_gherkin(self, cases: list) -> dict[str, str]:
        """Gherkin .feature file + pytest-bdd step definitions."""
        ts = _timestamp()
        u_steps = _unique_steps(cases)
        return {
            f"features/suite_{ts}.feature": self._render(
                "gherkin_feature.j2", test_cases=cases
            ),
            "features/step_definitions/conftest.py": self._render(
                "pytest_bdd_steps.j2", test_cases=cases, unique_steps=u_steps
            ),
        }

    def generate_cypress_typescript(self, cases: list) -> dict[str, str]:
        """Cypress TypeScript — e2e spec + support/commands.ts."""
        ts = _timestamp()
        return {
            f"cypress/e2e/suite_{ts}.cy.ts": self._render(
                "cypress_typescript.j2", test_cases=cases
            ),
            "cypress/support/commands.ts": self._render(
                "cypress_commands.j2", test_cases=cases
            ),
        }

    def generate_selenium_python(self, cases: list) -> dict[str, str]:
        """Selenium Python — pytest + selenium test file + conftest."""
        ts = _timestamp()
        return {
            f"test_selenium_{ts}.py": self._render(
                "selenium_python.j2", test_cases=cases
            ),
            "conftest_selenium.py": self._render(
                "selenium_conftest.j2", test_cases=cases
            ),
        }

    def generate_github_actions(self, cases: list | None = None) -> dict[str, str]:
        """GitHub Actions CI/CD workflow YAML."""
        return {
            ".github/workflows/e2e.yml": self._render(
                "github_actions.j2", test_cases=cases or []
            ),
        }

    def generate_k6(self, cases: list) -> dict[str, str]:
        """k6 JavaScript load test script (per-API-endpoint scenarios)."""
        return {
            "k6_load_test.js": self._render(
                "k6_load_test.j2", test_cases=cases
            ),
        }

    # ------------------------------------------------------------------
    # Public: aggregate generators
    # ------------------------------------------------------------------

    def generate_all(self, cases: list) -> dict[str, str]:
        """Generate all enabled framework files.

        Returns
        -------
        dict[str, str]
            Mapping of *relative file path* → *file content*.
        """
        out: dict[str, str] = {}
        fw = set(self.config.frameworks)
        if "playwright_python" in fw:
            out.update(self.generate_playwright_python(cases))
        if "playwright_typescript" in fw:
            out.update(self.generate_playwright_typescript(cases))
        if "gherkin" in fw:
            out.update(self.generate_gherkin(cases))
        if "cypress_typescript" in fw:
            out.update(self.generate_cypress_typescript(cases))
        if "selenium_python" in fw:
            out.update(self.generate_selenium_python(cases))
        if "github_actions" in fw:
            out.update(self.generate_github_actions(cases))
        if "k6" in fw:
            out.update(self.generate_k6(cases))
        return out

    def save_all(
        self, cases: list, output_dir: Optional[str] = None
    ) -> list[str]:
        """Generate all files and write them to disk.

        Parameters
        ----------
        cases:
            List of :class:`EnrichedTestCase` objects.
        output_dir:
            Root directory for output.  Falls back to ``config.output_dir``.

        Returns
        -------
        list[str]
            Absolute paths of every file written.
        """
        root = Path(output_dir or self.config.output_dir)
        written: list[str] = []
        for rel, content in self.generate_all(cases).items():
            dest = root / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(content, encoding="utf-8")
            written.append(str(dest.resolve()))
        return written
