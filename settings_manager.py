"""settings_manager.py — Persistent credential & configuration management.

Settings are stored in `.q2a_settings.json` (workspace root) and override
corresponding environment variables.  The file should be added to
``.gitignore`` — NEVER commit credentials to source control.

Priority order (highest wins):
  1. ``.q2a_settings.json``   — saved via the Settings UI
  2. ``.env`` / ``os.environ`` — legacy environment variables
  3. ``default`` argument      — caller-supplied fallback

Usage::

    from settings_manager import get_setting, save_settings, apply_to_env

    # Read a value
    base_url = get_setting("jira_base")

    # Save from UI form
    save_settings({"jira_base": "https://org.atlassian.net", ...})

    # Merge into os.environ so existing os.getenv() calls pick them up
    apply_to_env()
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional

# ─────────────────────────────────────────────────────────────────────────────
# File location
# ─────────────────────────────────────────────────────────────────────────────

SETTINGS_FILE = Path(__file__).parent / ".q2a_settings.json"

# ─────────────────────────────────────────────────────────────────────────────
# Mapping: settings key → environment variable name
# ─────────────────────────────────────────────────────────────────────────────

ENV_ALIASES: dict[str, str] = {
    # JIRA
    "jira_base":                "JIRA_BASE",
    "jira_user":                "JIRA_USER",
    "jira_token":               "JIRA_TOKEN",
    # Zephyr
    "zephyr_base":              "ZEPHYR_BASE",
    "zephyr_user":              "ZEPHYR_USER",
    "zephyr_pass":              "ZEPHYR_PASS",
    "zephyr_api_token":         "ZEPHYR_API_TOKEN",
    "zephyr_folder_id":         "ZEPHYR_TEST_FOLDER_ID",
    "zephyr_release_id":        "ZEPHYR_RELEASE_ID",
    # OpenAI / AI
    "openai_api_key":           "OPENAI_API_KEY",
    "openai_model":             "OPENAI_MODEL",
    "openai_vision_model":      "OPENAI_VISION_MODEL",
    # Confluence (new)
    "confluence_base":          "CONFLUENCE_BASE",
    "confluence_user":          "CONFLUENCE_USER",
    "confluence_token":         "CONFLUENCE_TOKEN",
    "confluence_default_space": "CONFLUENCE_SPACE",
    # General
    "output_dir":               "OUTPUT_DIR",
    "sqlite_db":                "SQLITE_DB",
    "hybrid_ai_weight":         "HYBRID_AI_WEIGHT",
}

# Reverse map for lookup
_ENV_TO_KEY: dict[str, str] = {v: k for k, v in ENV_ALIASES.items()}


# ─────────────────────────────────────────────────────────────────────────────
# Core helpers
# ─────────────────────────────────────────────────────────────────────────────

def load_settings() -> dict[str, str]:
    """Load and return the settings dict from disk.  Returns ``{}`` on error."""
    if SETTINGS_FILE.exists():
        try:
            data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            return {k: str(v) for k, v in data.items() if v is not None}
        except Exception:
            return {}
    return {}


def save_settings(data: dict[str, str]) -> None:
    """Persist *data* to disk.  Merges with existing settings (doesn't erase unrelated keys)."""
    existing = load_settings()
    merged = {**existing, **{k: str(v) for k, v in data.items()}}
    SETTINGS_FILE.write_text(json.dumps(merged, indent=2, ensure_ascii=False), encoding="utf-8")


def clear_settings() -> None:
    """Delete the settings file (resets to .env / env-var defaults)."""
    if SETTINGS_FILE.exists():
        SETTINGS_FILE.unlink()


def get_setting(key: str, default: Optional[str] = None) -> Optional[str]:
    """Read one setting.

    1. Looks in ``.q2a_settings.json``
    2. Falls back to the corresponding ``os.environ`` variable
    3. Returns *default* if not found anywhere
    """
    stored = load_settings()
    if key in stored and stored[key]:
        return stored[key]
    env_key = ENV_ALIASES.get(key, key.upper())
    env_val = os.environ.get(env_key)
    if env_val:
        return env_val
    return default


def apply_to_env(settings: Optional[dict] = None) -> None:
    """Merge settings into ``os.environ`` so legacy ``os.getenv()`` calls pick them up.

    Call once at application startup (and after saving new settings).
    """
    data = settings if settings is not None else load_settings()
    for key, val in data.items():
        if val:
            env_key = ENV_ALIASES.get(key, key.upper())
            os.environ[env_key] = str(val)


def get_all_effective() -> dict[str, str]:
    """Return all settings — file values first, then env-var fallbacks."""
    stored = load_settings()
    result: dict[str, str] = {}
    for key, env_key in ENV_ALIASES.items():
        val = stored.get(key) or os.environ.get(env_key, "")
        result[key] = val or ""
    return result


def mask(value: str, show_chars: int = 4) -> str:
    """Return a password-safe masked display of *value*."""
    if not value:
        return "— not set —"
    if len(value) <= show_chars:
        return "●" * len(value)
    return value[:show_chars] + "●" * min(16, len(value) - show_chars)


def connection_status_indicator(key: str) -> str:
    """Return a coloured Markdown badge for whether a setting has a value."""
    val = get_setting(key)
    if val:
        return "🟢 Configured"
    return "🔴 Not set"
