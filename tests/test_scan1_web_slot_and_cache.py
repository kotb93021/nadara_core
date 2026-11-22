"""SCAN-1 MAIN — Decision 2: web_search slot + no cross-user web cache (red).

- SCAN_WEB_SEARCH_ENABLED absent = ON; false = instant no-op.
- WEB_LOOKUP_ENABLED still honored (either false disables).
- Web-derived lists never seed or hit the cross-user analysis cache.
- Web results are not persisted on ScanHistory.ingredients_text.
- SEARCH_BLOCKED_DOMAINS enforced on web path.
"""

from __future__ import annotations

from datetime import datetime

import pytest
from sqlmodel import Session, select

from lib.services import ingredient_lookup_service as ils
from lib.services import web_lookup_budget as budget
from models import ScanHistory, User
from tests.helpers import (
    auth_header,
    create_profile,
    login_user,
    register_user,
)


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    for key in (
        "WEB_LOOKUP_ENABLED",
        "SCAN_WEB_SEARCH_ENABLED",
        "SCAN_MODEL_KNOWLEDGE_ENABLED",
        "WEB_LOOKUP_DAILY_CAP_PER_USER",
        "SCAN_EVAL_FORCE_OBF_MISS",
    ):
        monkeypatch.delenv(key, raising=False)
    budget.reset_for_tests()
    yield
    budget.reset_for_tests()


def test_scan_web_search_enabled_defaults_on(monkeypatch):
    monkeypatch.delenv("SCAN_WEB_SEARCH_ENABLED", raising=False)
    monkeypatch.delenv("WEB_LOOKUP_ENABLED", raising=False)
    assert budget.web_lookup_enabled() is True
    monkeypatch.setenv("SCAN_WEB_SEARCH_ENABLED", "false")
    assert budget.web_lookup_enabled() is False
    monkeypatch.setenv("SCAN_WEB_SEARCH_ENABLED", "true")
    monkeypatch.setenv("WEB_LOOKUP_ENABLED", "false")
    assert budget.web_lookup_enabled() is False


def test_scan_web_search_false_skips_http_to_search(monkeypatch):
    seen = {"web": 0}
    monkeypatch.setenv("SCAN_WEB_SEARCH_ENABLED", "false")
    monkeypatch.setattr(ils, "lookup_local_catalog", lambda *_a, **_k: None)
    monkeypatch.setattr(ils, "lookup_open_beauty_facts", lambda *_a, **_k: None)

    def fake_web(*_a, **_k):
        seen["web"] += 1
        return None

    monkeypatch.setattr(ils, "lookup_via_web_search", fake_web)
    steps: list[dict] = []
    out = ils.resolve_ingredients_by_product_identity(
        "Serum", "Tersus", user_id=1, debug_steps=steps
    )
    assert out is None
    assert seen["web"] == 0
    web = [s for s in steps if s["step"] == "web_search"]
    assert web and web[0]["result"] == "skipped"


def test_search_blocked_domains_constant_present():
    domains = ils.SEARCH_BLOCKED_DOMAINS
    for d in ("inkeedecoder.com", "incidecoder.com", "skinsort.com", "skincarisma.com"):
        assert d in domains


def test_web_result_not_persisted_and_not_cross_user_cached(client, monkeypatch, session):
    """Girl A gets a web list in-request; DB must not store the list or seed cache for B."""
    inci = (
        "Aqua, Glycerin, Niacinamide, Panthenol, Hyaluronic Acid, "
        "Phenoxyethanol, Tocopherol, Citric Acid, Xanthan Gum, "
        "Sodium Benzoate, Caprylyl Glycol, Allantoin"
    )

    class _FrontOcr:
        product_name = "Niacinamide Serum"
        brand = "Good Molecules"
        ingredients_text = ""
        image_unclear = False

    def fake_resolve(*_a, **_k):
        return ils.IngredientLookupResult(
            ingredients_text=inci,
            product_name="Niacinamide Serum",
            brand="Good Molecules",
            source="web_search",
            source_label="sephora.com",
            source_url="https://www.sephora.com/x",
            grounding_host="sephora.com",
        )

    def fake_analyze(*_a, **_k):
        return {
            "safety_score": 8,
            "skin_type_compatibility": True,
            "harmful_ingredients": [],
            "medical_verdict": "Looks like a match for your skin.",
            "recommended_alternatives": [],
            "natural_tip": "Keep the formula simple.",
            "product_category": "serums_treatments",
        }

    monkeypatch.setattr("main.extract_package_from_image", lambda *_a, **_k: _FrontOcr())
    monkeypatch.setattr("main.resolve_ingredients_by_product_identity", fake_resolve)
    monkeypatch.setattr("main.analyze_ingredients", fake_analyze)

    register_user(client, email="scan1.web.a@example.com", full_name="A")
    token_a = login_user(client, email="scan1.web.a@example.com")
    create_profile(client, token_a)
    r_a = client.post(
        "/scan/analyze",
        headers=auth_header(token_a),
        files={"image": ("a.jpg", b"\xff\xd8\xfffakejpeg", "image/jpeg")},
        data={"language": "ar"},
    )
    assert r_a.status_code == 201, r_a.text
    body_a = r_a.json()
    assert body_a.get("safety_score") == 8
    # Provenance still stripped from client
    assert "ingredients_source" not in body_a or body_a.get("ingredients_source") in (
        None,
        "",
    )

    rows = list(session.exec(select(ScanHistory)).all())
    web_rows = [r for r in rows if (r.ingredients_source or "") == "web_search"]
    # Decision 2: do not persist web-derived ingredient lists
    for row in web_rows:
        assert not (row.ingredients_text or "").strip()
    # Or no web_search source rows at all — either is fine if list not stored
    for row in rows:
        if "Niacinamide" in (row.ingredients_text or "") and "Aqua" in (
            row.ingredients_text or ""
        ):
            assert (row.ingredients_source or "") != "web_search"

    # Girl B: same identity, web miss → must NOT get A's analysis via cache
    def fake_resolve_miss(*_a, **_k):
        return None

    monkeypatch.setattr("main.resolve_ingredients_by_product_identity", fake_resolve_miss)
    analyze_calls = {"n": 0}

    def counting_analyze(*_a, **_k):
        analyze_calls["n"] += 1
        return fake_analyze()

    monkeypatch.setattr("main.analyze_ingredients", counting_analyze)

    register_user(client, email="scan1.web.b@example.com", full_name="B")
    token_b = login_user(client, email="scan1.web.b@example.com")
    create_profile(client, token_b)
    r_b = client.post(
        "/scan/analyze",
        headers=auth_header(token_b),
        files={"image": ("b.jpg", b"\xff\xd8\xfffakejpeg", "image/jpeg")},
        data={"language": "ar"},
    )
    # B has no ingredients → no-verdict (not A's cached report)
    assert r_b.status_code >= 400 or (r_b.json().get("safety_score") in (None, 0))
    if r_b.status_code == 201:
        assert r_b.json().get("safety_score") != 8 or analyze_calls["n"] >= 1


def test_find_cached_scan_skips_web_sourced_rows(client, session):
    from main import _find_cached_scan

    register_user(client, email="scan1.cache@example.com", full_name="Cache")
    user = session.exec(select(User).where(User.email == "scan1.cache@example.com")).first()
    assert user is not None
    row = ScanHistory(
        user_id=user.user_id,
        ingredients_text=(
            "Aqua, Glycerin, Niacinamide, Panthenol, Tocopherol, Phenoxyethanol, "
            "Citric Acid, Xanthan Gum, Allantoin, Sodium Benzoate, Caprylyl Glycol, Squalane"
        ),
        skin_type="oily",
        ingredients_hash="webhash1",
        compatibility_score=0.8,
        safety_score=8,
        skin_type_compatibility=True,
        harmful_ingredients=[],
        medical_verdict="Looks like a match for your skin.",
        natural_tip="tip",
        ingredients_source="web_search",
        analysis_source="ingredients_from_photo",
        scan_date=datetime.utcnow(),
    )
    session.add(row)
    session.commit()
    hit = _find_cached_scan(session, "webhash1", "oily")
    assert hit is None
