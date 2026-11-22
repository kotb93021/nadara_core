"""SCAN-1 FIX-3 — OBF/web reject only for hard reasons (fail-first)."""

from __future__ import annotations

from lib.services.product_identity import ProductClaim, ProductIdentity
from lib.services.scan_list_validators import (
    ingredient_list_warnings,
    reject_multi_formula_web_list,
    validate_ingredient_list,
)

# Real photo-03 OBF Anthelios list (from FIX-3 diagnose).
_ANTHElios_OBF = [
    "Aqua",
    "Alcohol Denat.",
    "Silica",
    "Diisopropyl Adipate",
    "Diisopropyl Sebacate",
    "Ethylhexyl Triazone",
    "Butyl Methoxydibenzoylmethane",
    "Bis-Ethylhexyloxyphenol Methoxyphenyl Triazine",
    "Dicaprylyl Carbonate",
    "Glycerin",
    "Propanediol",
    "C12-22 Alkyl Acrylate/Hydroxyethylacrylate Copolymer",
    "Diethylamino Hydroxybenzoyl Hexyl Benzoate",
    "C12-15 Alkyl Benzoate",
    "Methoxypropylamino Cyclohexenylidene Ethoxyethylcyanoacetate",
    "Perlite",
    "Drometrizole Trisiloxane",
    "Acrylates/C10-30 Alkyl Acrylate Crosspolymer",
    "Citric Acid",
    "Disodium Phosphate",
    "Hydroxyacetophenone",
    "Hydroxyethylcellulose",
    "2-Mercaptonicotinoyl Glycine",
    "Pentaerythrityl Tetra-Di-T-Butyl Hydroxyhydrocinnamate",
    "Pentylene Glycol",
    "Polysorbate 60",
    "Sodium Phosphate",
    "Sodium Thiosulfate",
    "Terephthalylidene Dicamphor Sulfonic Acid",
    "Tocopherol",
    "Triethanolamine",
    "Trisodium Ethylenediamine Disuccinate",
]

_SIMPLE_WEB = [
    "Aqua",
    "Glycerin",
    "Paraffinum Liquidum",
    "Polyglyceryl-3 Methylglucose Distearate",
    "Niacinamide",
    "Dimethicone",
    "Cetyl Palmitate",
    "Cetyl Alcohol",
    "Panthenol",
    "Caprylyl Glycol",
    "Carbomer",
    "Phenoxyethanol",
    "Potassium Hydroxide",
    "Tocopheryl Acetate",
    "Acrylates/C10-30 Alkyl Acrylate Crosspolymer",
    "Disodium EDTA",
    "Pantolactone",
    "Borago Officinalis Seed Oil",
    "Potassium Carbonate",
    "Bisabolol",
    "Citric Acid",
    "Pentylene Glycol",
    "Urea",
    "Lactic Acid",
    "Sodium Lactate",
    "Serine",
    "Sorbitol",
    "Sodium Chloride",
    "Allantoin",
]

_GM_WEB = [
    "Water",
    "Niacinamide",
    "Dipropylene Glycol",
    "1,2-Hexanediol",
    "Glycerin",
    "Betaine",
    "Ammonium Acryloyldimethyltaurate/VP Copolymer",
    "Xanthan Gum",
    "Ethylhexylglycerin",
]


def test_photo03_obf_list_passes():
    ok, reason = validate_ingredient_list(
        _ANTHElios_OBF, source="obf", identity=None
    )
    assert ok is True, reason


def test_photo01_web_list_passes():
    ok, reason = validate_ingredient_list(
        _SIMPLE_WEB, source="web_search", identity=None, grounded_text=", ".join(_SIMPLE_WEB)
    )
    assert ok is True, reason


def test_photo02_web_list_passes_with_locant():
    grounded = ", ".join(_GM_WEB)
    ok, reason = validate_ingredient_list(
        _GM_WEB, source="web_search", identity=None, grounded_text=grounded
    )
    assert ok is True, reason


def test_marketing_paragraph_rejected():
    ok, reason = validate_ingredient_list(
        ["This luxurious cream deeply nourishes skin for a radiant glow all day."],
        source="obf",
        identity=None,
    )
    assert ok is False
    assert reason in {"marketing_or_key_ingredients", "not_inci_shaped", "empty"}


def test_truncated_list_rejected():
    ok, reason = validate_ingredient_list(
        ["Aqua", "Glycerin", "Niacinamide", "…"],
        source="web_search",
        identity=None,
    )
    assert ok is False
    assert reason == "truncated"


def test_multi_formula_no_longer_hard_reject_but_warns():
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
    ok, reason = validate_ingredient_list(
        items,
        source="web_search",
        identity=ProductIdentity(brand_name="X", product_name="Y"),
        grounded_text=grounded,
    )
    assert ok is True, reason
    warnings = ingredient_list_warnings(
        items, source="web_search", identity=None, grounded_text=grounded
    )
    assert "variant_uncertain" in warnings


def test_dictionary_coverage_is_warning_not_reject():
    junk = [f"Unknownium{i}" for i in range(8)]
    ok, reason = validate_ingredient_list(junk, source="obf", identity=None)
    assert ok is True, reason
    warnings = ingredient_list_warnings(junk, source="obf")
    assert "dictionary_coverage" in warnings


def test_claim_consistency_is_warning_not_reject():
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
    ident = ProductIdentity(
        brand_name="Tersus",
        product_name="Serum",
        claims=[ProductClaim(kind="free_from", text="sans parfum / non-perfumed")],
    )
    ok, reason = validate_ingredient_list(items, source="obf", identity=ident)
    assert ok is True, reason
    warnings = ingredient_list_warnings(items, source="obf", identity=ident)
    assert any(w.startswith("claim_consistency") for w in warnings)


def test_reject_multi_formula_helper_still_detects():
    """Helper remains for warning flag; no longer a hard validate reject."""
    grounded = """
    Original formula Ingredients: Aqua, Glycerin, Niacinamide, Panthenol,
    Tocopherol, Phenoxyethanol, Xanthan Gum, Citric Acid, Allantoin.

    Reformulated 2024 Ingredients: Aqua, Glycerin, Salicylic Acid, Panthenol,
    Tocopherol, Phenoxyethanol, Xanthan Gum, Citric Acid, Squalane.
    """
    reject, reason = reject_multi_formula_web_list(grounded, variant_tokens=[])
    assert reject is True
    assert "multi_formula" in reason
