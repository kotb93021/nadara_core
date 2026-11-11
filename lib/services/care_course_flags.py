"""Care-course feature flags (PROMPT 46D)."""

from __future__ import annotations

import os


def _env_flag(name: str, default: str = "true") -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "on"}


def care_course_enabled() -> bool:
    """Kill switch — when false, care-course APIs refuse and chat ignores courses."""
    return _env_flag("CARE_COURSE_ENABLED", "true")
