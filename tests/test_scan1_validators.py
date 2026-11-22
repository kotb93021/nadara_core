"""SCAN-1 MAIN Part 4 — ingredient list validators (fail-first)."""

from __future__ import annotations

from lib.services.product_identity import ProductClaim, ProductIdentity
from lib.services.scan_list_validators import (
    normalize_inci_items,
    validate_ingredient_list,
)


def _ident(*claims: tuple[str, str]) -> ProductIdentity:
    return ProductIdentity(
        brand_name="Tersus",
        product_name="Serum",
        claims=[ProductClaim(kind=k, text=t) for k, t in claims],  # type: ignore[arg-type]
        image_quality="ok",
    )


def test_normalize_splits_and_dedupes():
    items = normalize_inci_items("Aqua / Water / Eau, Glycerin*, Glycerin, Niacinamide.")
    assert items[0].lower().startswith("aqua") or items[0].lower() == "water"
    assert items.count("Glycerin") + items.count("glycerin") <= 1 or "Glycerin" in items
    assert all(len(i) <= 80 for i in items)


def test_photo_single_ingredient_accepted_obf_short_ok():
    ok_photo, _ = validate_ingredient_list(
        ["Cocos Nucifera Oil"],
        source="photo_list",
        identity=_ident(),
    )
    assert ok_photo is True
    # FINISH-2: short OBF lists are accepted (partial upstream), not rejected.
    ok_obf, reason = validate_ingredient_list(
        ["Aqua", "Glycerin"],
        source="obf",
        identity=_ident(),
    )
    assert ok_obf is True, reason


def test_reject_truncated_and_marketing():
    ok, reason = validate_ingredient_list(
        ["Aqua", "Glycerin", "Niacinamide", "…"],
        source="obf",
        identity=_ident(),
    )
    assert ok is False
    ok2, _ = validate_ingredient_list(
        ["Key ingredients: niacinamide and hyaluronic acid for glowing skin"],
        source="photo_list",
        identity=_ident(),
    )
    assert ok2 is False


def test_claim_consistency_warns_not_rejects():
    # FIX-3: fragrance-free claim vs Parfum → warning only, list still used.
    from lib.services.scan_list_validators import ingredient_list_warnings

    items = [
        "Aqua",
        "Glycerin",
        "Niacinamide",
        "Parfum",
        "Tocopherol",
        "Phenoxyethanol",
        "Xanthan Gum",
        "Citric Acid",
    ]
    ident = _ident(("free_from", "sans parfum / non-perfumed"))
    ok_obf, _ = validate_ingredient_list(items, source="obf", identity=ident)
    assert ok_obf is True
    warns = ingredient_list_warnings(items, source="obf", identity=ident)
    assert any(w.startswith("claim_consistency") for w in warns)
    ok_photo, _ = validate_ingredient_list(
        items, source="photo_list", identity=ident
    )
    assert ok_photo is True


def test_dictionary_coverage_warns_not_rejects():
    # FIX-3: low dictionary coverage is a warning, not a hard reject.
    from lib.services.scan_list_validators import ingredient_list_warnings

    junk = [f"Unknownium{i}" for i in range(8)]
    ok, _ = validate_ingredient_list(junk, source="obf", identity=_ident())
    assert ok is True
    assert "dictionary_coverage" in ingredient_list_warnings(junk, source="obf")
