"""SCAN-1 FINISH C — OBF/web verdict threshold aligns with Part 4 (>=3)."""

from __future__ import annotations

from lib.services.scan_ingredient_policy import (
    MIN_INGREDIENTS_FOR_VERDICT,
    decide_ingredient_tier,
)


def test_min_ingredients_for_verdict_is_three():
    assert MIN_INGREDIENTS_FOR_VERDICT == 3


def test_nine_ingredient_web_list_allows_verdict():
    # Good Molecules-type serum (~9 INCI) must reach a verdict under Part 4.
    items = [
        "Aqua",
        "Niacinamide",
        "Glycerin",
        "Panthenol",
        "Sodium Hyaluronate",
        "Phenoxyethanol",
        "Citric Acid",
        "Xanthan Gum",
        "Allantoin",
    ]
    text = ", ".join(items)
    assert len(items) == 9
    assert len(items) >= MIN_INGREDIENTS_FOR_VERDICT
    decision = decide_ingredient_tier(
        ingredients_source="web_search",
        ingredients_text=text,
        grounding_host="sephora.com",
    )
    assert decision.allow_verdict is True
    assert decision.ingredients_partial is False
