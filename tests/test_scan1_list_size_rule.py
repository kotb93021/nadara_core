"""SCAN-1 FINISH-2 — list-size rule (OBF/web full at >=5; 1–4 = partial merged)."""

from __future__ import annotations

from lib.services.product_identity import ProductClaim, ProductIdentity
from lib.services.scan_ingredient_policy import (
    MIN_INGREDIENTS_FOR_VERDICT,
    decide_ingredient_tier,
)
from lib.services.scan_list_validators import validate_ingredient_list
from lib.services.scan_resolution import resolve_ingredients


def _items(n: int) -> list[str]:
    base = [
        "Aqua",
        "Glycerin",
        "Niacinamide",
        "Panthenol",
        "Tocopherol",
        "Phenoxyethanol",
        "Xanthan Gum",
        "Citric Acid",
        "Allantoin",
        "Sodium Hyaluronate",
    ]
    return base[:n]


def test_min_ingredients_for_verdict_is_five():
    assert MIN_INGREDIENTS_FOR_VERDICT == 5


def test_nine_ingredient_web_list_full_verdict():
    text = ", ".join(_items(9))
    d = decide_ingredient_tier(
        ingredients_source="web_search",
        ingredients_text=text,
        grounding_host="sephora.com",
    )
    assert d.allow_verdict is True
    assert d.ingredients_partial is False
    ok, _ = validate_ingredient_list(_items(9), source="web_search")
    assert ok is True


def test_four_ingredient_web_list_partial_not_rejected():
    items = _items(4)
    ok, reason = validate_ingredient_list(items, source="web_search")
    assert ok is True, reason
    d = decide_ingredient_tier(
        ingredients_source="web_search",
        ingredients_text=", ".join(items),
        grounding_host="sephora.com",
    )
    assert d.allow_verdict is False
    assert d.ingredients_partial is True


def test_two_ingredient_web_list_partial():
    items = _items(2)
    ok, reason = validate_ingredient_list(items, source="web_search")
    assert ok is True, reason
    d = decide_ingredient_tier(
        ingredients_source="web_search",
        ingredients_text=", ".join(items),
        grounding_host="brand.com",
    )
    assert d.ingredients_partial is True
    assert d.allow_verdict is False


def test_six_ingredient_obf_list_full():
    items = _items(6)
    ok, reason = validate_ingredient_list(items, source="obf")
    assert ok is True, reason
    d = decide_ingredient_tier(
        ingredients_source="open_beauty_facts",
        ingredients_text=", ".join(items),
    )
    assert d.allow_verdict is True
    assert d.ingredients_partial is False


def test_three_token_marketing_text_rejected():
    ok, reason = validate_ingredient_list(
        ["Key ingredients: niacinamide and hyaluronic acid for glowing skin"],
        source="web_search",
    )
    assert ok is False
    assert reason


def test_short_web_list_merges_printed_claims(monkeypatch):
    """1–4 web ingredients merge (dedupe) with printed-info claims → partial."""
    from lib.services import ingredient_lookup_service as ils
    from lib.services import scan_resolution as sr
    from lib.services import web_lookup_budget as budget

    monkeypatch.setenv("SCAN_WEB_SEARCH_ENABLED", "true")
    budget.reset_for_tests()
    monkeypatch.setattr(sr, "lookup_open_beauty_facts", lambda *_a, **_k: None)

    def fake_web(name, brand="", **_k):
        return ils.IngredientLookupResult(
            ingredients_text="Aqua, Glycerin, Niacinamide, Panthenol",
            product_name=name,
            brand=brand,
            source="web_search",
            grounding_host="example.com",
            grounded_text=(
                "Ingredients: Aqua, Glycerin, Niacinamide, Panthenol."
            ),
        )

    monkeypatch.setattr(sr, "lookup_via_web_search", fake_web)

    ident = ProductIdentity(
        brand_name="Tersus",
        product_name="Facial Serum",
        variant="10% glycolic acid",
        claims=[ProductClaim(kind="active", text="10% glycolic acid")],
        image_quality="ok",
    )
    result = resolve_ingredients(ident, session=None, user_id=1)
    assert result.ingredient_basis == "partial"
    assert result.layer in {"web_existing", "web_search"}
    lows = {x.strip().lower() for x in result.ingredients_text.split(",")}
    assert "aqua" in lows
    assert "glycerin" in lows
    assert any("glycolic" in x for x in lows)
    # No invented tokens beyond web + dictionary-mapped claims.
    assert "retinol" not in lows
