"""SCAN-1 MAIN Part 1 — identification hardening (fail-first)."""

from __future__ import annotations

import pytest

from lib.services.barcode_ean import is_valid_ean13
from lib.services.product_identity import (
    IDENTITY_PROMPT_RULES,
    ProductClaim,
    ProductIdentity,
    is_unreadable,
    map_category_for_legacy_clients,
    needs_single_product,
    resolve_category_chain,
)


def test_identity_prompt_mentions_pack_brand_not_signage():
    text = IDENTITY_PROMPT_RULES.lower()
    assert "pack" in text or "package" in text or "on the product" in text
    assert "shop" in text or "signage" in text or "shelf" in text or "banner" in text
    assert "ignore" in text
    assert "tilted" in text or "hand-held" in text or "handheld" in text or "outdoor" in text
    assert "image_quality" in text or "image quality" in text


def test_distinct_product_count_ge_2_means_needs_single_product():
    ident = ProductIdentity(
        brand_name="Dr Rose",
        product_name="",
        distinct_product_count=2,
        image_quality="ok",
    )
    assert needs_single_product(ident) is True
    assert needs_single_product(
        ProductIdentity(
            brand_name="Tersus",
            product_name="Coconut Oil",
            distinct_product_count=1,
            image_quality="ok",
        )
    ) is False


def test_identical_copies_count_as_one():
    """Several identical bottles of one SKU → distinct_product_count == 1."""
    ident = ProductIdentity(
        brand_name="Tersus",
        product_name="Coconut Oil Extra Virgin",
        distinct_product_count=1,
        image_quality="ok",
    )
    assert needs_single_product(ident) is False


def test_image_quality_not_ok_only_when_unreadable():
    blurry_named = ProductIdentity(
        brand_name="Tersus",
        product_name="Serum",
        image_quality="blurry",
    )
    # Helper: unreadable for retake only when neither brand nor name readable
    assert is_unreadable(
        ProductIdentity(brand_name="", product_name="", image_quality="blurry")
    )
    assert is_unreadable(
        ProductIdentity(
            brand_name="", product_name="", image_quality="not_a_product"
        )
    )
    assert not is_unreadable(blurry_named)
    assert not is_unreadable(
        ProductIdentity(
            brand_name="Tersus", product_name="Serum", image_quality="ok"
        )
    )


def test_category_chain_model_medium_wins():
    ident = ProductIdentity(
        brand_name="Tersus",
        product_name="Mystery",
        product_category="serum",
        category_confidence="medium",
        image_quality="ok",
    )
    cat, source = resolve_category_chain(ident)
    assert cat == "serum"
    assert source == "model"


def test_category_chain_keyword_fallback():
    ident = ProductIdentity(
        brand_name="Tersus",
        product_name="Facial Cleanser Hydrating",
        product_category=None,
        category_confidence="none",
        image_quality="ok",
    )
    cat, source = resolve_category_chain(ident)
    assert cat == "cleanser"
    assert source == "keyword"


def test_category_chain_null_continues():
    ident = ProductIdentity(
        brand_name="Acme",
        product_name="Formula X",
        product_category=None,
        category_confidence="none",
        image_quality="ok",
    )
    cat, source = resolve_category_chain(ident)
    assert cat is None
    assert source in {"unresolved", "null", None} or source == "unresolved"


def test_brand_missing_name_present_ok():
    ident = ProductIdentity(
        brand_name="",
        brand_confidence="none",
        product_name="Anthelios UVMune 400",
        image_quality="ok",
    )
    assert not is_unreadable(ident)
    assert not needs_single_product(ident)


def test_ean13_checksum_validator():
    # Valid EAN-13 (checksum ok); Egyptian-style 622 prefix example with valid check
    assert is_valid_ean13("5901234123457") is True
    assert is_valid_ean13("5901234123456") is False
    assert is_valid_ean13("123") is False
    assert is_valid_ean13("") is False
    assert is_valid_ean13(None) is False


def test_map_category_for_legacy_clients():
    assert map_category_for_legacy_clients("serum") in {
        "serums_treatments",
        "serum",
    }
    assert map_category_for_legacy_clients("hair_care") in {"unknown", "other"}
    assert map_category_for_legacy_clients("oil") in {"unknown", "other"}
    assert map_category_for_legacy_clients(None) in {"unknown", "other", None}


def test_claims_structure():
    ident = ProductIdentity(
        brand_name="Simple",
        product_name="Replenishing Rich Moisturiser",
        claims=[
            ProductClaim(kind="free_from", text="no perfume"),
            ProductClaim(kind="active", text="pro-vitamins B5+E"),
        ],
        image_quality="ok",
    )
    assert ident.claims[0].kind == "free_from"
    assert "perfume" in ident.claims[0].text.lower()
