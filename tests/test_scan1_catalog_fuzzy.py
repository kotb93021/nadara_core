"""SCAN-1 MAIN Part 2 — catalog normalization + fuzzy non-merge (fail-first)."""

from __future__ import annotations

from lib.services.product_catalog import (
    catalog_keys_match,
    normalize_product_key,
)


def test_normalization_strips_size_and_arabic_alefs():
    a = normalize_product_key("Tersus", "Facial Serum 30 ml", "10% glycolic")
    b = normalize_product_key("tersus", "Facial Serum", "10% glycolic")
    assert a.brand_norm == b.brand_norm == "tersus"
    assert "ml" not in a.product_norm
    # Arabic alef unification
    c = normalize_product_key("أكيو", "سيروم", "")
    d = normalize_product_key("اكيو", "سيروم", "")
    assert c.brand_norm == d.brand_norm


def test_non_merge_glycolic_vs_hyaluronic_serums():
    a = normalize_product_key(
        "Tersus", "Facial Serum", "10% glycolic acid + 5% lactic acid"
    )
    b = normalize_product_key(
        "Tersus", "Facial Serum", "2% hyaluronic + 1% panthenol"
    )
    assert catalog_keys_match(a, b) is False


def test_non_merge_moisturizer_variants():
    a = normalize_product_key(
        "Tersus",
        "Moisturizer Gel Cream",
        "niacinamide + hyaluronic acid",
    )
    b = normalize_product_key(
        "Tersus",
        "Facial Moisturizer Gel",
        "aloe vera + hyaluronic acid",
    )
    assert catalog_keys_match(a, b) is False


def test_non_merge_cleanser_variants():
    a = normalize_product_key(
        "Tersus", "Facial Cleanser Hydrating", "hyaluronic acid"
    )
    b = normalize_product_key(
        "Tersus", "Salicylic Acid Cleanser", "2% SA + niacinamide"
    )
    assert catalog_keys_match(a, b) is False


def test_must_merge_same_salicylic_cleanser():
    a = normalize_product_key(
        "Tersus", "Salicylic Acid Cleanser", "2% SA + niacinamide"
    )
    b = normalize_product_key(
        "Tersus", "Salicylic Acid Cleanser", "2% SA + niacinamide 220 ml"
    )
    assert catalog_keys_match(a, b) is True


def test_spf_conflict_is_miss():
    a = normalize_product_key("LRP", "Anthelios", "SPF 30")
    b = normalize_product_key("LRP", "Anthelios", "SPF 50")
    assert catalog_keys_match(a, b) is False
