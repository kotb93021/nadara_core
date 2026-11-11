"""Human display labels for category/concern codes (PROMPT 46C/46D).

Data lives in data/display_labels.json — never hardcode Arabic in mobile Dart.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable

_DATA = Path(__file__).resolve().parents[2] / "data" / "display_labels.json"

# Arabic list comma (PROMPT 46D) — never ASCII "," between Arabic words.
AR_LIST_SEP = "، "
EN_LIST_SEP = ", "


@lru_cache(maxsize=1)
def _raw() -> dict[str, Any]:
    return json.loads(_DATA.read_text(encoding="utf-8"))


def clear_display_label_cache() -> None:
    _raw.cache_clear()


def category_codes() -> tuple[str, ...]:
    return tuple((_raw().get("categories") or {}).keys())


def concern_codes() -> tuple[str, ...]:
    return tuple((_raw().get("concerns") or {}).keys())


def category_label(code: str | None, language: str = "en") -> str:
    lang = "ar" if str(language or "en").lower().startswith("ar") else "en"
    key = str(code or "").strip()
    entry = (_raw().get("categories") or {}).get(key) or {}
    label = str(entry.get(lang) or entry.get("en") or "").strip()
    return label or key.replace("_", " ")


def concern_label(code: str | None, language: str = "en") -> str:
    lang = "ar" if str(language or "en").lower().startswith("ar") else "en"
    key = str(code or "").strip()
    entry = (_raw().get("concerns") or {}).get(key) or {}
    label = str(entry.get(lang) or entry.get("en") or "").strip()
    return label or key.replace("_", " ")


def join_labels(labels: Iterable[str | None], *, language: str = "en") -> str:
    """Join display labels with a language-appropriate list separator."""
    lang = "ar" if str(language or "en").lower().startswith("ar") else "en"
    parts = [str(x).strip() for x in labels if str(x or "").strip()]
    if not parts:
        return ""
    sep = AR_LIST_SEP if lang == "ar" else EN_LIST_SEP
    return sep.join(parts)
