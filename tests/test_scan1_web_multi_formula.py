"""SCAN-1 FINISH F — reject web lists when grounded text shows multiple formulas."""

from __future__ import annotations

from lib.services.product_identity import ProductIdentity
from lib.services.scan_list_validators import (
    reject_multi_formula_web_list,
    validate_ingredient_list,
)


def test_single_list_accepted():
    grounded = """
    Ingredients: Aqua, Glycerin, Niacinamide, Panthenol, Tocopherol,
    Phenoxyethanol, Xanthan Gum, Citric Acid, Sodium Hyaluronate.
    """
    reject, reason = reject_multi_formula_web_list(
        grounded,
        variant_tokens=["10%", "glycolic"],
    )
    assert reject is False
    assert reason == ""


def test_two_formulas_without_deciding_variant_rejected():
    grounded = """
    Original formula Ingredients: Aqua, Glycerin, Niacinamide, Panthenol,
    Tocopherol, Phenoxyethanol, Xanthan Gum, Citric Acid, Allantoin.

    Reformulated 2024 Ingredients: Aqua, Glycerin, Salicylic Acid, Panthenol,
    Tocopherol, Phenoxyethanol, Xanthan Gum, Citric Acid, Squalane.
    """
    reject, reason = reject_multi_formula_web_list(
        grounded,
        variant_tokens=[],
    )
    assert reject is True
    assert "multi_formula" in reason


def test_variant_tokens_decide_keeps_matching_list():
    grounded = """
    10% Glycolic formula Ingredients: Aqua, Glycolic Acid, Glycerin,
    Niacinamide, Panthenol, Tocopherol, Phenoxyethanol, Xanthan Gum, Citric Acid.

    2% Hyaluronic formula Ingredients: Aqua, Sodium Hyaluronate, Glycerin,
    Panthenol, Tocopherol, Phenoxyethanol, Xanthan Gum, Citric Acid, Allantoin.
    """
    reject, reason = reject_multi_formula_web_list(
        grounded,
        variant_tokens=["10%", "glycolic"],
    )
    assert reject is False
    assert reason == ""


def test_validate_web_search_integrates_multi_formula():
    grounded = """
    Version A Ingredients: Aqua, Glycerin, Niacinamide, Panthenol, Tocopherol,
    Phenoxyethanol, Xanthan Gum, Citric Acid, Allantoin.

    Version B Ingredients: Aqua, Glycerin, Salicylic Acid, Panthenol, Tocopherol,
    Phenoxyethanol, Xanthan Gum, Citric Acid, Squalane.
    """
    items = [
        "Aqua",
        "Glycerin",
        "Niacinamide",
        "Panthenol",
        "Tocopherol",
        "Phenoxyethanol",
        "Xanthan Gum",
        "Citric Acid",
        "Allantoin",
    ]
    ident = ProductIdentity(
        brand_name="Good Molecules",
        product_name="Serum",
        variant="",
    )
    ok, reason = validate_ingredient_list(
        items,
        source="web_search",
        identity=ident,
        grounded_text=grounded,
    )
    assert ok is False
    assert "multi_formula" in reason
