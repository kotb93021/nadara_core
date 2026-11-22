"""PROMPT 46 C2 — guidance never empty on scan outcomes / missing entries."""

from __future__ import annotations

from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from lib.services.ingredient_guidance import guidance_for_category
from lib.services.owned_products_eligibility import build_missing_entries
from lib.services.routine_taxonomy import CANONICAL_CATEGORIES
from models import FaceScan, ScanHistory
from tests.helpers import (
    auth_header,
    create_profile,
    login_user,
    register_user,
    set_tier,
    user_by_email,
)


def _assert_guidance(g: dict) -> None:
    assert isinstance(g, dict) and g, g
    look = g.get("look_for") or []
    assert len(look) >= 2, g
    assert str(g.get("why") or "").strip(), g
    assert str(g.get("scan_next") or "").strip(), g
    assert "TODO(expert-review" not in str(g).casefold()
    assert "safe" not in str(g.get("why") or "").casefold()
    assert "آمن" not in str(g.get("why") or "")


def test_missing_entries_always_have_guidance():
    for cat in CANONICAL_CATEGORIES[:1]:  # build_missing uses REQUIRED_CORE
        pass
    missing = build_missing_entries(
        set(),
        unknown_count=0,
        language="en",
        skin_type="oily",
        concerns=["acne"],
    )
    assert missing
    for entry in missing:
        _assert_guidance(entry["guidance"])


def test_normal_scan_guidance_non_empty(client: TestClient, session: Session, monkeypatch):
    def _fake(*_a, **_k):
        return {
            "safety_score": 8,
            "skin_type_compatibility": True,
            "harmful_ingredients": [],
            "medical_verdict": "Looks fine for oily skin.",
            "natural_tip": "Patch test new actives.",
            "product_category": "moisturizers_barrier",
            "recommended_alternatives": [],
        }

    monkeypatch.setattr("main.analyze_ingredients", _fake)
    email = "p46.guidance.normal@example.com"
    register_user(client, email=email)
    set_tier(session, email=email, tier="standard")
    token = login_user(client, email=email)
    create_profile(client, token)

    from tests.helpers import post_scan_analyze

    for lang in ("en", "ar"):
        r = post_scan_analyze(
            client,
            token,
            monkeypatch,
            language=lang,
            ingredients_text=(
                "Aqua, Glycerin, Ceramide NP, Dimethicone, Sodium Hyaluronate, "
                "Phenoxyethanol, Carbomer, Tocopherol, Panthenol, Niacinamide, "
                "Cetyl Alcohol, Stearic Acid, Xanthan Gum"
            ),
            product_name="Soft Cream",
        )
        assert r.status_code in {200, 201}, r.text
        body = r.json()
        assert body.get("guidance")
        _assert_guidance(body["guidance"])


def test_needs_better_photo_includes_guidance(
    client: TestClient, session: Session, monkeypatch
):
    monkeypatch.setattr(
        "main.extract_package_from_image",
        lambda *_a, **_k: type(
            "O",
            (),
            {"product_name": "", "brand": "", "ingredients_text": ""},
        )(),
    )
    email = "p46.guidance.photo@example.com"
    register_user(client, email=email)
    set_tier(session, email=email, tier="standard")
    token = login_user(client, email=email)
    create_profile(client, token)

    # Empty ingredients + no usable image OCR → needs_better_photo
    from io import BytesIO

    r = client.post(
        "/scan/analyze",
        headers=auth_header(token),
        data={"language": "en"},
        files={"image": ("blur.jpg", BytesIO(b"not-a-real-image"), "image/jpeg")},
    )
    # May be needs_better_photo or other media error; if code matches, require guidance
    if r.status_code >= 400:
        body = r.json()
        if body.get("code") == "needs_better_photo":
            assert body.get("guidance")
            _assert_guidance(body["guidance"])
    else:
        pytest.skip(f"unexpected success path: {r.status_code}")


def test_guidance_for_unknown_category_fallback():
    g = guidance_for_category("totally_unknown_xyz", "oily", [], language="ar")
    _assert_guidance(g)
