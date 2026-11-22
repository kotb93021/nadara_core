"""SCAN-1 FIX-3 — printed name actives + estimate rung (fail-first)."""

from __future__ import annotations

from lib.services import ingredient_lookup_service as ils
from lib.services.product_identity import ProductClaim, ProductIdentity
from lib.services.scan_resolution import resolve_ingredients


def test_salicylic_in_product_name_yields_printed_partial(monkeypatch):
    monkeypatch.setenv("SCAN_ESTIMATE_ENABLED", "false")
    monkeypatch.setattr(
        "lib.services.scan_resolution.lookup_open_beauty_facts",
        lambda *_a, **_k: None,
    )
    monkeypatch.setattr(
        "lib.services.scan_resolution.lookup_via_web_search",
        lambda *_a, **_k: None,
    )
    monkeypatch.setattr(
        "lib.services.scan_resolution.web_lookup_budget.web_lookup_enabled",
        lambda: False,
    )
    ident = ProductIdentity(
        brand_name="Tersus",
        product_name="Salicylic acid cleanser",
        claims=[ProductClaim(kind="percentage", text="2% SA")],
        image_quality="ok",
        distinct_product_count=1,
    )
    r = resolve_ingredients(ident, session=None, user_id=1)
    assert r.layer == "printed_info"
    assert r.ingredient_basis == "partial"
    assert "salicylic" in r.ingredients_text.lower()


def test_estimate_enabled_defaults_on(monkeypatch):
    monkeypatch.delenv("SCAN_ESTIMATE_ENABLED", raising=False)
    assert ils.estimate_enabled() is True
    monkeypatch.setenv("SCAN_ESTIMATE_ENABLED", "false")
    assert ils.estimate_enabled() is False
    monkeypatch.setenv("SCAN_ESTIMATE_ENABLED", "0")
    assert ils.estimate_enabled() is False


def test_estimate_high_used_low_falls_to_printed(monkeypatch):
    monkeypatch.setenv("SCAN_ESTIMATE_ENABLED", "true")
    monkeypatch.setattr(
        "lib.services.scan_resolution.lookup_open_beauty_facts",
        lambda *_a, **_k: None,
    )
    monkeypatch.setattr(
        "lib.services.scan_resolution.lookup_via_web_search",
        lambda *_a, **_k: None,
    )
    monkeypatch.setattr(
        "lib.services.scan_resolution.web_lookup_budget.web_lookup_enabled",
        lambda: False,
    )

    def fake_estimate(*_a, **_k):
        return ils.IngredientLookupResult(
            ingredients_text="Aqua, Glycerin, Niacinamide, Panthenol, Tocopherol",
            product_name="Serum",
            brand="BrandX",
            source="estimate",
            source_label="estimate",
            estimate_confidence="high",
        )

    monkeypatch.setattr(ils, "lookup_via_estimate", fake_estimate)
    monkeypatch.setattr(
        "lib.services.scan_resolution.lookup_via_estimate", fake_estimate
    )

    ident = ProductIdentity(
        brand_name="BrandX",
        product_name="Mystery Serum",
        claims=[],
        image_quality="ok",
        distinct_product_count=1,
    )
    r = resolve_ingredients(ident, session=None, user_id=1)
    assert r.layer == "estimate"
    assert r.ingredient_basis == "estimated"
    assert "Aqua" in r.ingredients_text

    def fake_low(*_a, **_k):
        return ils.IngredientLookupResult(
            ingredients_text="Aqua, Glycerin, Niacinamide, Panthenol, Tocopherol",
            product_name="Invisible Fluid",
            brand="BrandY",
            source="estimate",
            source_label="estimate",
            estimate_confidence="low",
        )

    monkeypatch.setattr(ils, "lookup_via_estimate", fake_low)
    monkeypatch.setattr(
        "lib.services.scan_resolution.lookup_via_estimate", fake_low
    )
    # No mappable printed actives → reaches estimate; low → estimated_low
    # without using the guessed Aqua list.
    ident2 = ProductIdentity(
        brand_name="BrandY",
        product_name="Invisible Fluid SPF",
        claims=[ProductClaim(kind="free_from", text="sans parfum")],
        image_quality="ok",
        distinct_product_count=1,
    )
    r2 = resolve_ingredients(ident2, session=None, user_id=1)
    assert r2.ingredient_basis == "estimated_low"
    assert r2.layer == "estimate"
    assert "Aqua" not in (r2.ingredients_text or "")
