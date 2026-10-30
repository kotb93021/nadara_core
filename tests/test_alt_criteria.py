"""Legacy brand-needle helpers kept for regression; alts schema removed (PROMPT 26)."""

from __future__ import annotations

from ai_service import (
    CompactFlag,
    CompactIngredientAnalysis,
    alt_text_looks_branded,
    _expand_compact_analysis,
)


def test_alt_text_rejects_known_brands():
    assert alt_text_looks_branded("Try CeraVe PM lotion")
    assert alt_text_looks_branded("La Roche-Posay Toleriane")
    assert alt_text_looks_branded("The Ordinary Niacinamide 10%")
    assert not alt_text_looks_branded("light gel moisturizer")
    assert not alt_text_looks_branded("fragrance-free hydrating lotion")


def test_expand_emits_empty_alternatives():
    compact = CompactIngredientAnalysis(
        safety_score=8,
        skin_ok=True,
        flags=[CompactFlag(id="Fragrance", why="irritant risk")],
    )
    out = _expand_compact_analysis(compact)
    assert out["recommended_alternatives"] == []
    assert out["harmful_ingredients"] == [
        {"name": "Fragrance", "reason": "irritant risk"}
    ]


def test_fixtures_have_no_brand_names():
    samples = [
        "light gel moisturizer",
        "hydrating lotion",
        "simple cream cleanser",
        "niacinamide",
        "glycerin",
        "fragrance / parfum",
        "essential oils",
        "denatured alcohol (Alcohol Denat.)",
    ]
    for s in samples:
        assert not alt_text_looks_branded(s), s
