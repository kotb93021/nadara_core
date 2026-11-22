"""SCAN-1 FIX-3 — chemical locant commas must not split INCI tokens (fail-first)."""

from __future__ import annotations

from lib.services.ingredient_lookup_service import _clean_ingredients, _keep_tokens_present_in
from lib.services.scan_ingredient_policy import count_ingredients, list_ingredients
from lib.services.scan_list_validators import normalize_inci_items


def test_normalize_preserves_12_hexanediol():
    items = normalize_inci_items(
        "Aqua, Niacinamide, 1,2-Hexanediol, Glycerin, Betaine"
    )
    joined = "|".join(items)
    assert "1,2-Hexanediol" in joined or "1,2-hexanediol" in joined.lower()
    assert "1" not in items
    assert not any(i.lower().startswith("2-hexane") for i in items)


def test_list_and_count_ingredients_preserve_locants():
    text = "INGREDIENTS: Water, 1,2-Hexanediol, Glycerin"
    listed = list_ingredients(text)
    assert "1,2-Hexanediol" in listed
    assert "1" not in listed
    assert count_ingredients(text) == 3


def test_clean_ingredients_preserves_locants():
    from lib.services.scan_list_validators import split_inci_list

    cleaned = _clean_ingredients("Water, 1,2-Hexanediol, Glycerin")
    assert "1,2-Hexanediol" in cleaned
    parts = split_inci_list(cleaned)
    assert len(parts) == 3
    assert "1" not in parts


def test_keep_tokens_present_preserves_locants():
    from lib.services.scan_list_validators import split_inci_list

    grounded = "The formula contains Water, 1,2-Hexanediol and Glycerin."
    kept = _keep_tokens_present_in("Water, 1,2-Hexanediol, Glycerin", grounded)
    assert "1,2-Hexanediol" in kept
    assert "1" not in split_inci_list(kept)
