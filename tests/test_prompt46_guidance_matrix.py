"""PROMPT 46 Part C — guidance completeness matrix."""

from __future__ import annotations

import pytest

from lib.services.ingredient_guidance import (
    GUIDANCE_CATEGORIES,
    guidance_contains_banned_brand,
    guidance_for_category,
)
from lib.services.routine_taxonomy import CANONICAL_CATEGORIES

_SKINS = ("oily", "dry", "combination", "normal", "sensitive", "unknown", "")
_LANGS = ("ar", "en")


@pytest.mark.parametrize("category", CANONICAL_CATEGORIES)
@pytest.mark.parametrize("skin", _SKINS)
@pytest.mark.parametrize("lang", _LANGS)
def test_guidance_matrix_non_empty(category: str, skin: str, lang: str):
    g = guidance_for_category(category, skin or "unknown", [], language=lang)
    assert isinstance(g, dict) and g
    look = g.get("look_for") or []
    assert len(look) >= 2
    assert str(g.get("why") or "").strip()
    assert str(g.get("scan_next") or "").strip()
    assert "TODO(expert-review" not in str(g).casefold()
    assert "safe" not in str(g.get("why") or "").casefold()
    assert "آمن" not in str(g.get("why") or "")
    assert not guidance_contains_banned_brand(g)


def test_unknown_category_generic_fallback():
    g = guidance_for_category("not_a_real_category", "oily", [], language="en")
    assert g
    assert len(g.get("look_for") or []) >= 2
    assert g.get("why")
    assert g.get("scan_next")
    assert g.get("category") in set(GUIDANCE_CATEGORIES) | {"general", "unknown"}
