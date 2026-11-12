"""PROMPT 50D — lookup query must not repeat the brand (trace: 'Tersus Tersus ...')."""

from lib.services.ingredient_lookup_service import _product_label


def test_brand_not_duplicated_when_name_starts_with_brand():
    assert _product_label("Tersus Eau de Parfum", "Tersus") == "Tersus Eau de Parfum"
    assert (
        _product_label("tersus anti-dandruff shampoo", "Tersus")
        == "Tersus anti-dandruff shampoo"
    )


def test_brand_prefixed_when_name_lacks_brand():
    assert _product_label("Hydrating Cleanser", "CeraVe") == "CeraVe Hydrating Cleanser"


def test_unknown_parts_dropped():
    assert _product_label("unknown", "CeraVe") == "CeraVe"
    assert _product_label("Hydrating Cleanser", "unknown") == "Hydrating Cleanser"
