"""PROMPT 50B — identity_only + partial-list policy."""

from __future__ import annotations

from lib.services.scan_ingredient_policy import (
    MIN_INGREDIENTS_FOR_VERDICT,
    is_partial_ingredient_list,
)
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


def _long_inci(n: int = 15) -> str:
    base = [
        "Aqua",
        "Glycerin",
        "Dimethicone",
        "Sodium Hyaluronate",
        "Phenoxyethanol",
        "Carbomer",
        "Tocopherol",
        "Panthenol",
        "Niacinamide",
        "Cetyl Alcohol",
        "Stearic Acid",
        "Caprylic/Capric Triglyceride",
        "Xanthan Gum",
        "Citric Acid",
        "Sodium Hydroxide",
        "Disodium EDTA",
        "Squalane",
        "Ceramide NP",
    ]
    return ", ".join(base[: max(n, 1)])


class _FrontOcr:
    product_name = "Hydro Boost Water Gel"
    brand = "Neutrogena"
    ingredients_text = ""
    image_unclear = False


def test_min_ingredients_threshold_constant():
    assert MIN_INGREDIENTS_FOR_VERDICT == 5  # SCAN-1 FINISH-2 (was 3, then 12)
    # Photo lists are never partial by count (PROMPT 50C).
    assert is_partial_ingredient_list(_long_inci(2), ingredients_source="label") is False
    assert (
        is_partial_ingredient_list(
            _long_inci(MIN_INGREDIENTS_FOR_VERDICT - 1),
            ingredients_source="open_beauty_facts",
        )
        is True
    )
    assert (
        is_partial_ingredient_list(
            _long_inci(MIN_INGREDIENTS_FOR_VERDICT),
            ingredients_source="open_beauty_facts",
        )
        is False
    )


def test_identity_only_when_lookup_misses(client, monkeypatch):
    monkeypatch.setattr(
        "main.extract_package_from_image", lambda *_a, **_k: _FrontOcr()
    )
    monkeypatch.setattr(
        "main.resolve_ingredients_by_product_identity",
        lambda *_a, **_k: None,
    )
    monkeypatch.setattr(
        "main.analyze_ingredients",
        lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("analyze called")),
    )

    token = _ready(client, "p50b.identity@example.com")
    r = client.post(
        "/scan/analyze",
        headers=auth_header(token),
        files={"image": ("front.jpg", b"\xff\xd8\xfffakejpeg", "image/jpeg")},
        data={"language": "en"},
    )
    assert r.status_code in {200, 201}, r.text
    body = r.json()
    assert body.get("analysis_source") == "identity_only"
    assert body.get("confidence") == "none"
    assert body.get("ingredients_partial") is False
    assert body.get("safety_score") == 0
    assert body.get("detected_brand")
    assert body.get("detected_product_name")
    assert body.get("guidance") is not None
    # SCAN-1 MAIN — neutral final copy in medical_verdict; no provenance fields.
    notice = (body.get("medical_verdict") or "").lower()
    assert "ingredient" in notice or "can't check" in notice or "noted" in notice
    assert "safe" not in notice
    assert "lookup_notice" not in body
    assert body.get("code") is None


def test_partial_below_threshold_no_score(client, monkeypatch):
    """OBF short lists are partial; photo short lists are scored (50C)."""
    short = _long_inci(MIN_INGREDIENTS_FOR_VERDICT - 1)

    class _Front:
        product_name = "Hydro Boost"
        brand = "Neutrogena"
        ingredients_text = ""
        image_unclear = False

    class _Lookup:
        ingredients_text = short
        product_name = "Hydro Boost"
        brand = "Neutrogena"
        source = "open_beauty_facts"
        source_label = "Open Beauty Facts"
        source_url = "https://world.openbeautyfacts.org/product/1"

    monkeypatch.setattr(
        "main.extract_package_from_image", lambda *_a, **_k: _Front()
    )
    monkeypatch.setattr(
        "main.resolve_ingredients_by_product_identity",
        lambda *_a, **_k: _Lookup(),
    )
    monkeypatch.setattr(
        "main.analyze_ingredients",
        lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("analyze called")),
    )

    token = _ready(client, "p50b.partial.below@example.com")
    r = client.post(
        "/scan/analyze",
        headers=auth_header(token),
        files={"image": ("front.jpg", b"\xff\xd8\xfffakejpeg", "image/jpeg")},
        data={"language": "en"},
    )
    assert r.status_code in {200, 201}, r.text
    body = r.json()
    assert body.get("ingredients_partial") is True
    assert body.get("safety_score") == 0
    assert len(body.get("found_ingredients") or []) == MIN_INGREDIENTS_FOR_VERDICT - 1
    notice = (body.get("medical_verdict") or "").lower()
    assert "incomplete" in notice or "can't check" in notice or "noted" in notice
    assert "safe" not in notice
    assert "lookup_notice" not in body
    assert "ingredients_source" not in body


def test_at_threshold_runs_full_verdict(client, monkeypatch):
    exactly = _long_inci(MIN_INGREDIENTS_FOR_VERDICT)

    class _Ocr:
        product_name = "Hydro Boost"
        brand = "Neutrogena"
        ingredients_text = exactly
        image_unclear = False

    monkeypatch.setattr(
        "main.extract_package_from_image", lambda *_a, **_k: _Ocr()
    )
    monkeypatch.setattr("main.analyze_ingredients", _ok_analyze)

    token = _ready(client, "p50b.partial.at@example.com")
    r = client.post(
        "/scan/analyze",
        headers=auth_header(token),
        files={"image": ("back.jpg", b"\xff\xd8\xfffakejpeg", "image/jpeg")},
        data={"language": "en"},
    )
    assert r.status_code in {200, 201}, r.text
    body = r.json()
    assert body.get("ingredients_partial") is False
    assert body.get("safety_score") == 8
    assert body.get("analysis_source") == "ingredients_from_photo"


def test_above_threshold_runs_full_verdict(client, monkeypatch):
    long = _long_inci(MIN_INGREDIENTS_FOR_VERDICT + 3)

    class _Ocr:
        product_name = "Hydro Boost"
        brand = "Neutrogena"
        ingredients_text = long
        image_unclear = False

    monkeypatch.setattr(
        "main.extract_package_from_image", lambda *_a, **_k: _Ocr()
    )
    monkeypatch.setattr("main.analyze_ingredients", _ok_analyze)

    token = _ready(client, "p50b.partial.above@example.com")
    r = client.post(
        "/scan/analyze",
        headers=auth_header(token),
        files={"image": ("back.jpg", b"\xff\xd8\xfffakejpeg", "image/jpeg")},
        data={"language": "en"},
    )
    assert r.status_code in {200, 201}, r.text
    body = r.json()
    assert body.get("ingredients_partial") is False
    assert body.get("safety_score") == 8


def test_name_lookup_obf_attribution_in_notice(client, monkeypatch):
    monkeypatch.setattr(
        "main.extract_package_from_image", lambda *_a, **_k: _FrontOcr()
    )

    class _Lookup:
        ingredients_text = _long_inci(15)
        product_name = "Hydro Boost Water Gel"
        brand = "Neutrogena"
        source = "open_beauty_facts"
        source_label = "Open Beauty Facts"

    monkeypatch.setattr(
        "main.resolve_ingredients_by_product_identity",
        lambda *_a, **_k: _Lookup(),
    )
    monkeypatch.setattr("main.analyze_ingredients", _ok_analyze)

    token = _ready(client, "p50b.obf@example.com")
    r = client.post(
        "/scan/analyze",
        headers=auth_header(token),
        files={"image": ("front.jpg", b"\xff\xd8\xfffakejpeg", "image/jpeg")},
        data={"language": "en"},
    )
    assert r.status_code in {200, 201}, r.text
    body = r.json()
    # SCAN-1 — OBF attribution is not client-facing; scored/partial without provenance keys.
    assert "lookup_notice" not in body
    assert "ingredients_source" not in body
    assert "Open Beauty Facts" not in (body.get("medical_verdict") or "")
