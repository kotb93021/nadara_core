"""PROMPT 50B — ingredient-count policy for scan verdicts.

MIN_INGREDIENTS_FOR_VERDICT is based on:
- Live eval name_lookup hits returning 3–10 ingredients (too short for a verdict)
- Open Beauty Facts samples for common retail SKUs (14–36; median ~23)

Below the threshold we still surface found ingredients and run allergy /
conflict checks, but we do not emit a pass-style score or medical verdict.
"""

from __future__ import annotations

import re

# Config constant — document wording in docs/EXPERT_REVIEW.md.
MIN_INGREDIENTS_FOR_VERDICT = 12

OBF_ATTRIBUTION = "Product data: Open Beauty Facts (ODbL)"


def count_ingredients(ingredients_text: str) -> int:
    """Count comma-separated INCI items, preferring an INGREDIENTS: line."""
    raw = ingredients_text or ""
    for line in raw.splitlines():
        if line.upper().startswith("INGREDIENTS:"):
            raw = line.split(":", 1)[1]
            break
    parts = [p.strip() for p in raw.replace("\n", ",").split(",") if p.strip()]
    # Drop PRODUCT:/BRAND: leftovers if the whole blob was passed.
    parts = [
        p
        for p in parts
        if not re.match(r"^(PRODUCT|BRAND)\s*:", p, flags=re.IGNORECASE)
    ]
    return len(parts)


def list_ingredients(ingredients_text: str) -> list[str]:
    raw = ingredients_text or ""
    for line in raw.splitlines():
        if line.upper().startswith("INGREDIENTS:"):
            raw = line.split(":", 1)[1]
            break
    parts = [p.strip() for p in raw.replace("\n", ",").split(",") if p.strip()]
    return [
        p
        for p in parts
        if not re.match(r"^(PRODUCT|BRAND)\s*:", p, flags=re.IGNORECASE)
    ]


def is_partial_ingredient_list(ingredients_text: str) -> bool:
    return count_ingredients(ingredients_text) < MIN_INGREDIENTS_FOR_VERDICT
