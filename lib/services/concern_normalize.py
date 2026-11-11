"""Normalize face-scan concerns to English codes (PROMPT 46B).

Stored scans may contain Arabic or free-text labels from older clients.
Lookup them via data/concern_aliases.json — never put Arabic match keys in
mobile Dart.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

_DATA = Path(__file__).resolve().parents[2] / "data" / "concern_aliases.json"

CANONICAL_CONCERNS: tuple[str, ...] = (
    "acne",
    "dryness",
    "oiliness",
    "dullness",
    "sensitivity",
    "pigmentation",
    "redness",
    "texture",
    "dark_circles",
    "fine_lines",
)


@lru_cache(maxsize=1)
def _alias_map() -> dict[str, str]:
    raw = json.loads(_DATA.read_text(encoding="utf-8"))
    out: dict[str, str] = {}
    for code, aliases in raw.items():
        code_n = str(code).strip().lower()
        out[code_n] = code_n
        for alias in aliases or []:
            key = str(alias).strip().lower()
            if key:
                out[key] = code_n
    return out


def normalize_concern(raw: Any) -> str | None:
    """Return a canonical English concern code, or None if unknown."""
    text = str(raw or "").strip()
    if not text:
        return None
    key = text.casefold()
    mapped = _alias_map().get(key)
    if mapped:
        return mapped
    # Substring fallback for phrases like "acne-prone cheeks".
    for alias, code in _alias_map().items():
        if len(alias) >= 4 and alias in key:
            return code
    return None


def normalize_concerns(raw: list[Any] | None) -> list[str]:
    """Deduped canonical codes; unknown entries dropped (never crash)."""
    out: list[str] = []
    seen: set[str] = set()
    for item in raw or []:
        code = normalize_concern(item)
        if code and code not in seen:
            seen.add(code)
            out.append(code)
    return out
