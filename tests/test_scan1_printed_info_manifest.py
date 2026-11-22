"""SCAN-1 FINISH B — printed-info rung on canned manifest identities (red)."""

from __future__ import annotations

from lib.services.product_identity import ProductClaim, ProductIdentity
from lib.services.scan_resolution import resolve_ingredients


def _id(**kw) -> ProductIdentity:
    return ProductIdentity(image_quality="ok", distinct_product_count=1, **kw)


def test_glycolic_vs_hyaluronic_serums_differ_and_never_merge():
    a = _id(
        brand_name="Tersus",
        product_name="Facial Serum",
        variant="10% glycolic acid + 5% lactic acid",
        claims=[
            ProductClaim(kind="percentage", text="10% glycolic acid"),
            ProductClaim(kind="percentage", text="5% lactic acid"),
        ],
    )
    b = _id(
        brand_name="Tersus",
        product_name="Facial Serum",
        variant="2% hyaluronic + 1% panthenol",
        claims=[
            ProductClaim(kind="percentage", text="2% hyaluronic"),
            ProductClaim(kind="percentage", text="1% panthenol"),
        ],
    )
    ra = resolve_ingredients(a, session=None)
    rb = resolve_ingredients(b, session=None)
    assert ra.ingredient_basis == "partial"
    assert rb.ingredient_basis == "partial"
    assert ra.ingredients_text != rb.ingredients_text
    assert "glycolic" in ra.ingredients_text.lower() or "lactic" in ra.ingredients_text.lower()
    assert "hyaluronic" in rb.ingredients_text.lower() or "panthenol" in rb.ingredients_text.lower()


def test_hydrating_vs_salicylic_cleanser_never_merge():
    a = _id(
        brand_name="Tersus",
        product_name="Facial Cleanser Hydrating",
        variant="hyaluronic acid",
        claims=[ProductClaim(kind="active", text="hyaluronic acid")],
    )
    b = _id(
        brand_name="Tersus",
        product_name="Salicylic Acid Cleanser",
        variant="2% SA + niacinamide",
        claims=[
            ProductClaim(kind="percentage", text="2% salicylic acid"),
            ProductClaim(kind="active", text="niacinamide"),
        ],
    )
    ra = resolve_ingredients(a, session=None)
    rb = resolve_ingredients(b, session=None)
    assert ra.ingredient_basis == "partial"
    assert rb.ingredient_basis == "partial"
    assert ra.ingredients_text != rb.ingredients_text


def test_oils_single_ingredient_partial():
    for name in ("Cyperus Essential Oil", "Coconut Oil Extra Virgin"):
        ident = _id(
            brand_name="Tersus",
            product_name=name,
            product_category="oil",
        )
        r = resolve_ingredients(ident, session=None)
        assert r.ingredient_basis in {"partial", "full"}
        assert r.ingredients_text
        assert len([x for x in r.ingredients_text.split(",") if x.strip()]) >= 1


def test_manifest_basis_expectations(monkeypatch):
    """Canned expected basis for representative manifest products (no live OCR)."""
    # Keep estimate off so this fixture stays about printed-info mapping.
    monkeypatch.setenv("SCAN_ESTIMATE_ENABLED", "false")
    monkeypatch.setattr(
        "lib.services.scan_resolution.lookup_open_beauty_facts",
        lambda *_a, **_k: None,
    )
    monkeypatch.setattr(
        "lib.services.scan_resolution.web_lookup_budget.web_lookup_enabled",
        lambda: False,
    )
    cases = [
        (
            _id(
                brand_name="Good Molecules",
                product_name="Niacinamide Serum",
                claims=[ProductClaim(kind="percentage", text="10% niacinamide")],
            ),
            "partial",
        ),
        (
            _id(
                brand_name="Simple",
                product_name="Replenishing Rich Moisturiser",
                claims=[
                    ProductClaim(kind="free_from", text="no perfume"),
                    ProductClaim(kind="active", text="pro-vitamins B5"),
                    ProductClaim(kind="active", text="panthenol"),
                ],
            ),
            "partial",
        ),
        (
            _id(
                brand_name="La Roche-Posay",
                product_name="Anthelios UVMune 400 Invisible Fluid",
                claims=[ProductClaim(kind="free_from", text="sans parfum")],
                variant="SPF 50+",
            ),
            # free-from alone is not an ingredient → none when estimate off
            "none",
        ),
    ]
    for ident, expected in cases:
        r = resolve_ingredients(ident, session=None)
        assert r.ingredient_basis == expected, (ident.product_name, r)
        if expected == "partial":
            # Never store partial in catalog — session None already; layer printed_info
            assert r.layer == "printed_info"
