"""PROMPT 50 — front-of-pack photos must still produce a report via name lookup."""

from __future__ import annotations

from tests.helpers import (
    auth_header,
    create_profile,
    login_user,
    register_user,
)


def _ready(client, email: str) -> str:
    register_user(client, email=email)
    token = login_user(client, email=email)
    create_profile(client, token)
    return token


def _ok_analyze(*_a, **_k):
    return {
        "safety_score": 8,
        "skin_type_compatibility": True,
        "harmful_ingredients": [],
        "medical_verdict": "Looks suitable for oily skin.",
        "natural_tip": "Patch test first.",
        "product_category": "moisturizers_barrier",
        "recommended_alternatives": [],
    }


class _FrontOcr:
    """~23-token style OCR: brand + name, no INCI list."""

    product_name = "Hydro Boost Water Gel"
    brand = "Neutrogena"
    ingredients_text = ""
    image_unclear = False


class _ClaimAsIngredientsOcr:
    """OCR wrongly puts marketing copy into INGREDIENTS — must still look up."""

    product_name = "Hydro Boost Water Gel"
    brand = "Neutrogena"
    ingredients_text = "Hydrating formula with hyaluronic acid"
    image_unclear = False


def test_front_pack_name_lookup_returns_report_not_400(client, monkeypatch):
    """Requirement: brand+name photo → 2xx report with analysis_source=name_lookup."""
    monkeypatch.setattr(
        "main.extract_package_from_image", lambda *_a, **_k: _FrontOcr()
    )

    class _Lookup:
        ingredients_text = (
            "Aqua, Glycerin, Dimethicone, Sodium Hyaluronate, "
            "Phenoxyethanol, Carbomer, Tocopherol, Panthenol, "
            "Niacinamide, Cetyl Alcohol, Stearic Acid, Xanthan Gum"
        )
        product_name = "Hydro Boost Water Gel"
        brand = "Neutrogena"
        source = "web_search"
        source_label = "Retailer INCI reprint"
        source_url = "https://www.sephora.com/product/hydro-boost"
        # PROMPT 50D — real lookups carry the host of a raw grounding chunk.
        grounding_host = "sephora.com"

    monkeypatch.setattr(
        "main.resolve_ingredients_by_product_identity",
        lambda *_a, **_k: _Lookup(),
    )
    monkeypatch.setattr("main.analyze_ingredients", _ok_analyze)

    token = _ready(client, "p50.frontlookup@example.com")
    r = client.post(
        "/scan/analyze",
        headers=auth_header(token),
        files={"image": ("front.jpg", b"\xff\xd8\xfffakejpeg", "image/jpeg")},
        data={"language": "en"},
    )
    assert r.status_code in {200, 201}, r.text
    body = r.json()
    assert body.get("code") not in {"needs_better_photo", "needs_back_label"}
    # SCAN-1 — web_validated / name lookup scored as a normal report (no provenance).
    assert body.get("analysis_source") == "ingredients_from_photo"
    assert "ingredients_source" not in body
    assert "lookup_notice" not in body
    assert int(body.get("safety_score") or 0) >= 7
    assert body.get("detected_brand")
    assert body.get("detected_product_name")
    assert body.get("guidance") is not None


def test_marketing_copy_inci_still_triggers_name_lookup(client, monkeypatch):
    """Weak OCR INCI text must not block the name-lookup path."""
    monkeypatch.setattr(
        "main.extract_package_from_image",
        lambda *_a, **_k: _ClaimAsIngredientsOcr(),
    )

    class _Lookup:
        ingredients_text = (
            "Aqua, Glycerin, Dimethicone, Sodium Hyaluronate, Phenoxyethanol, "
            "Carbomer, Tocopherol, Panthenol, Niacinamide, Cetyl Alcohol, "
            "Stearic Acid, Xanthan Gum"
        )
        product_name = "Hydro Boost Water Gel"
        brand = "Neutrogena"
        source = "open_beauty_facts"
        source_label = "Open Beauty Facts"

    monkeypatch.setattr(
        "main.resolve_ingredients_by_product_identity",
        lambda *_a, **_k: _Lookup(),
    )
    monkeypatch.setattr("main.analyze_ingredients", _ok_analyze)

    token = _ready(client, "p50.claiminci@example.com")
    r = client.post(
        "/scan/analyze",
        headers=auth_header(token),
        files={"image": ("front2.jpg", b"\xff\xd8\xfffakejpeg", "image/jpeg")},
        data={"language": "en"},
    )
    assert r.status_code in {200, 201}, r.text
    body = r.json()
    # SCAN-1 — scored lookup is a normal report to clients.
    assert body.get("analysis_source") == "ingredients_from_photo"
    assert "lookup_notice" not in body


def test_photo_inci_sets_ingredients_from_photo(client, monkeypatch):
    class _BackOcr:
        product_name = "Hydro Boost"
        brand = "Neutrogena"
        ingredients_text = (
            "Aqua, Glycerin, Dimethicone, Sodium Hyaluronate, Phenoxyethanol, "
            "Carbomer, Tocopherol, Panthenol, Niacinamide, Cetyl Alcohol, "
            "Stearic Acid, Xanthan Gum, Citric Acid"
        )
        image_unclear = False

    monkeypatch.setattr(
        "main.extract_package_from_image", lambda *_a, **_k: _BackOcr()
    )
    monkeypatch.setattr("main.analyze_ingredients", _ok_analyze)
    # Lookup must NOT be required when real INCI is on the photo.
    monkeypatch.setattr(
        "main.resolve_ingredients_by_product_identity",
        lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("lookup called")),
    )

    token = _ready(client, "p50.photoinci@example.com")
    r = client.post(
        "/scan/analyze",
        headers=auth_header(token),
        files={"image": ("back.jpg", b"\xff\xd8\xfffakejpeg", "image/jpeg")},
        data={"language": "en"},
    )
    assert r.status_code in {200, 201}, r.text
    body = r.json()
    assert body.get("analysis_source") == "ingredients_from_photo"
    assert body.get("confidence") in {"exact", "high", None, ""} or body.get(
        "confidence"
    ) == "exact"


def test_nothing_identifiable_needs_better_photo_fast(client, monkeypatch):
    class _Blank:
        product_name = ""
        brand = ""
        ingredients_text = ""
        image_unclear = True

    monkeypatch.setattr(
        "main.extract_package_from_image", lambda *_a, **_k: _Blank()
    )
    token = _ready(client, "p50.blank@example.com")
    r = client.post(
        "/scan/analyze",
        headers=auth_header(token),
        files={"image": ("blank.jpg", b"\xff\xd8\xfffakejpeg", "image/jpeg")},
        data={"language": "en"},
    )
    assert r.status_code == 400, r.text
    body = r.json()
    assert body.get("code") == "needs_better_photo"  # FINISH-2 restore origin/main wire
    assert body.get("guidance") is not None
