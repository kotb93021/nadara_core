"""SCAN-1 FINISH A — structured Vision JSON OCR (fail-first, canned outputs)."""

from __future__ import annotations

import json

from ai_service import PackageOcrResult, parse_package_ocr_payload
from lib.services.product_identity import needs_single_product


def test_era_sign_vs_tersus_on_pack():
    raw = {
        "brand": "Tersus",
        "brand_confidence": "high",
        "product_name": "Facial Cleanser Hydrating",
        "variant": "220 ml",
        "category": "cleanser",
        "claims": [{"kind": "active", "text": "hyaluronic acid"}],
        "barcode": "",
        "distinct_product_count": 1,
        "image_unclear": False,
        "ingredients_visible": "",
        "shop_sign_text_ignored": "ERA",
    }
    ocr = parse_package_ocr_payload(json.dumps(raw))
    assert ocr.brand == "Tersus"
    assert ocr.brand.lower() != "era"
    assert ocr.ocr_format == "json"
    assert ocr.product_name.startswith("Facial Cleanser")


def test_multi_product_frame():
    raw = {
        "brand": "Dr Rose",
        "brand_confidence": "medium",
        "product_name": "",
        "variant": "",
        "category": "unknown",
        "claims": [],
        "barcode": "",
        "distinct_product_count": 5,
        "image_unclear": False,
        "ingredients_visible": "",
    }
    ocr = parse_package_ocr_payload(json.dumps(raw))
    assert ocr.distinct_product_count >= 2
    assert needs_single_product(ocr.to_identity()) is True


def test_claims_glycolic_lactic():
    raw = {
        "brand": "Tersus",
        "brand_confidence": "high",
        "product_name": "Facial Serum",
        "variant": "10% glycolic acid + 5% lactic acid",
        "category": "serum",
        "claims": [
            {"kind": "percentage", "text": "10% glycolic acid"},
            {"kind": "percentage", "text": "5% lactic acid"},
        ],
        "barcode": "",
        "distinct_product_count": 1,
        "image_unclear": False,
        "ingredients_visible": "",
    }
    ocr = parse_package_ocr_payload(json.dumps(raw))
    kinds = {
        (c.kind if hasattr(c, "kind") else c.get("kind")) for c in ocr.claims
    }
    texts = " ".join(
        (c.text if hasattr(c, "text") else c.get("text") or "") for c in ocr.claims
    ).lower()
    assert "percentage" in kinds or "active" in kinds
    assert "glycolic" in texts and "lactic" in texts
    assert "10" in (ocr.variant or texts)


def test_barcode_and_single_ingredient_oil():
    raw = {
        "brand": "Tersus",
        "brand_confidence": "high",
        "product_name": "Cyperus Essential Oil",
        "variant": "60 ml",
        "category": "oil",
        "claims": [{"kind": "other", "text": "100% pure"}],
        "barcode": "6224000123456",
        "distinct_product_count": 1,
        "image_unclear": False,
        "ingredients_visible": "Cyperus Esculentus Oil",
    }
    ocr = parse_package_ocr_payload(json.dumps(raw))
    assert ocr.barcode_digits
    assert ocr.category == "oil"
    assert "oil" in (ocr.ingredients_text or ocr.product_name).lower()


def test_unreadable_photo():
    raw = {
        "brand": "",
        "brand_confidence": "none",
        "product_name": "",
        "variant": "",
        "category": "unknown",
        "claims": [],
        "barcode": "",
        "distinct_product_count": 0,
        "image_unclear": True,
        "ingredients_visible": "",
    }
    ocr = parse_package_ocr_payload(json.dumps(raw))
    assert ocr.image_unclear is True
    assert not (ocr.brand or ocr.product_name)


def test_invalid_json_falls_back_to_flat_parser():
    flat = (
        "PRODUCT: Salicylic Acid Cleanser\n"
        "BRAND: Tersus\n"
        "IMAGE_UNCLEAR: false\n"
        "INGREDIENTS:\n"
    )
    ocr = parse_package_ocr_payload(flat)
    assert ocr.ocr_format == "flat_fallback"
    assert ocr.brand == "Tersus"
    assert "Salicylic" in ocr.product_name


def test_package_ocr_result_has_extended_fields():
    r = PackageOcrResult(brand="X", product_name="Y")
    assert hasattr(r, "distinct_product_count")
    assert hasattr(r, "claims")
    assert hasattr(r, "ocr_format")
    assert hasattr(r, "to_identity")
