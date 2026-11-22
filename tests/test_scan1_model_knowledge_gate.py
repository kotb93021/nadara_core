"""SCAN-1 MAIN — Decision 1: model_knowledge gated OFF for users (fail-first).

SCAN_MODEL_KNOWLEDGE_ENABLED absent/false → production ladder never calls
lookup_via_model_knowledge. Explicit allow_model_knowledge=True (eval only)
may still reach it. Memory lists never become ingredient_basis full via the
request path.
"""

from __future__ import annotations

import os

import pytest

from lib.services import ingredient_lookup_service as ils
from lib.services import web_lookup_budget as budget
from tests.helpers import (
    auth_header,
    create_profile,
    login_user,
    mock_ocr_package,
    post_scan_analyze,
    register_user,
)


@pytest.fixture(autouse=True)
def _clean_flags(monkeypatch):
    monkeypatch.delenv("SCAN_MODEL_KNOWLEDGE_ENABLED", raising=False)
    monkeypatch.delenv("WEB_LOOKUP_ENABLED", raising=False)
    monkeypatch.delenv("SCAN_WEB_SEARCH_ENABLED", raising=False)
    monkeypatch.delenv("SCAN_EVAL_FORCE_OBF_MISS", raising=False)
    budget.reset_for_tests()
    yield
    budget.reset_for_tests()


def test_model_knowledge_enabled_defaults_off(monkeypatch):
    monkeypatch.delenv("SCAN_MODEL_KNOWLEDGE_ENABLED", raising=False)
    assert ils.model_knowledge_enabled() is False
    monkeypatch.setenv("SCAN_MODEL_KNOWLEDGE_ENABLED", "false")
    assert ils.model_knowledge_enabled() is False
    monkeypatch.setenv("SCAN_MODEL_KNOWLEDGE_ENABLED", "0")
    assert ils.model_knowledge_enabled() is False
    monkeypatch.setenv("SCAN_MODEL_KNOWLEDGE_ENABLED", "true")
    assert ils.model_knowledge_enabled() is True


def test_resolve_default_never_calls_model_knowledge(monkeypatch):
    seen = {"model": 0}

    monkeypatch.setattr(ils, "lookup_local_catalog", lambda *_a, **_k: None)
    monkeypatch.setattr(ils, "lookup_open_beauty_facts", lambda *_a, **_k: None)
    monkeypatch.setattr(ils, "lookup_via_web_search", lambda *_a, **_k: None)

    def fake_model(*_a, **_k):
        seen["model"] += 1
        return ils.IngredientLookupResult(
            ingredients_text="Aqua, Glycerin, Niacinamide, Parfum, Tocopherol",
            product_name="Serum",
            brand="Tersus",
            source="model_knowledge",
            source_label="Ciloria product database",
        )

    monkeypatch.setattr(ils, "lookup_via_model_knowledge", fake_model)
    steps: list[dict] = []
    out = ils.resolve_ingredients_by_product_identity(
        "Facial Serum", "Tersus", user_id=1, debug_steps=steps
    )
    assert out is None
    assert seen["model"] == 0
    mk = [s for s in steps if s.get("step") == "model_knowledge"]
    assert mk and mk[0]["result"] == "skipped"
    assert mk[0].get("reason") in {"disabled", "flag_off"}


def test_resolve_allow_model_knowledge_explicit_for_eval(monkeypatch):
    seen = {"model": 0}
    monkeypatch.setattr(ils, "lookup_local_catalog", lambda *_a, **_k: None)
    monkeypatch.setattr(ils, "lookup_open_beauty_facts", lambda *_a, **_k: None)
    monkeypatch.setattr(ils, "lookup_via_web_search", lambda *_a, **_k: None)

    def fake_model(*_a, **_k):
        seen["model"] += 1
        return ils.IngredientLookupResult(
            ingredients_text="Aqua, Glycerin, Niacinamide, Panthenol, Tocopherol",
            source="model_knowledge",
        )

    monkeypatch.setattr(ils, "lookup_via_model_knowledge", fake_model)
    out = ils.resolve_ingredients_by_product_identity(
        "Facial Serum",
        "Tersus",
        user_id=1,
        allow_model_knowledge=True,
    )
    assert seen["model"] == 1
    assert out is not None
    assert out.source == "model_knowledge"


def test_scan_analyze_never_reaches_model_knowledge(client, monkeypatch, session):
    """Request handler path: model_knowledge stays off; FIX-3 uses estimate/printed."""
    seen = {"model": 0, "estimate": 0}

    class _FrontOcr:
        product_name = "Mystery Fluid SPF"
        brand = "BrandZ"
        ingredients_text = ""
        image_unclear = False
        claims = []
        variant = ""
        distinct_product_count = 1

    monkeypatch.setattr("main.extract_package_from_image", lambda *_a, **_k: _FrontOcr())
    monkeypatch.setattr(ils, "lookup_local_catalog", lambda *_a, **_k: None)
    monkeypatch.setattr(ils, "lookup_open_beauty_facts", lambda *_a, **_k: None)
    monkeypatch.setattr(ils, "lookup_via_web_search", lambda *_a, **_k: None)
    monkeypatch.setattr(
        "lib.services.scan_resolution.lookup_open_beauty_facts",
        lambda *_a, **_k: None,
    )
    monkeypatch.setattr(
        "lib.services.scan_resolution.lookup_via_web_search",
        lambda *_a, **_k: None,
    )
    monkeypatch.setattr(
        "lib.services.scan_resolution.web_lookup_budget.web_lookup_enabled",
        lambda: False,
    )

    def fake_model(*_a, **_k):
        seen["model"] += 1
        return ils.IngredientLookupResult(
            ingredients_text="Aqua, Niacinamide, Glycerin, Phenoxyethanol, Tocopherol",
            source="model_knowledge",
        )

    def fake_estimate(*_a, **_k):
        seen["estimate"] += 1
        return ils.IngredientLookupResult(
            ingredients_text="Aqua, Glycerin, Niacinamide, Panthenol, Tocopherol",
            source="estimate",
            estimate_confidence="high",
        )

    monkeypatch.setattr(ils, "lookup_via_model_knowledge", fake_model)
    monkeypatch.setattr(ils, "lookup_via_estimate", fake_estimate)
    monkeypatch.setattr(
        "lib.services.scan_resolution.lookup_via_estimate", fake_estimate
    )
    monkeypatch.setattr(
        "main.resolve_ingredients_by_product_identity",
        ils.resolve_ingredients_by_product_identity,
    )

    register_user(client, email="scan1.mk.off@example.com")
    token = login_user(client, email="scan1.mk.off@example.com")
    create_profile(client, token)
    r = client.post(
        "/scan/analyze",
        headers=auth_header(token),
        files={"image": ("front.jpg", b"\xff\xd8\xfffakejpeg", "image/jpeg")},
        data={"language": "en"},
    )
    assert seen["model"] == 0
    assert seen["estimate"] >= 1
    assert r.status_code < 400
    body = r.json() if r.content else {}
    # Never claim a model_knowledge-sourced report on the user path
    assert body.get("ingredients_source") != "model_knowledge"
    assert "model_knowledge" not in str(body.get("analysis_source") or "")
    # No estimate/basis/provenance field on the API response
    assert "estimate" not in body
    assert "ingredient_basis" not in body
    assert "estimate_confidence" not in body
