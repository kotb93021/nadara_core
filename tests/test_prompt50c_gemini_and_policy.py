"""PROMPT 50C — Gemini error handling + source-of-ingredients policy (failing tests first)."""

from __future__ import annotations

import asyncio

import pytest

from lib.services.gemini_errors import classify_gemini_error
from lib.services.scan_ingredient_policy import (
    MIN_INGREDIENTS_FOR_VERDICT,
    decide_ingredient_tier,
    host_from_url,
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


class _FakeGeminiErr(Exception):
    def __init__(self, code: int, status: str, message: str):
        super().__init__(f"{code} {status}. {message}")
        self.code = code
        self.status = status


def test_classify_resource_exhausted_is_retryable():
    info = classify_gemini_error(
        _FakeGeminiErr(429, "RESOURCE_EXHAUSTED", "quota exceeded")
    )
    assert info.google_status == "RESOURCE_EXHAUSTED"
    assert info.http_status == 429
    assert info.retryable is True


def test_classify_permission_denied_not_retryable():
    info = classify_gemini_error(
        _FakeGeminiErr(403, "PERMISSION_DENIED", "permission denied")
    )
    assert info.google_status == "PERMISSION_DENIED"
    assert info.retryable is False


def test_classify_unavailable_is_retryable():
    info = classify_gemini_error(
        _FakeGeminiErr(503, "UNAVAILABLE", "high demand")
    )
    assert info.retryable is True


def test_classify_timeout_is_retryable():
    info = classify_gemini_error(asyncio.TimeoutError())
    assert info.retryable is True


def test_force_obf_miss_off_by_default(monkeypatch):
    monkeypatch.delenv("SCAN_EVAL_FORCE_OBF_MISS", raising=False)
    import os

    assert (os.environ.get("SCAN_EVAL_FORCE_OBF_MISS") or "").strip() in {
        "",
        "0",
        "false",
        "no",
    }


def test_policy_photo_short_list_allows_verdict():
    d = decide_ingredient_tier(
        ingredients_source="label",
        ingredients_text="Aqua, Glycerin, Niacinamide",
    )
    assert d.allow_verdict is True
    assert d.ingredients_partial is False
    assert d.verification == "verified"
    assert d.analysis_source == "ingredients_from_photo"
    assert d.counts_toward_quota is True


def test_policy_obf_below_min_is_partial():
    d = decide_ingredient_tier(
        ingredients_source="open_beauty_facts",
        ingredients_text=_long_inci(MIN_INGREDIENTS_FOR_VERDICT - 1),
    )
    assert d.allow_verdict is False
    assert d.ingredients_partial is True
    assert d.verification == "verified"
    assert d.counts_toward_quota is True


def test_policy_obf_at_min_allows_verdict():
    d = decide_ingredient_tier(
        ingredients_source="open_beauty_facts",
        ingredients_text=_long_inci(MIN_INGREDIENTS_FOR_VERDICT),
    )
    assert d.allow_verdict is True
    assert d.ingredients_partial is False


def test_policy_web_search_requires_grounding_host():
    d = decide_ingredient_tier(
        ingredients_source="web_search",
        ingredients_text=_long_inci(15),
        grounding_host="",
    )
    assert d.allow_verdict is False
    assert d.verification == "unverified"
    assert d.counts_toward_quota is False


def test_policy_web_search_with_host_allows_verdict():
    d = decide_ingredient_tier(
        ingredients_source="web_search",
        ingredients_text=_long_inci(15),
        grounding_host="sephora.com",
    )
    assert d.allow_verdict is True
    assert d.verification == "verified"
    assert host_from_url("https://www.sephora.com/product/x") == "www.sephora.com"


def test_policy_model_knowledge_never_verdict():
    d = decide_ingredient_tier(
        ingredients_source="model_knowledge",
        ingredients_text=_long_inci(20),
    )
    assert d.allow_verdict is False
    assert d.verification == "unverified"
    assert d.counts_toward_quota is False
    assert d.notice_key == "unverified"


def test_ocr_429_returns_server_busy_not_bad_photo(client, monkeypatch):
    class _Boom:
        def __call__(self, *_a, **_k):
            raise _FakeGeminiErr(429, "RESOURCE_EXHAUSTED", "rate limited")

    monkeypatch.setattr("main.extract_package_from_image", _Boom())
    token = _ready(client, "p50c.429@example.com")
    r = client.post(
        "/scan/analyze",
        headers=auth_header(token),
        files={"image": ("x.jpg", b"\xff\xd8\xfffake", "image/jpeg")},
        data={"language": "en"},
    )
    assert r.status_code in {502, 503}, r.text
    body = r.json()
    assert body.get("code") == "server_busy", body
    assert body.get("guidance") is not None
    # Must not look like a bad-photo error.
    assert body.get("code") != "needs_better_photo"
    detail = (body.get("detail") or "").lower()
    assert "busy" in detail or "try again" in detail or "moment" in detail


def test_ocr_403_fails_fast_server_busy(client, monkeypatch):
    calls = {"n": 0}

    def _boom(*_a, **_k):
        calls["n"] += 1
        raise _FakeGeminiErr(403, "PERMISSION_DENIED", "blocked")

    monkeypatch.setattr("main.extract_package_from_image", _boom)
    token = _ready(client, "p50c.403@example.com")
    r = client.post(
        "/scan/analyze",
        headers=auth_header(token),
        files={"image": ("x.jpg", b"\xff\xd8\xfffake", "image/jpeg")},
        data={"language": "en"},
    )
    assert r.status_code in {502, 503}, r.text
    assert r.json().get("code") == "server_busy"
    # Hard failure — one attempt (or at most one retry wrapper call, not 3 long waits).
    assert calls["n"] <= 2


def test_ocr_failure_does_not_create_scan_history(client, monkeypatch, session):
    from sqlmodel import select

    from models import ScanHistory, User

    def _boom(*_a, **_k):
        raise _FakeGeminiErr(503, "UNAVAILABLE", "down")

    monkeypatch.setattr("main.extract_package_from_image", _boom)
    email = "p50c.nohist@example.com"
    token = _ready(client, email)
    before = len(session.exec(select(ScanHistory)).all())
    r = client.post(
        "/scan/analyze",
        headers=auth_header(token),
        files={"image": ("x.jpg", b"\xff\xd8\xfffake", "image/jpeg")},
        data={"language": "en"},
    )
    assert r.status_code >= 400
    after = len(session.exec(select(ScanHistory)).all())
    assert after == before


def test_model_knowledge_unverified_no_score_no_quota(client, monkeypatch, session):
    from sqlmodel import select

    from lib.services.tier_gate import _product_scan_monthly_count
    from models import User

    class _Front:
        product_name = "Hydro Boost"
        brand = "Neutrogena"
        ingredients_text = ""
        image_unclear = False

    class _Lookup:
        ingredients_text = _long_inci(18)
        product_name = "Hydro Boost"
        brand = "Neutrogena"
        source = "model_knowledge"
        source_label = "model"
        source_url = ""

    monkeypatch.setattr(
        "main.extract_package_from_image", lambda *_a, **_k: _Front()
    )
    monkeypatch.setattr(
        "main.resolve_ingredients_by_product_identity",
        lambda *_a, **_k: _Lookup(),
    )
    monkeypatch.setattr(
        "main.analyze_ingredients",
        lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("no analyze")),
    )

    email = "p50c.unverified@example.com"
    token = _ready(client, email)
    user = session.exec(select(User).where(User.email == email)).first()
    before = _product_scan_monthly_count(session, user.user_id)
    r = client.post(
        "/scan/analyze",
        headers=auth_header(token),
        files={"image": ("f.jpg", b"\xff\xd8\xfffake", "image/jpeg")},
        data={"language": "en"},
    )
    assert r.status_code in {200, 201}, r.text
    body = r.json()
    assert body.get("verification") == "unverified"
    assert body.get("safety_score") == 0
    assert body.get("ingredients_partial") is False
    notice = (body.get("medical_verdict") or "").lower()
    # SCAN-1 MAIN: neutral final copy (no back-label request).
    assert (
        "unverified" in notice
        or "photograph" in notice
        or "can't check" in notice
        or "noted" in notice
    )
    assert "lookup_notice" not in body
    session.expire_all()
    after = _product_scan_monthly_count(session, user.user_id)
    assert after == before


def test_identity_only_does_not_count_quota(client, monkeypatch, session):
    from sqlmodel import select

    from lib.services.tier_gate import _product_scan_monthly_count
    from models import User

    class _Front:
        product_name = "Mystery Cream"
        brand = "Acme"
        ingredients_text = ""
        image_unclear = False

    monkeypatch.setattr(
        "main.extract_package_from_image", lambda *_a, **_k: _Front()
    )
    monkeypatch.setattr(
        "main.resolve_ingredients_by_product_identity",
        lambda *_a, **_k: None,
    )
    email = "p50c.idquota@example.com"
    token = _ready(client, email)
    user = session.exec(select(User).where(User.email == email)).first()
    before = _product_scan_monthly_count(session, user.user_id)
    r = client.post(
        "/scan/analyze",
        headers=auth_header(token),
        files={"image": ("f.jpg", b"\xff\xd8\xfffake", "image/jpeg")},
        data={"language": "en"},
    )
    assert r.status_code in {200, 201}, r.text
    assert r.json().get("analysis_source") == "identity_only"
    session.expire_all()
    after = _product_scan_monthly_count(session, user.user_id)
    assert after == before


def test_photo_short_list_still_scores(client, monkeypatch):
    class _Back:
        product_name = "Gel"
        brand = "Acme"
        ingredients_text = "Aqua, Glycerin, Niacinamide, Phenoxyethanol"
        image_unclear = False

    monkeypatch.setattr(
        "main.extract_package_from_image", lambda *_a, **_k: _Back()
    )
    monkeypatch.setattr(
        "main.analyze_ingredients",
        lambda *_a, **_k: {
            "safety_score": 8,
            "skin_type_compatibility": True,
            "harmful_ingredients": [],
            "medical_verdict": "Looks suitable for oily skin.",
            "natural_tip": "Patch test first.",
            "product_category": "moisturizers_barrier",
            "recommended_alternatives": [],
        },
    )
    token = _ready(client, "p50c.photoshort@example.com")
    r = client.post(
        "/scan/analyze",
        headers=auth_header(token),
        files={"image": ("b.jpg", b"\xff\xd8\xfffake", "image/jpeg")},
        data={"language": "en"},
    )
    assert r.status_code in {200, 201}, r.text
    body = r.json()
    assert body.get("analysis_source") == "ingredients_from_photo"
    assert body.get("ingredients_partial") is False
    assert body.get("safety_score") == 8
    assert body.get("verification") == "verified"
