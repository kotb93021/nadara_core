"""Criteria-based scan alternatives — no brand names, sensitive avoids."""

from __future__ import annotations

from ai_service import (
    CompactAlt,
    CompactFlag,
    CompactIngredientAnalysis,
    RecommendedAlternative,
    alt_text_looks_branded,
    alts_contain_brand_like,
    ensure_sensitive_avoid_criteria,
    merge_flagged_into_avoid,
    _expand_compact_analysis,
)


def _alt(
    alt_id: str = "best_overall",
    *,
    product_type: str = "light gel moisturizer",
    look_for: list[str] | None = None,
    avoid: list[str] | None = None,
    hint: str = "gel — mid tier",
    why: str = "Gentle fit for oily skin.",
) -> CompactAlt:
    return CompactAlt(
        id=alt_id,
        product_type=product_type,
        look_for=look_for or ["niacinamide", "glycerin"],
        avoid=avoid or ["heavy oils"],
        texture_price_hint=hint,
        why=why,
    )


def test_alt_text_rejects_known_brands():
    assert alt_text_looks_branded("Try CeraVe PM lotion")
    assert alt_text_looks_branded("La Roche-Posay Toleriane")
    assert alt_text_looks_branded("The Ordinary Niacinamide 10%")
    assert not alt_text_looks_branded("light gel moisturizer")
    assert not alt_text_looks_branded("fragrance-free hydrating lotion")


def test_alts_contain_brand_like_detects_product_type():
    clean = CompactIngredientAnalysis(
        safety_score=7,
        skin_ok=True,
        flags=[],
        alts=[_alt()],
    )
    assert alts_contain_brand_like(clean) is False

    branded = CompactIngredientAnalysis(
        safety_score=7,
        skin_ok=True,
        flags=[],
        alts=[_alt(product_type="CeraVe Hydrating Cleanser")],
    )
    assert alts_contain_brand_like(branded) is True


def test_expand_emits_criteria_not_brands():
    compact = CompactIngredientAnalysis(
        safety_score=8,
        skin_ok=True,
        flags=[CompactFlag(id="Fragrance", why="irritant risk")],
        alts=[
            _alt("best_overall"),
            _alt("best_value", product_type="hydrating lotion"),
            _alt("best_budget", product_type="cream cleanser"),
        ],
    )
    out = _expand_compact_analysis(compact)
    alts = out["recommended_alternatives"]
    assert len(alts) == 3
    for item in alts:
        assert item["product_name"] == ""
        assert item["brand"] == ""
        assert item["product_type"]
        assert isinstance(item["look_for"], list)
        assert isinstance(item["avoid"], list)
        wire = RecommendedAlternative.model_validate(item)
        assert wire.product_name == ""
        assert wire.brand == ""


def test_merge_flagged_into_avoid():
    compact = CompactIngredientAnalysis(
        safety_score=5,
        skin_ok=False,
        flags=[
            CompactFlag(id="Fragrance", why="irritant"),
            CompactFlag(id="Alcohol Denat", why="drying"),
        ],
        alts=[_alt(avoid=["heavy oils"])],
    )
    merged = merge_flagged_into_avoid(compact)
    avoid_blob = " ".join(merged.alts[0].avoid).casefold()
    assert "fragrance" in avoid_blob
    assert "alcohol denat" in avoid_blob


def test_sensitive_high_always_includes_fragrance_eo_denat():
    compact = CompactIngredientAnalysis(
        safety_score=4,
        skin_ok=False,
        flags=[],
        alts=[
            _alt("best_overall", avoid=["SLS"]),
            _alt("best_value", avoid=[]),
            _alt("best_budget", avoid=["mineral oil"]),
        ],
    )
    out = ensure_sensitive_avoid_criteria(compact, "high", reason_lang="English")
    for alt in out.alts:
        blob = " ".join(alt.avoid).casefold()
        assert "fragrance" in blob or "parfum" in blob
        assert "essential oil" in blob
        assert "denatured alcohol" in blob or "alcohol denat" in blob


def test_sensitive_medium_ar_includes_avoid_defaults():
    compact = CompactIngredientAnalysis(
        safety_score=6,
        skin_ok=True,
        flags=[],
        alts=[_alt(avoid=[])],
    )
    out = ensure_sensitive_avoid_criteria(compact, "medium", reason_lang="Arabic")
    blob = " ".join(out.alts[0].avoid)
    assert "عطور" in blob or "بارفان" in blob
    assert "زيوت عطر" in blob
    assert "كحول" in blob or "Denat" in blob


def test_low_sensitivity_does_not_force_fragrance_avoid():
    compact = CompactIngredientAnalysis(
        safety_score=8,
        skin_ok=True,
        flags=[],
        alts=[_alt(avoid=["mineral oil"])],
    )
    out = ensure_sensitive_avoid_criteria(compact, "low", reason_lang="English")
    blob = " ".join(out.alts[0].avoid).casefold()
    assert "fragrance" not in blob
    assert out.alts[0].avoid == ["mineral oil"]


def test_fixtures_have_no_brand_names():
    """Guardrail: sample criteria strings used in docs/tests stay brand-free."""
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
